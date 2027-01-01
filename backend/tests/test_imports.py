import json
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from tavola import fetching
from tavola.fetching import FetchError, check_public, fetch_html
from tavola.importing import NotARecipe, read_recipe
from tavola.sources import source_key

RAGU_HTML = (Path(__file__).parent / "pages" / "ragu.html").read_text()
RAGU_URL = "https://www.example.com/recipes/sunday-ragu/"


def page(recipe: dict) -> str:
    data = json.dumps({"@context": "https://schema.org", "@type": "Recipe", **recipe})
    return f'<html><head><script type="application/ld+json">{data}</script></head></html>'


# Reading a page


def test_reads_a_recipe_from_structured_data():
    imported = read_recipe(RAGU_HTML, "https://www.example.com/recipes/sunday-ragu/?utm_source=x")
    assert imported.missing == []
    assert imported.recipe.model_dump() == {
        "title": "Sunday Ragù",
        "description": "Low & slow, the way it should be.",
        # The page's own canonical address, not the tracking link that was pasted.
        "source_url": RAGU_URL,
        "author": "Nonna Rosa",
        "recipe_yield": "6 servings",
        "servings": 6,
        "prep_minutes": 20,
        "cook_minutes": 180,
        "total_minutes": 200,
        "ingredients": [
            {"section": None, "text": "2 tbsp olive oil"},
            {"section": None, "text": "1½ lb ground beef"},
            {"section": None, "text": "1 can (28 oz) whole tomatoes"},
        ],
        "steps": [
            {"section": "For the sauce", "text": "Brown the beef in the oil."},
            {"section": "For the sauce", "text": "Add the tomatoes and simmer for 3 hours."},
            {"section": None, "text": "Toss with tagliatelle."},
        ],
        "photo_url": "https://www.example.com/images/ragu.jpg",
        "tags": [],
    }


def test_unknown_details_stay_blank():
    html = page({"name": "Toast", "recipeIngredient": ["bread"], "recipeInstructions": "Toast it."})
    recipe = read_recipe(html, "https://example.com/toast").recipe
    assert recipe.source_url == "https://example.com/toast"
    assert recipe.author is None and recipe.recipe_yield is None and recipe.servings is None
    assert recipe.prep_minutes is None and recipe.total_minutes is None
    assert [step.text for step in recipe.steps] == ["Toast it."]


@pytest.mark.parametrize(
    ("recipe_yield", "servings"),
    [("4", 4), ("Serves 8", 8), ("2 people", 2), ("24 cookies", None), ("1 loaf", None)],
)
def test_servings_are_read_only_from_yields_that_count_people(recipe_yield, servings):
    html = page({"name": "X", "recipeIngredient": ["a"], "recipeYield": recipe_yield})
    assert read_recipe(html, "https://example.com/x").recipe.servings == servings


def test_a_zero_time_is_treated_as_unknown():
    html = page({"name": "X", "recipeIngredient": ["a"], "prepTime": "PT0M", "cookTime": "PT10M"})
    recipe = read_recipe(html, "https://example.com/x").recipe
    assert recipe.prep_minutes is None and recipe.cook_minutes == 10


@pytest.mark.parametrize(
    ("recipe", "missing"),
    [
        ({"name": "X", "recipeIngredient": ["a"]}, ["steps"]),
        (
            {"name": "X", "recipeInstructions": [{"@type": "HowToStep", "text": "Stir."}]},
            ["ingredients"],
        ),
    ],
)
def test_a_partial_recipe_says_what_is_missing(recipe, missing):
    assert read_recipe(page(recipe), "https://example.com/x").missing == missing


@pytest.mark.parametrize(
    "html",
    [
        "",
        "<html><head><title>About us</title></head><body><p>Hello</p></body></html>",
        page({"name": "Just a name"}),
        '<script type="application/ld+json">{not json</script>',
    ],
)
def test_pages_without_a_recipe_are_refused(html):
    with pytest.raises(NotARecipe):
        read_recipe(html, "https://example.com/about")


def test_overlong_values_are_trimmed_to_fit():
    html = page({"name": "T" * 500, "author": "A" * 500, "recipeIngredient": ["a"]})
    recipe = read_recipe(html, "https://example.com/x").recipe
    assert len(recipe.title) == 200 and len(recipe.author) == 200


# Matching links


