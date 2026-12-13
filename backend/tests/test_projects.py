"""Module 2 - projects: CRUD, visibility, pagination, search, soft delete."""
import pytest
from conftest import assert_error

from app.models import ProjectMember

PROJECT = {
    "name": "Green Valley Villa",
    "client_name": "Sharma Family",
    "location": "Pune, Maharashtra",
    "start_date": "2026-01-10",
    "end_date": "2026-12-20",
    "budget": "4500000.00",
}


def create(client, headers, **overrides):
    return client.post("/api/projects", headers=headers, json={**PROJECT, **overrides})


def add_member(project_id, user, role=None):
    from app.extensions import db

    db.session.add(ProjectMember(project_id=project_id, user_id=user.id, project_role=role or user.role))
    db.session.commit()


# ---------- create ----------

def test_pm_creates_project_and_becomes_member(client, make_user, headers_for):
    pm = make_user(role="project_manager")
    r = create(client, headers_for(pm))
    assert r.status_code == 201
    p = r.get_json()["project"]
    assert p["name"] == PROJECT["name"] and p["budget"] == "4500000.00" and p["status"] == "planning"
    assert p["created_by"] == pm.id
    assert p["my_role"] == "project_manager" and p["permissions"]["can_manage"] is True
    assert p["member_count"] == 1
    assert p["progress_percent"] is None  # no areas yet -> no progress figure
    assert p["areas"] == []


def test_admin_creates_project_without_membership(client, make_user, headers_for):
    admin = make_user(role="admin")
    r = create(client, headers_for(admin))
    assert r.status_code == 201
    assert r.get_json()["project"]["member_count"] == 0


@pytest.mark.parametrize("role", ["site_engineer", "worker"])
def test_engineer_and_worker_cannot_create(client, make_user, headers_for, role):
    assert_error(create(client, headers_for(make_user(role=role))), 403, "FORBIDDEN")


def test_create_validation(client, make_user, headers_for):
    h = headers_for(make_user(role="admin"))
    err = assert_error(create(client, h, end_date="2025-01-01"), 422, "VALIDATION_ERROR")
    assert "end_date" in err["details"]
    err = assert_error(create(client, h, budget="-5"), 422, "VALIDATION_ERROR")
    assert "budget" in err["details"]
    err = assert_error(create(client, h, status="flying"), 422, "VALIDATION_ERROR")
    assert "status" in err["details"]
    err = assert_error(client.post("/api/projects", headers=h, json={}), 422, "VALIDATION_ERROR")
    assert {"name", "client_name", "location", "start_date", "budget"} <= set(err["details"])


def test_end_date_optional(client, make_user, headers_for):
    h = headers_for(make_user(role="admin"))
    r = create(client, h, end_date=None)
    assert r.status_code == 201 and r.get_json()["project"]["end_date"] is None


# ---------- list / visibility ----------

def test_visibility_rules(client, make_user, headers_for):
    admin = make_user(role="admin")
    eng = make_user(role="site_engineer")
    worker = make_user(role="worker")
    other_pm = make_user(role="project_manager")
    ids = [create(client, headers_for(admin), name=f"Project {i}").get_json()["project"]["id"] for i in range(3)]
    add_member(ids[0], eng)
    add_member(ids[1], worker)

    def names(user):
        return [p["name"] for p in client.get("/api/projects", headers=headers_for(user)).get_json()["items"]]

    assert len(names(admin)) == 3
    assert names(eng) == ["Project 0"]
    assert names(worker) == ["Project 1"]
    assert names(other_pm) == []

    # Non-members get 404, not 403, so project existence is not revealed.
    assert_error(client.get(f"/api/projects/{ids[2]}", headers=headers_for(eng)), 404, "NOT_FOUND")
    r = client.get(f"/api/projects/{ids[0]}", headers=headers_for(eng))
    assert r.status_code == 200
    assert r.get_json()["project"]["permissions"] == {
        "can_view": True, "can_manage": False, "can_update_stages": True, "can_verify_stages": False}


