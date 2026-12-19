"""Module 1 - authentication: register, login, refresh, logout, /me."""
from conftest import PASSWORD, assert_error

VALID = {"name": "Ravi Kumar", "email": "Ravi@Example.com", "phone": "+91 98765 43210", "password": "Secret123"}


def login(client, email, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


# ---------- register ----------

def test_register_creates_worker(client):
    r = client.post("/api/auth/register", json=VALID)
    assert r.status_code == 201
    user = r.get_json()["user"]
    assert user["role"] == "worker"
    assert user["email"] == "ravi@example.com"  # normalised
    assert user["is_active"] is True
    assert "password" not in user and "password_hash" not in user


def test_register_cannot_choose_admin_role(client):
    r = client.post("/api/auth/register", json={**VALID, "role": "admin"})
    assert r.status_code == 201
    assert r.get_json()["user"]["role"] == "worker"


def test_register_duplicate_email_case_insensitive(client):
    client.post("/api/auth/register", json=VALID)
    r = client.post("/api/auth/register", json={**VALID, "email": "RAVI@example.COM"})
    assert_error(r, 409, "EMAIL_EXISTS")


def test_register_validation_errors(client):
    r = client.post("/api/auth/register", json={"name": "A", "email": "not-an-email", "password": "short"})
    err = assert_error(r, 422, "VALIDATION_ERROR")
    assert {"name", "email", "password"} <= set(err["details"])


def test_register_password_needs_letter_and_number(client):
    r = client.post("/api/auth/register", json={**VALID, "password": "onlyletters"})
    err = assert_error(r, 422, "VALIDATION_ERROR")
    assert "password" in err["details"]


def test_register_rejects_bad_phone(client):
    r = client.post("/api/auth/register", json={**VALID, "phone": "abc"})
    assert_error(r, 422, "VALIDATION_ERROR")


import pytest  # noqa: E402


@pytest.mark.parametrize("phone", ["9876543210", "+91 98765 43210", "(+91) 98765-43210", "020.2345.6789", "+919876543210"])
def test_register_accepts_common_phone_formats(client, phone):
    r = client.post("/api/auth/register", json={**VALID, "email": f"p{abs(hash(phone))}@example.com", "phone": phone})
    assert r.status_code == 201, r.get_json()
    assert r.get_json()["user"]["phone"] == phone


@pytest.mark.parametrize("phone", ["12345", "98765abc10", "++919876543210", "+91 98765 43210 9999"])
def test_register_rejects_wrong_phone_with_example(client, phone):
    r = client.post("/api/auth/register", json={**VALID, "phone": phone})
    assert_error(r, 422, "VALIDATION_ERROR")
    assert "9876543210" in r.get_json()["error"]["details"]["phone"][0]


def test_register_requires_json_body(client):
    r = client.post("/api/auth/register", data="not json", content_type="text/plain")
    assert_error(r, 400, "INVALID_JSON")


# ---------- login ----------

def test_login_returns_tokens(client, make_user):
    user = make_user(role="site_engineer", email="eng@example.com")
    r = login(client, "ENG@example.com")
    assert r.status_code == 200
    body = r.get_json()
    assert body["access_token"] and body["refresh_token"]
    assert body["token_type"] == "Bearer"
    assert body["user"]["id"] == user.id


def test_login_wrong_password_and_unknown_email_same_error(client, make_user):
    make_user(email="a@example.com")
    e1 = assert_error(login(client, "a@example.com", "WrongPass1"), 401, "INVALID_CREDENTIALS")
    e2 = assert_error(login(client, "nobody@example.com"), 401, "INVALID_CREDENTIALS")
    assert e1["message"] == e2["message"]


def test_login_inactive_user_refused(client, make_user):
    make_user(email="off@example.com", is_active=False)
    assert_error(login(client, "off@example.com"), 403, "ACCOUNT_INACTIVE")


# ---------- me / tokens ----------

def test_me_requires_token(client):
    assert_error(client.get("/api/auth/me"), 401, "AUTH_REQUIRED")


def test_me_with_token(client, make_user):
    make_user(email="me@example.com")
    token = login(client, "me@example.com").get_json()["access_token"]
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.get_json()["user"]["email"] == "me@example.com"


def test_tampered_token_rejected(client, make_user):
    make_user(email="t@example.com")
    token = login(client, "t@example.com").get_json()["access_token"]
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token[:-4]}abcd"})
    assert_error(r, 401, "INVALID_TOKEN")


