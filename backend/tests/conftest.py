from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tavola.config import Settings
from tavola.main import create_app

ADMIN = {"username": "rosa", "display_name": "Rosa", "password": "pomodoro-basilico"}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def anonymous(settings: Settings) -> Iterator[TestClient]:
    """A fresh server with no accounts, and a client that isn't signed in."""
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def client(anonymous: TestClient) -> TestClient:
    """The same server after setup, signed in as the admin."""
    assert anonymous.post("/api/v1/setup", json=ADMIN).status_code == 201
    return anonymous
