"""Module 1 - admin user management and role enforcement."""
import pytest
from conftest import assert_error

NEW_USER = {"name": "Priya PM", "email": "priya@example.com", "password": "Secret123", "role": "project_manager"}


@pytest.mark.parametrize("role", ["project_manager", "site_engineer", "worker"])
def test_non_admins_cannot_manage_users(client, make_user, headers_for, role):
    user = make_user(role=role)
    other = make_user()
    h = headers_for(user)
    assert_error(client.get("/api/users", headers=h), 403, "FORBIDDEN")
    assert_error(client.post("/api/users", headers=h, json=NEW_USER), 403, "FORBIDDEN")
    assert_error(client.patch(f"/api/users/{other.id}/role", headers=h, json={"role": "admin"}), 403, "FORBIDDEN")
    assert_error(client.patch(f"/api/users/{other.id}/status", headers=h, json={"is_active": False}), 403)


def test_users_endpoints_require_login(client):
    assert_error(client.get("/api/users"), 401, "AUTH_REQUIRED")


def test_admin_creates_user_with_role(client, make_user, headers_for):
    admin = make_user(role="admin")
    r = client.post("/api/users", headers=headers_for(admin), json=NEW_USER)
    assert r.status_code == 201
    assert r.get_json()["user"]["role"] == "project_manager"
    login = client.post("/api/auth/login", json={"email": "priya@example.com", "password": "Secret123"})
    assert login.status_code == 200


def test_admin_create_user_validation(client, make_user, headers_for):
    admin = make_user(role="admin")
    r = client.post("/api/users", headers=headers_for(admin), json={**NEW_USER, "role": "superuser"})
    err = assert_error(r, 422, "VALIDATION_ERROR")
    assert "role" in err["details"]


def test_admin_create_duplicate_email(client, make_user, headers_for):
    admin = make_user(role="admin", email="admin@example.com")
    r = client.post("/api/users", headers=headers_for(admin), json={**NEW_USER, "email": "ADMIN@example.com"})
    assert_error(r, 409, "EMAIL_EXISTS")


def test_list_users_pagination_search_filters(client, make_user, headers_for):
    admin = make_user(role="admin")
    for i in range(5):
        make_user(role="worker", email=f"worker{i}@site.com", name=f"Worker {i}")
    make_user(role="site_engineer", email="eng@site.com", name="Anita Engineer")
    make_user(role="worker", email="gone@site.com", is_active=False)
    h = headers_for(admin)

    r = client.get("/api/users?page=1&per_page=3", headers=h).get_json()
    assert r["total"] == 8 and r["pages"] == 3 and len(r["items"]) == 3

    r = client.get("/api/users?search=anita", headers=h).get_json()
    assert [u["email"] for u in r["items"]] == ["eng@site.com"]

    r = client.get("/api/users?role=worker&is_active=true", headers=h).get_json()
    assert r["total"] == 5

    r = client.get("/api/users?is_active=false", headers=h).get_json()
    assert [u["email"] for u in r["items"]] == ["gone@site.com"]


def test_list_users_bad_params(client, make_user, headers_for):
    h = headers_for(make_user(role="admin"))
    assert_error(client.get("/api/users?per_page=1000", headers=h), 422, "VALIDATION_ERROR")
    assert_error(client.get("/api/users?page=abc", headers=h), 422, "VALIDATION_ERROR")
    assert_error(client.get("/api/users?role=king", headers=h), 422, "VALIDATION_ERROR")


def test_admin_changes_role(client, make_user, headers_for):
    admin = make_user(role="admin")
    worker = make_user()
    r = client.patch(f"/api/users/{worker.id}/role", headers=headers_for(admin), json={"role": "site_engineer"})
    assert r.status_code == 200
    assert r.get_json()["user"]["role"] == "site_engineer"


def test_admin_deactivates_and_reactivates(client, make_user, headers_for):
    admin = make_user(role="admin")
    worker = make_user(email="w@example.com")
    h = headers_for(admin)
    r = client.patch(f"/api/users/{worker.id}/status", headers=h, json={"is_active": False})
    assert r.get_json()["user"]["is_active"] is False
    login = client.post("/api/auth/login", json={"email": "w@example.com", "password": "Password123"})
    assert_error(login, 403, "ACCOUNT_INACTIVE")
    r = client.patch(f"/api/users/{worker.id}/status", headers=h, json={"is_active": True})
    assert r.get_json()["user"]["is_active"] is True


def test_admin_cannot_modify_self(client, make_user, headers_for):
    admin = make_user(role="admin")
    h = headers_for(admin)
    assert_error(client.patch(f"/api/users/{admin.id}/role", headers=h, json={"role": "worker"}), 400,
                 "SELF_MODIFICATION_NOT_ALLOWED")
    assert_error(client.patch(f"/api/users/{admin.id}/status", headers=h, json={"is_active": False}), 400,
                 "SELF_MODIFICATION_NOT_ALLOWED")


def test_unknown_user_404(client, make_user, headers_for):
    h = headers_for(make_user(role="admin"))
    assert_error(client.patch("/api/users/9999/role", headers=h, json={"role": "worker"}), 404, "NOT_FOUND")
    assert_error(client.get("/api/users/9999", headers=h), 404, "NOT_FOUND")