def test_refresh_issues_new_access_token(client, make_user):
    make_user(email="r@example.com")
    tokens = login(client, "r@example.com").get_json()
    r = client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert r.status_code == 200
    new_access = r.get_json()["access_token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_access}"}).status_code == 200


def test_refresh_rejects_access_token(client, make_user):
    make_user(email="r2@example.com")
    tokens = login(client, "r2@example.com").get_json()
    r = client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert r.status_code in (401, 422)
    assert "error" in r.get_json()


def test_logout_revokes_access_and_refresh_tokens(client, make_user):
    make_user(email="lo@example.com")
    tokens = login(client, "lo@example.com").get_json()
    auth = {"Authorization": f"Bearer {tokens['access_token']}"}
    r = client.post("/api/auth/logout", headers=auth, json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200

    assert_error(client.get("/api/auth/me", headers=auth), 401, "TOKEN_REVOKED")
    r = client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert_error(r, 401, "TOKEN_REVOKED")


def test_logout_without_body(client, make_user):
    make_user(email="lo2@example.com")
    token = login(client, "lo2@example.com").get_json()["access_token"]
    r = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200


def test_logout_rejects_someone_elses_refresh_token(client, make_user):
    make_user(email="x@example.com")
    make_user(email="y@example.com")
    tx = login(client, "x@example.com").get_json()
    ty = login(client, "y@example.com").get_json()
    r = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {tx['access_token']}"},
        json={"refresh_token": ty["refresh_token"]},
    )
    assert_error(r, 400, "INVALID_TOKEN")


def test_deactivated_user_token_stops_working(client, make_user, headers_for):
    admin = make_user(role="admin")
    worker = make_user(email="w@example.com")
    token = login(client, "w@example.com").get_json()["access_token"]
    client.patch(f"/api/users/{worker.id}/status", headers=headers_for(admin), json={"is_active": False})
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert_error(r, 401, "ACCOUNT_UNAVAILABLE")


def test_password_is_hashed_with_bcrypt(make_user):
    user = make_user()
    assert user.password_hash.startswith("$2")
    assert user.check_password(PASSWORD)
    assert not user.check_password("wrong")


# ---------- display preferences (theme) ----------

def test_new_user_theme_follows_system(client):
    user = client.post("/api/auth/register", json=VALID).get_json()["user"]
    assert user["theme"] == "system"


def test_user_sets_own_theme(client, make_user, headers_for):
    user = make_user(role="worker")
    h = headers_for(user)
    r = client.patch("/api/auth/me/preferences", json={"theme": "dark"}, headers=h)
    assert r.status_code == 200
    assert r.get_json()["user"]["theme"] == "dark"
    # the same choice comes back on the next /me, so the website and the app match
    assert client.get("/api/auth/me", headers=h).get_json()["user"]["theme"] == "dark"
    assert client.patch("/api/auth/me/preferences", json={"theme": "light"}, headers=h).get_json()["user"]["theme"] == "light"


def test_theme_must_be_known(client, make_user, headers_for):
    h = headers_for(make_user())
    r = client.patch("/api/auth/me/preferences", json={"theme": "purple"}, headers=h)
    assert_error(r, 422)
    assert "theme" in r.get_json()["error"]["details"]
    assert_error(client.patch("/api/auth/me/preferences", json={}, headers=h), 422)
    # other fields are ignored: this endpoint can never change the role
    r = client.patch("/api/auth/me/preferences", json={"theme": "dark", "role": "admin"}, headers=h)
    assert r.status_code == 200 and r.get_json()["user"]["role"] == "worker"


def test_theme_needs_login(client):
    assert_error(client.patch("/api/auth/me/preferences", json={"theme": "dark"}), 401, "AUTH_REQUIRED")


def test_theme_change_touches_only_own_account(client, make_user, headers_for):
    a, b = make_user(), make_user()
    client.patch("/api/auth/me/preferences", json={"theme": "dark"}, headers=headers_for(a))
    assert client.get("/api/auth/me", headers=headers_for(b)).get_json()["user"]["theme"] == "system"
