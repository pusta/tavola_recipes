"""The version is written in a few places. A release is only right if they agree."""

import json
import re
import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
VERSION = tomllib.loads((ROOT / "backend/pyproject.toml").read_text())["project"]["version"]


def test_version_is_three_numbers():
    assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION)


def test_web_app_has_the_same_version():
    assert json.loads((ROOT / "web/package.json").read_text())["version"] == VERSION
    lock = json.loads((ROOT / "web/package-lock.json").read_text())
    assert lock["version"] == VERSION and lock["packages"][""]["version"] == VERSION


def test_changelog_starts_with_this_version():
    newest = re.search(r"^## (\S+)", (ROOT / "CHANGELOG.md").read_text(), re.MULTILINE)
    assert newest and newest.group(1) == VERSION


def test_server_reports_this_version(anonymous: TestClient):
    assert anonymous.get("/api/v1/health").json()["version"] == VERSION