def test_pagination_search_and_status_filter(client, make_user, headers_for):
    h = headers_for(make_user(role="admin"))
    for i in range(7):
        create(client, h, name=f"Tower {i}", client_name="Acme Builders" if i < 2 else "Other Client")
    create(client, h, name="Riverside Mall", location="Nashik", status="active")

    r = client.get("/api/projects?page=2&per_page=3", headers=h).get_json()
    assert r["total"] == 8 and r["pages"] == 3 and r["page"] == 2 and len(r["items"]) == 3

    r = client.get("/api/projects?search=acme", headers=h).get_json()
    assert r["total"] == 2
    r = client.get("/api/projects?search=nashik", headers=h).get_json()
    assert [p["name"] for p in r["items"]] == ["Riverside Mall"]
    r = client.get("/api/projects?status=active", headers=h).get_json()
    assert r["total"] == 1
    assert_error(client.get("/api/projects?status=bogus", headers=h), 422, "VALIDATION_ERROR")


def test_list_requires_login(client):
    assert_error(client.get("/api/projects"), 401, "AUTH_REQUIRED")


# ---------- update / delete ----------

def test_pm_member_can_update(client, make_user, headers_for):
    pm = make_user(role="project_manager")
    pid = create(client, headers_for(pm)).get_json()["project"]["id"]
    r = client.patch(f"/api/projects/{pid}", headers=headers_for(pm), json={"status": "active", "budget": 5000000})
    assert r.status_code == 200
    p = r.get_json()["project"]
    assert p["status"] == "active" and p["budget"] == "5000000.00" and p["name"] == PROJECT["name"]


def test_update_checks_dates_against_existing(client, make_user, headers_for):
    h = headers_for(make_user(role="admin"))
    pid = create(client, h).get_json()["project"]["id"]
    r = client.patch(f"/api/projects/{pid}", headers=h, json={"end_date": "2025-06-01"})
    assert_error(r, 422, "VALIDATION_ERROR")


def test_non_member_pm_and_engineer_cannot_update(client, make_user, headers_for):
    admin = make_user(role="admin")
    eng = make_user(role="site_engineer")
    other_pm = make_user(role="project_manager")
    pid = create(client, headers_for(admin)).get_json()["project"]["id"]
    add_member(pid, eng)
    assert_error(client.patch(f"/api/projects/{pid}", headers=headers_for(eng), json={"name": "X Y"}), 403)
    assert_error(client.patch(f"/api/projects/{pid}", headers=headers_for(other_pm), json={"name": "X Y"}), 404)


def test_demoted_pm_loses_management(client, make_user, headers_for):
    admin = make_user(role="admin")
    pm = make_user(role="project_manager")
    pid = create(client, headers_for(pm)).get_json()["project"]["id"]
    client.patch(f"/api/users/{pm.id}/role", headers=headers_for(admin), json={"role": "worker"})
    r = client.patch(f"/api/projects/{pid}", headers=headers_for(pm), json={"name": "Renamed"})
    assert_error(r, 403, "FORBIDDEN")


def test_delete_is_soft_and_hidden_by_default(client, make_user, headers_for):
    h = headers_for(make_user(role="admin"))
    pid = create(client, h).get_json()["project"]["id"]
    r = client.delete(f"/api/projects/{pid}", headers=h)
    assert r.status_code == 200 and r.get_json()["project"]["status"] == "cancelled"
    assert client.get("/api/projects", headers=h).get_json()["total"] == 0
    assert client.get("/api/projects?status=cancelled", headers=h).get_json()["total"] == 1
    assert client.get(f"/api/projects/{pid}", headers=h).status_code == 200


def test_unknown_project_404(client, make_user, headers_for):
    assert_error(client.get("/api/projects/999", headers=headers_for(make_user(role="admin"))), 404, "NOT_FOUND")


def test_meta(client, make_user, headers_for):
    r = client.get("/api/projects/meta", headers=headers_for(make_user())).get_json()
    assert [s["stage"] for s in r["stages"]][:2] == ["excavation", "foundation"]
    assert sum(s["default_weight"] for s in r["stages"]) == 100
