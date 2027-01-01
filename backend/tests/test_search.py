import pytest
from fastapi.testclient import TestClient

from tavola.search import fold, terms


def add(client: TestClient, title: str, **fields) -> dict:
    response = client.post("/api/v1/recipes", json={"title": title, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def found(client: TestClient, q: str | None = None, tag: list[str] | None = None) -> list[str]:
    params = {key: value for key, value in {"q": q, "tag": tag}.items() if value}
    response = client.get("/api/v1/recipes", params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == len(body["items"])
    return [item["title"] for item in body["items"]]


@pytest.fixture
def cookbook(client: TestClient) -> TestClient:
    """Added oldest first, so with no search the list reads bottom to top."""
    add(
        client,
        "Sunday ragù",
        description="Low and slow.",
        author="Nonna Rosa",
        source_url="https://www.seriouseats.com/ragu",
        ingredients=[{"text": "1 lb ground beef"}, {"text": "Crème fraîche"}],
        steps=[{"text": "Season with salt and simmer."}],
        tags=["Dinner", "Italian"],
    )
    add(client, "Beef stew", ingredients=[{"text": "2 lb chuck"}], tags=["Dinner", "Winter"])
    add(client, "Lemon tart", description="Sharp and 100% butter.", tags=["Dessert"])
    add(client, "Roast chicken", ingredients=[{"text": "beef dripping"}, {"text": "1 lemon"}])
    return client


# Folding


@pytest.mark.parametrize(
    ("text", "folded"),
    [
        ("Ragù", "ragu"),
        ("CRÈME  Fraîche\n", "creme fraiche"),
        ("Jalapeño", "jalapeno"),
        ("Straße", "strasse"),
        ("½ cup", "1⁄2 cup"),
        ("", ""),
    ],
)
def test_fold_ignores_case_accents_and_spacing(text: str, folded: str):
    assert fold(text) == folded


def test_a_search_is_capped_at_a_few_words():
    assert terms("  Sunday   RAGÙ ") == ["sunday", "ragu"]
    assert len(terms(" ".join(f"word{n}" for n in range(50)))) == 8
    assert terms(None) == [] and terms("   ") == []


# Searching


def test_no_search_lists_everything_newest_first(cookbook: TestClient):
    assert found(cookbook) == ["Roast chicken", "Lemon tart", "Beef stew", "Sunday ragù"]
    assert found(cookbook, q="   ") == found(cookbook)


@pytest.mark.parametrize(
    ("q", "titles"),
    [
        ("ragu", ["Sunday ragù"]),
        ("RAGÙ", ["Sunday ragù"]),
        ("slow", ["Sunday ragù"]),
        ("nonna", ["Sunday ragù"]),
        ("seriouseats", ["Sunday ragù"]),
        ("creme fraiche", ["Sunday ragù"]),
        ("chuck", ["Beef stew"]),
        ("winter", ["Beef stew"]),
        ("tar", ["Lemon tart"]),
        ("lemon", ["Lemon tart", "Roast chicken"]),
        ("pizza", []),
    ],
)
def test_search_covers_title_description_author_site_ingredients_and_tags(
    cookbook: TestClient, q: str, titles: list[str]
):
    assert found(cookbook, q=q) == titles


def test_every_word_must_match_but_in_any_order_and_field(cookbook: TestClient):
    assert found(cookbook, q="beef sunday") == ["Sunday ragù"]
    assert found(cookbook, q="dinner beef") == ["Beef stew", "Sunday ragù"]
    assert found(cookbook, q="beef tart") == []


def test_recipes_with_the_words_in_the_title_come_first(cookbook: TestClient):
    # The chicken is newest, but only mentions beef among its ingredients.
    assert found(cookbook, q="beef") == ["Beef stew", "Roast chicken", "Sunday ragù"]


def test_steps_are_not_searched(cookbook: TestClient):
    assert found(cookbook, q="simmer") == []


def test_wildcard_characters_are_taken_literally(cookbook: TestClient):
    assert found(cookbook, q="100%") == ["Lemon tart"]
    assert found(cookbook, q="%") == ["Lemon tart"]
    assert found(cookbook, q="_") == []


def test_editing_a_recipe_updates_what_search_finds(cookbook: TestClient):
    recipe = cookbook.get("/api/v1/recipes", params={"q": "stew"}).json()["items"][0]
    body = {"title": "Beef bourguignon", "ingredients": [{"text": "red wine"}]}
    cookbook.put(f"/api/v1/recipes/{recipe['id']}", json=body)
    assert found(cookbook, q="stew") == [] and found(cookbook, q="chuck") == []
    assert found(cookbook, q="wine") == ["Beef bourguignon"]


def test_search_results_are_paged_with_the_matching_total(cookbook: TestClient):
    page = cookbook.get("/api/v1/recipes", params={"q": "beef", "limit": 2, "offset": 1}).json()
    assert page["total"] == 3
    assert [item["title"] for item in page["items"]] == ["Roast chicken", "Sunday ragù"]


def test_overlong_searches_are_rejected(cookbook: TestClient):
    assert cookbook.get("/api/v1/recipes", params={"q": "x" * 201}).status_code == 422


# Tags


def test_tags_are_returned_in_alphabetical_order(cookbook: TestClient):
    recipe = add(cookbook, "Pesto", tags=["quick", "Italian", "Basil"])
    assert recipe["tags"] == ["Basil", "Italian", "quick"]
    assert cookbook.get("/api/v1/recipes").json()["items"][0]["tags"] == recipe["tags"]


def test_tags_ignore_case_accents_and_spacing_and_keep_their_first_spelling(client: TestClient):
    add(client, "One", tags=["  Crème   Brûlée "])
    two = add(client, "Two", tags=["creme brulee", "CREME BRULEE", "Dessert"])
    assert two["tags"] == ["Crème Brûlée", "Dessert"]
    assert client.get("/api/v1/tags").json() == [
        {"name": "Crème Brûlée", "recipes": 2},
        {"name": "Dessert", "recipes": 1},
    ]


def test_tag_list_counts_recipes(cookbook: TestClient):
    assert cookbook.get("/api/v1/tags").json() == [
        {"name": "Dessert", "recipes": 1},
        {"name": "Dinner", "recipes": 2},
        {"name": "Italian", "recipes": 1},
        {"name": "Winter", "recipes": 1},
    ]


def test_filtering_by_tag(cookbook: TestClient):
    assert found(cookbook, tag=["dinner"]) == ["Beef stew", "Sunday ragù"]
    # Several tags narrow the list: a recipe must carry all of them.
    assert found(cookbook, tag=["Dinner", "Winter"]) == ["Beef stew"]
    assert found(cookbook, tag=["Dinner", "Dessert"]) == []
    assert found(cookbook, tag=["nonexistent"]) == []


def test_tags_and_search_combine(cookbook: TestClient):
    assert found(cookbook, q="beef", tag=["Italian"]) == ["Sunday ragù"]
    assert found(cookbook, q="lemon", tag=["Dessert"]) == ["Lemon tart"]


def test_a_tag_is_gone_once_no_recipe_uses_it(cookbook: TestClient):
    stew = cookbook.get("/api/v1/recipes", params={"q": "stew"}).json()["items"][0]
    cookbook.put(f"/api/v1/recipes/{stew['id']}", json={"title": "Beef stew", "tags": ["Dinner"]})
    names = [tag["name"] for tag in cookbook.get("/api/v1/tags").json()]
    assert names == ["Dessert", "Dinner", "Italian"]
    tart = cookbook.get("/api/v1/recipes", params={"q": "tart"}).json()["items"][0]
    cookbook.delete(f"/api/v1/recipes/{tart['id']}")
    assert [tag["name"] for tag in cookbook.get("/api/v1/tags").json()] == ["Dinner", "Italian"]


def test_a_recipe_saved_without_tags_loses_them(cookbook: TestClient):
    stew = cookbook.get("/api/v1/recipes", params={"q": "stew"}).json()["items"][0]
    edited = cookbook.put(f"/api/v1/recipes/{stew['id']}", json={"title": "Beef stew"}).json()
    assert edited["tags"] == []
    assert found(cookbook, q="winter") == []


@pytest.mark.parametrize(
    "tags", [["x" * 51], ["   "], [""], [f"tag{n}" for n in range(31)], "Dinner", [7]]
)
def test_invalid_tags_are_rejected(client: TestClient, tags):
    assert client.post("/api/v1/recipes", json={"title": "X", "tags": tags}).status_code == 422
    assert client.get("/api/v1/tags").json() == []


def test_tags_need_a_session(anonymous: TestClient):
    assert anonymous.get("/api/v1/tags").status_code == 401
