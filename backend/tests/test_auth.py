from datetime import timedelta

import pytest
from conftest import ADMIN
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from tavola.auth import COOKIE_NAME, SESSION_IDLE_LIMIT
from tavola.db import utcnow
from tavola.models import User, UserSession
from tavola.security import AttemptLimiter

MARCO = {"username": "marco", "display_name": "Marco", "password": "parmigiano-24-mesi"}


def sign_in(client: TestClient, user: dict = ADMIN, **overrides) -> TestClient:
    """A separate client (its own cookie jar) signed in to the same server."""
    other = TestClient(client.app)
    credentials = {"username": user["username"], "password": user["password"], **overrides}
    response = other.post("/api/v1/session", json=credentials)
    assert response.status_code == 201, response.text
    return other


def add_marco(client: TestClient, **overrides) -> dict:
    response = client.post("/api/v1/users", json={**MARCO, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


# Setup


def test_a_new_server_needs_setup(anonymous: TestClient):
    assert anonymous.get("/api/v1/setup").json() == {"required": True}


def test_setup_creates_an_admin_and_signs_in(anonymous: TestClient):
    response = anonymous.post("/api/v1/setup", json=ADMIN)
    assert response.status_code == 201
    user = response.json()["user"]
    assert user["username"] == "rosa" and user["display_name"] == "Rosa" and user["is_admin"]
    assert "password" not in str(response.json())
    assert anonymous.get("/api/v1/setup").json() == {"required": False}
    assert anonymous.get("/api/v1/session").json()["user"] == user


def test_setup_works_only_once(client: TestClient):
    response = TestClient(client.app).post("/api/v1/setup", json=MARCO)
    assert response.status_code == 409
    assert [u["username"] for u in client.get("/api/v1/users").json()] == ["rosa"]


@pytest.mark.parametrize(
    "overrides",
    [{"password": "short"}, {"username": "has space"}, {"username": ""}, {"password": "x" * 201}],
)
def test_setup_validates_the_account(anonymous: TestClient, overrides: dict):
    assert anonymous.post("/api/v1/setup", json={**ADMIN, **overrides}).status_code == 422
    assert anonymous.get("/api/v1/setup").json() == {"required": True}


def test_passwords_are_stored_hashed(client: TestClient):
    with Session(client.app.state.engine) as db:
        stored = db.scalar(select(User.password_hash))
    assert stored.startswith("$argon2id$") and ADMIN["password"] not in stored


# Signing in and out


def test_everything_but_health_setup_and_sign_in_needs_a_session(anonymous: TestClient):
    assert anonymous.get("/api/v1/health").status_code == 200
    for method, path in [
        ("get", "/api/v1/recipes"),
        ("post", "/api/v1/recipes"),
        ("get", "/api/v1/recipes/00000000-0000-4000-8000-000000000000"),
        ("get", "/api/v1/session"),
        ("delete", "/api/v1/session"),
        ("get", "/api/v1/users"),
        ("post", "/api/v1/users"),
    ]:
        response = getattr(anonymous, method)(path)
        assert response.status_code == 401, (method, path)


def test_sign_in_sets_a_cookie_page_scripts_cannot_read(client: TestClient):
    response = TestClient(client.app).post(
        "/api/v1/session", json={"username": "rosa", "password": ADMIN["password"]}
    )
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith(f"{COOKIE_NAME}=")
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" not in cookie


def test_the_cookie_is_secure_over_https(client: TestClient):
    https = TestClient(client.app, base_url="https://tavola.example")
    response = https.post(
        "/api/v1/session", json={"username": "rosa", "password": ADMIN["password"]}
    )
    assert "secure" in response.headers["set-cookie"].lower()


def test_sign_in_ignores_username_case_and_spaces(client: TestClient):
    other = sign_in(client, username="  ROSA ")
    assert other.get("/api/v1/session").json()["user"]["username"] == "rosa"


@pytest.mark.parametrize(
    "credentials",
    [
        {"username": "rosa", "password": "wrong-password"},
        {"username": "nobody", "password": ADMIN["password"]},
        {"username": "rosa", "password": ""},
    ],
)
def test_wrong_credentials_are_refused_with_one_message(client: TestClient, credentials: dict):
    response = TestClient(client.app).post("/api/v1/session", json=credentials)
    assert response.status_code == 401
    assert response.json()["detail"] == "Wrong username or password"
    assert "set-cookie" not in response.headers


def test_apps_can_sign_in_with_a_bearer_token(client: TestClient):
    app_client = TestClient(client.app)
    token = app_client.post(
        "/api/v1/session", json={"username": "rosa", "password": ADMIN["password"]}
    ).json()["token"]
    app_client.cookies.clear()
    assert app_client.get("/api/v1/session").status_code == 401
    headers = {"Authorization": f"Bearer {token}"}
    assert app_client.get("/api/v1/session", headers=headers).json()["user"]["username"] == "rosa"
    assert app_client.get("/api/v1/recipes", headers=headers).status_code == 200
    bad = {"Authorization": "Bearer not-a-real-token"}
    assert app_client.get("/api/v1/session", headers=bad).status_code == 401


def test_tokens_are_stored_hashed(client: TestClient):
    token = client.cookies[COOKIE_NAME]
    with Session(client.app.state.engine) as db:
        stored = db.scalar(select(UserSession.token_hash))
    assert stored != token and len(stored) == 64


def test_sign_out_ends_only_that_session(client: TestClient):
    other = sign_in(client)
    token = other.cookies[COOKIE_NAME]
    assert other.delete("/api/v1/session").status_code == 204
    assert COOKIE_NAME not in other.cookies
    # The token is dead on the server, not just forgotten by the browser.
    replay = TestClient(client.app, headers={"Authorization": f"Bearer {token}"})
    assert replay.get("/api/v1/session").status_code == 401
    assert client.get("/api/v1/session").status_code == 200


def test_sessions_expire_after_the_idle_limit(client: TestClient):
    with Session(client.app.state.engine) as db:
        db.execute(
            update(UserSession).values(
                last_used_at=utcnow() - SESSION_IDLE_LIMIT - timedelta(minutes=1)
            )
        )
        db.commit()
    assert client.get("/api/v1/session").status_code == 401
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(UserSession)) is None


def test_using_a_session_keeps_it_alive(client: TestClient):
    nearly_expired = utcnow() - SESSION_IDLE_LIMIT + timedelta(days=1)
    with Session(client.app.state.engine) as db:
        db.execute(update(UserSession).values(last_used_at=nearly_expired))
        db.commit()
    assert client.get("/api/v1/session").status_code == 200
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(UserSession.last_used_at)) > utcnow() - timedelta(minutes=1)


