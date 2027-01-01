from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tavola import __version__
from tavola.config import Settings
from tavola.main import create_app


@pytest.fixture
def static_dir(tmp_path: Path) -> Path:
    root = tmp_path / "static"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<title>Tavola</title>")
    (root / "assets" / "app.js").write_text("console.log('tavola')")
    (root / "brand").mkdir()
    (root / "brand" / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("outside the web root")
    return root


@pytest.fixture
def client(static_dir: Path) -> TestClient:
    return TestClient(create_app(Settings(static_dir=static_dir)))


def test_health_reports_version():
    client = TestClient(create_app(Settings()))
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_api_only_mode_serves_no_web_app():
    client = TestClient(create_app(Settings()))
    assert client.get("/").status_code == 404


def test_root_serves_index_without_caching(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert "Tavola" in response.text
    assert response.headers["cache-control"] == "no-cache"


def test_static_files_are_served(client: TestClient):
    assert "tavola" in client.get("/assets/app.js").text
    assert client.get("/brand/favicon.svg").text == "<svg/>"


def test_client_side_routes_fall_back_to_index(client: TestClient):
    response = client.get("/recipes/42")
    assert response.status_code == 200
    assert "Tavola" in response.text


def test_unknown_api_paths_are_not_swallowed_by_the_web_app(client: TestClient):
    assert client.get("/api/v1/nope").status_code == 404
    assert client.get("/api").status_code == 404


def test_paths_cannot_escape_the_web_root(client: TestClient):
    response = client.get("/%2e%2e/secret.txt")
    assert "outside the web root" not in response.text


def test_missing_index_is_a_startup_error(tmp_path: Path):
    with pytest.raises(RuntimeError, match="index.html"):
        create_app(Settings(static_dir=tmp_path))
