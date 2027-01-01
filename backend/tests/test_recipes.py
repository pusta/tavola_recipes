from datetime import datetime

import pytest
from conftest import ADMIN
from fastapi.testclient import TestClient

from tavola.config import Settings
from tavola.main import create_app

RAGU = {
    "title": "Sunday ragù",
    "description": "Low and slow.",
    "source_url": "https://example.com/recipes/ragu?ref=home",
    "author": "Nonna Rosa",
    "recipe_yield": "Serves 6 generously",
    "servings": 6,
    "prep_minutes": 20,
    "cook_minutes": 180,
    "total_minutes": 200,
    "ingredients": [
        {"section": "For the sauce", "text": "2 tbsp olive oil"},
        {"section": "For the sauce", "text": "1½ lb ground beef"},
        {"section": None, "text": "1 lb tagliatelle"},
    ],
    "steps": [
        {"section": None, "text": "Brown the beef in the oil."},
        {"section": None, "text": "Simmer for 3 hours."},
    ],
}


def create(client: TestClient, **overrides) -> dict:
    response = client.post("/api/v1/recipes", json={**RAGU, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_create_returns_the_recipe_as_written(client: TestClient):
    response = client.post("/api/v1/recipes", json=RAGU)
    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"/api/v1/recipes/{body['id']}"
    assert {key: body[key] for key in RAGU} == RAGU
    assert body["created_at"] == body["updated_at"]
    assert datetime.fromisoformat(body["created_at"]).utcoffset() is not None


def test_only_a_title_is_required(client: TestClient):
    body = client.post("/api/v1/recipes", json={"title": "Toast"}).json()
    assert body["title"] == "Toast"
    assert body["ingredients"] == [] and body["steps"] == []
    assert body["prep_minutes"] is None and body["source_url"] is None


def test_text_is_trimmed_and_blank_optional_fields_become_empty(client: TestClient):
    body = create(client, title="  Toast  ", author="   ", description="", source_url="")
    assert body["title"] == "Toast"
    assert body["author"] is None and body["description"] is None and body["source_url"] is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "   "},
        {"title": "x" * 201},
        {"source_url": "example.com/ragu"},
        {"source_url": "javascript:alert(1)"},
        {"prep_minutes": -5},
        {"servings": 0},
        {"ingredients": [{"text": "  "}]},
        {"steps": [{"section": "Prep"}]},
    ],
)
def test_invalid_recipes_are_rejected(client: TestClient, overrides: dict):
    assert client.post("/api/v1/recipes", json={**RAGU, **overrides}).status_code == 422
    assert client.get("/api/v1/recipes").json()["total"] == 0


def test_get_returns_a_saved_recipe(client: TestClient):
    created = create(client)
    response = client.get(f"/api/v1/recipes/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_unknown_and_malformed_ids(client: TestClient):
    missing = "00000000-0000-4000-8000-000000000000"
    for method in ("get", "delete"):
        assert getattr(client, method)(f"/api/v1/recipes/{missing}").status_code == 404
        assert getattr(client, method)("/api/v1/recipes/not-an-id").status_code == 422
    assert client.put(f"/api/v1/recipes/{missing}", json=RAGU).status_code == 404


def test_replace_overwrites_every_field_and_reorders_lines(client: TestClient):
    created = create(client)
    changed = {
        "title": "Weeknight ragù",
        "ingredients": [
            {"section": None, "text": "1 lb tagliatelle"},
            {"section": None, "text": "1 jar passata"},
        ],
        "steps": [{"section": None, "text": "Simmer for 30 minutes."}],
    }
    response = client.put(f"/api/v1/recipes/{created['id']}", json=changed)
    assert response.status_code == 200
    body = client.get(f"/api/v1/recipes/{created['id']}").json()
    assert body == response.json()
    assert body["title"] == "Weeknight ragù"
    assert body["ingredients"] == changed["ingredients"]
    assert body["steps"] == changed["steps"]
    # Fields left out of a replacement are cleared, not kept.
    assert body["author"] is None and body["cook_minutes"] is None
    assert body["created_at"] == created["created_at"]
    assert body["updated_at"] > created["updated_at"]


def test_changing_only_a_step_still_updates_the_timestamp(client: TestClient):
    created = create(client)
    steps = [{"section": None, "text": "Simmer for 4 hours."}]
    body = client.put(f"/api/v1/recipes/{created['id']}", json={**RAGU, "steps": steps}).json()
    assert body["updated_at"] > created["updated_at"]


def test_delete_removes_the_recipe_and_its_lines(client: TestClient):
    created = create(client)
    assert client.delete(f"/api/v1/recipes/{created['id']}").status_code == 204
    assert client.get(f"/api/v1/recipes/{created['id']}").status_code == 404
    with client.app.state.engine.connect() as connection:
        for table in ("recipes", "ingredients", "steps"):
            assert connection.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar() == 0


def test_list_is_newest_first_and_paged(client: TestClient):
    ids = [create(client, title=f"Recipe {n}")["id"] for n in range(5)]
    page = client.get("/api/v1/recipes", params={"limit": 2, "offset": 1}).json()
    assert page["total"] == 5
    assert [item["id"] for item in page["items"]] == [ids[3], ids[2]]
    # The list carries enough for a card, without the full ingredients and steps.
    assert page["items"][0]["title"] == "Recipe 3"
    assert "ingredients" not in page["items"][0]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_list_rejects_out_of_range_paging(client: TestClient, params: dict):
    assert client.get("/api/v1/recipes", params=params).status_code == 422


def test_recipes_and_sessions_survive_a_restart(settings: Settings):
    with TestClient(create_app(settings)) as first:
        first.post("/api/v1/setup", json=ADMIN)
        created = create(first)
        cookies = dict(first.cookies)
    with TestClient(create_app(settings), cookies=cookies) as second:
        assert second.get(f"/api/v1/recipes/{created['id']}").json() == created