@pytest.mark.parametrize(
    "variant",
    [
        "http://example.com/recipes/ragu",
        "https://WWW.Example.com/recipes/ragu/",
        "https://example.com/recipes/ragu#comments",
        "https://example.com/recipes/ragu?utm_source=news&utm_medium=email&fbclid=abc",
        "  https://example.com:443/recipes/ragu  ",
    ],
)
def test_links_to_the_same_page_match(variant):
    assert source_key(variant) == source_key("https://example.com/recipes/ragu")


@pytest.mark.parametrize(
    "other",
    [
        "https://example.com/recipes/ragu-2",
        "https://example.com/recipes/Ragu",
        "https://example.com/recipes/ragu?id=7",
        "https://other.example.com/recipes/ragu",
        "https://example.com:8443/recipes/ragu",
    ],
)
def test_links_to_different_pages_do_not_match(other):
    assert source_key(other) != source_key("https://example.com/recipes/ragu")


def test_query_parameters_that_choose_the_page_are_kept_in_any_order():
    assert source_key("https://example.com/r?id=7&page=2") == source_key(
        "https://example.com/r?page=2&id=7&utm_campaign=x"
    )


@pytest.mark.parametrize("value", [None, "", "not a link", "http://[broken"])
def test_things_that_are_not_links_have_no_key(value):
    assert source_key(value) is None


# Downloading


@pytest.fixture
def public_dns(monkeypatch: pytest.MonkeyPatch):
    """Resolve every *.example.com name to a public address, and internal.test to a private one."""
    real = fetching.socket.getaddrinfo

    def fake(host, port, *args, **kwargs):
        if host.endswith("example.com"):
            return real("93.184.216.34", port, *args, **kwargs)
        if host == "internal.test":
            return real("192.168.1.10", port, *args, **kwargs)
        return real(host, port, *args, **kwargs)

    monkeypatch.setattr(fetching.socket, "getaddrinfo", fake)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8080/api/v1/users",
        "http://localhost/",
        "http://10.0.0.5/",
        "http://192.168.1.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://[fd00::1]/",
        "http://0.0.0.0/",
        "http://2130706433/",
        "ftp://example.com/file",
        "file:///etc/passwd",
        "http:///nohost",
    ],
)
def test_private_and_non_web_addresses_are_refused(url):
    with pytest.raises(FetchError):
        check_public(url)


def test_names_that_resolve_to_private_addresses_are_refused(public_dns):
    check_public("https://www.example.com/ragu")
    with pytest.raises(FetchError):
        check_public("https://internal.test/ragu")


def serve(handler) -> httpx2.MockTransport:
    return httpx2.MockTransport(handler)


def html_response(text: str = RAGU_HTML, **kwargs) -> httpx2.Response:
    return httpx2.Response(
        200, headers={"content-type": "text/html; charset=utf-8"}, text=text, **kwargs
    )


def test_fetch_follows_redirects_and_reports_the_final_address(public_dns):
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/short":
            return httpx2.Response(301, headers={"location": "/recipes/sunday-ragu/"})
        assert request.headers["user-agent"].startswith("Tavola/")
        return html_response()

    url, html = fetch_html("https://example.com/short", transport=serve(handler))
    assert url == "https://example.com/recipes/sunday-ragu/"
    assert "Sunday Ragù" in html


def test_a_redirect_to_a_private_address_is_not_followed(public_dns):
    requested = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requested.append(str(request.url))
        return httpx2.Response(302, headers={"location": "http://127.0.0.1:8080/api/v1/users"})

    with pytest.raises(FetchError):
        fetch_html("https://example.com/sneaky", transport=serve(handler))
    assert requested == ["https://example.com/sneaky"]


def test_endless_redirects_stop(public_dns):
    transport = serve(lambda request: httpx2.Response(302, headers={"location": "/again"}))
    with pytest.raises(FetchError, match="redirects"):
        fetch_html("https://example.com/loop", transport=transport)


def test_oversized_pages_are_abandoned(public_dns, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(fetching, "MAX_BYTES", 1000)
    with pytest.raises(FetchError, match="too large"):
        fetch_html("https://example.com/big", transport=serve(lambda r: html_response("x" * 5000)))


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(404, text="gone"),
        httpx2.Response(403, text="blocked"),
        httpx2.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF"),
    ],
)
def test_error_pages_and_non_html_are_refused(public_dns, response):
    with pytest.raises(FetchError):
        fetch_html("https://example.com/x", transport=serve(lambda request: response))


def test_network_failures_become_fetch_errors(public_dns):
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectTimeout("timed out")

    with pytest.raises(FetchError):
        fetch_html("https://example.com/slow", transport=serve(handler))