def test_repeated_failures_lock_the_username_for_a_while(client: TestClient):
    client.app.state.sign_in_limiter = AttemptLimiter(max_failures=3, window_seconds=60)
    guesser = TestClient(client.app)
    wrong = {"username": "Rosa", "password": "guess-guess"}
    for _ in range(3):
        assert guesser.post("/api/v1/session", json=wrong).status_code == 401
    # Even the right password is refused while locked, so guessing gains nothing.
    right = {"username": "rosa", "password": ADMIN["password"]}
    response = guesser.post("/api/v1/session", json=right)
    assert response.status_code == 429
    assert 0 < int(response.headers["retry-after"]) <= 61
    # Other accounts and existing sessions are unaffected.
    assert guesser.post("/api/v1/session", json={**wrong, "username": "x"}).status_code == 401
    assert client.get("/api/v1/session").status_code == 200


def test_the_lock_lifts_after_the_window_and_success_clears_the_count():
    limiter = AttemptLimiter(max_failures=2, window_seconds=0.05)
    limiter.record_failure("rosa")
    limiter.reset("rosa")
    limiter.record_failure("rosa")
    assert limiter.retry_after("rosa") == 0
    limiter.record_failure("rosa")
    assert limiter.retry_after("rosa") > 0
    import time

    time.sleep(0.06)
    assert limiter.retry_after("rosa") == 0


def test_forms_posted_from_other_sites_are_not_accepted(client: TestClient):
    # A cross-site form can't send JSON, so a signed-in browser can't be tricked into changes.
    response = client.post(
        "/api/v1/recipes",
        content='{"title": "Injected"}',
        headers={"content-type": "text/plain"},
    )
    assert response.status_code == 422
    assert client.get("/api/v1/recipes").json()["total"] == 0


# Household members


def test_admin_adds_a_member_who_can_sign_in(client: TestClient):
    created = add_marco(client, username="Marco")
    assert created["username"] == "marco" and not created["is_admin"]
    marco = sign_in(client, MARCO)
    assert marco.get("/api/v1/session").json()["user"] == created
    assert [u["display_name"] for u in marco.get("/api/v1/users").json()] == ["Marco", "Rosa"]


def test_display_name_defaults_to_the_username(client: TestClient):
    assert add_marco(client, display_name="")["display_name"] == "marco"


def test_usernames_are_unique(client: TestClient):
    add_marco(client)
    assert client.post("/api/v1/users", json={**MARCO, "username": "MARCO"}).status_code == 409
    assert len(client.get("/api/v1/users").json()) == 2


def test_members_share_the_cookbook(client: TestClient):
    add_marco(client)
    recipe = client.post("/api/v1/recipes", json={"title": "Pesto"}).json()
    marco = sign_in(client, MARCO)
    assert marco.get(f"/api/v1/recipes/{recipe['id']}").json()["title"] == "Pesto"


def test_only_admins_manage_members(client: TestClient):
    rosa_id = client.get("/api/v1/session").json()["user"]["id"]
    add_marco(client)
    marco = sign_in(client, MARCO)
    other = {"username": "gia", "password": "another-password"}
    assert marco.post("/api/v1/users", json=other).status_code == 403
    assert marco.delete(f"/api/v1/users/{rosa_id}").status_code == 403
    reset = {"new_password": "hijacked-password"}
    assert marco.put(f"/api/v1/users/{rosa_id}/password", json=reset).status_code == 403
    assert len(client.get("/api/v1/users").json()) == 2
    sign_in(client)  # Rosa's password still works


def test_removing_a_member_signs_them_out(client: TestClient):
    marco_id = add_marco(client)["id"]
    marco = sign_in(client, MARCO)
    assert client.delete(f"/api/v1/users/{marco_id}").status_code == 204
    assert marco.get("/api/v1/session").status_code == 401
    assert client.delete(f"/api/v1/users/{marco_id}").status_code == 404
    response = TestClient(client.app).post(
        "/api/v1/session", json={"username": "marco", "password": MARCO["password"]}
    )
    assert response.status_code == 401


def test_admins_cannot_remove_themselves(client: TestClient):
    rosa_id = client.get("/api/v1/session").json()["user"]["id"]
    assert client.delete(f"/api/v1/users/{rosa_id}").status_code == 409
    assert client.get("/api/v1/session").status_code == 200


# Passwords


def test_changing_your_password_needs_the_current_one(client: TestClient):
    marco_id = add_marco(client)["id"]
    marco = sign_in(client, MARCO)
    url = f"/api/v1/users/{marco_id}/password"
    new = "a-brand-new-password"
    assert marco.put(url, json={"new_password": new}).status_code == 403
    wrong = {"new_password": new, "current_password": "not-it-at-all"}
    assert marco.put(url, json=wrong).status_code == 403
    assert (
        marco.put(url, json={"new_password": "short", "current_password": "x"}).status_code == 422
    )
    sign_in(client, MARCO)  # unchanged so far

    elsewhere = sign_in(client, MARCO)
    right = {"new_password": new, "current_password": MARCO["password"]}
    assert marco.put(url, json=right).status_code == 204
    # This device stays signed in; the others are signed out; only the new password works.
    assert marco.get("/api/v1/session").status_code == 200
    assert elsewhere.get("/api/v1/session").status_code == 401
    sign_in(client, MARCO, password=new)
    old = {"username": "marco", "password": MARCO["password"]}
    assert TestClient(client.app).post("/api/v1/session", json=old).status_code == 401


def test_an_admin_can_reset_a_members_password(client: TestClient):
    marco_id = add_marco(client)["id"]
    marco = sign_in(client, MARCO)
    reset = {"new_password": "reset-by-the-admin"}
    assert client.put(f"/api/v1/users/{marco_id}/password", json=reset).status_code == 204
    assert marco.get("/api/v1/session").status_code == 401
    sign_in(client, MARCO, password="reset-by-the-admin")
    assert client.get("/api/v1/session").status_code == 200