def test_pages_in_other_encodings_are_decoded(public_dns):
    response = httpx2.Response(
        200,
        headers={"content-type": "text/html; charset=iso-8859-1"},
        content="Ragù".encode("latin-1"),
    )
    assert fetch_html("https://example.com/x", transport=serve(lambda r: response))[1] == "Ragù"


# The import endpoint


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """A pretend internet: the pages listed here are the only ones that exist."""
    pages = {RAGU_URL: RAGU_HTML}

    def fake_fetch(url: str) -> tuple[str, str]:
        if url.split("?")[0] not in pages:
            raise FetchError("not found")
        return url, pages[url.split("?")[0]]

    monkeypatch.setattr(fetching, "fetch_html", fake_fetch)
    return pages


def test_import_returns_a_draft_without_saving_it(client: TestClient, web):
    response = client.post("/api/v1/imports", json={"url": RAGU_URL})
    assert response.status_code == 200
    body = response.json()
    assert body["recipe"]["title"] == "Sunday Ragù" and body["missing"] == []
    assert client.get("/api/v1/recipes").json()["total"] == 0
    # The draft can be saved as it is.
    assert client.post("/api/v1/recipes", json=body["recipe"]).status_code == 201


def test_import_needs_a_session(anonymous: TestClient, web):
    assert anonymous.post("/api/v1/imports", json={"url": RAGU_URL}).status_code == 401


def test_importing_a_saved_link_points_to_the_saved_recipe(client: TestClient, web):
    draft = client.post("/api/v1/imports", json={"url": RAGU_URL}).json()["recipe"]
    saved = client.post("/api/v1/recipes", json=draft).json()
    for variant in [RAGU_URL, "http://example.com/recipes/sunday-ragu?utm_source=mail#reviews"]:
        response = client.post("/api/v1/imports", json={"url": variant})
        assert response.status_code == 409
        assert response.json() == {"code": "duplicate", "recipe_id": saved["id"]}


def test_a_different_link_to_a_saved_page_is_caught_after_reading_it(client: TestClient, web):
    draft = client.post("/api/v1/imports", json={"url": RAGU_URL}).json()["recipe"]
    saved = client.post("/api/v1/recipes", json=draft).json()
    # A print view: a different address, but the page names the saved one as its canonical link.
    web["https://www.example.com/print/123"] = RAGU_HTML
    response = client.post("/api/v1/imports", json={"url": "https://www.example.com/print/123"})
    assert response.json() == {"code": "duplicate", "recipe_id": saved["id"]}


def test_editing_or_deleting_a_recipe_updates_duplicate_matching(client: TestClient, web):
    draft = client.post("/api/v1/imports", json={"url": RAGU_URL}).json()["recipe"]
    saved = client.post("/api/v1/recipes", json=draft).json()
    client.put(f"/api/v1/recipes/{saved['id']}", json={**draft, "source_url": None})
    assert client.post("/api/v1/imports", json={"url": RAGU_URL}).status_code == 200
    client.put(f"/api/v1/recipes/{saved['id']}", json=draft)
    assert client.post("/api/v1/imports", json={"url": RAGU_URL}).status_code == 409
    client.delete(f"/api/v1/recipes/{saved['id']}")
    assert client.post("/api/v1/imports", json={"url": RAGU_URL}).status_code == 200


def test_an_unreachable_page_is_reported(client: TestClient, web):
    response = client.post("/api/v1/imports", json={"url": "https://example.com/missing"})
    assert response.status_code == 502
    assert response.json() == {"code": "unreachable", "recipe_id": None}


def test_a_page_without_a_recipe_is_reported(client: TestClient, web):
    web["https://example.com/about"] = "<html><body>About us</body></html>"
    response = client.post("/api/v1/imports", json={"url": "https://example.com/about"})
    assert response.status_code == 422
    assert response.json() == {"code": "not_a_recipe", "recipe_id": None}


def test_private_addresses_are_refused_without_being_contacted(client: TestClient):
    response = client.post("/api/v1/imports", json={"url": "http://127.0.0.1:8080/api/v1/users"})
    assert response.status_code == 502
    assert response.json()["code"] == "unreachable"


@pytest.mark.parametrize("url", ["", "ragu", "javascript:alert(1)"])
def test_things_that_are_not_links_are_rejected(client: TestClient, url: str):
    assert client.post("/api/v1/imports", json={"url": url}).status_code == 422
