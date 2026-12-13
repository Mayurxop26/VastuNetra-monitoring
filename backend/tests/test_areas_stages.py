"""Module 2 - site areas, stages, weights, progress and members."""
import pytest
from conftest import assert_error

from app.extensions import db
from app.models import ProjectMember
from app.models.project import DEFAULT_STAGE_WEIGHTS, STAGES

PROJECT = {"name": "Sunrise Apartments", "client_name": "Patil Builders", "location": "Nagpur",
           "start_date": "2026-02-01", "budget": 1000000}


@pytest.fixture
def setup(client, make_user, headers_for):
    """Admin-created project with a PM, an engineer and a worker assigned."""
    admin = make_user(role="admin")
    pm = make_user(role="project_manager")
    eng = make_user(role="site_engineer")
    worker = make_user(role="worker")
    outsider = make_user(role="site_engineer")
    pid = client.post("/api/projects", headers=headers_for(admin), json=PROJECT).get_json()["project"]["id"]
    for u in (pm, eng, worker):
        db.session.add(ProjectMember(project_id=pid, user_id=u.id, project_role=u.role))
    db.session.commit()
    return {"pid": pid, "admin": admin, "pm": pm, "eng": eng, "worker": worker, "outsider": outsider,
            "h": {k: headers_for(v) for k, v in
                  {"admin": admin, "pm": pm, "eng": eng, "worker": worker, "outsider": outsider}.items()}}


def add_area(client, s, name="Ground Floor - Bedroom 1", who="pm", **extra):
    return client.post(f"/api/projects/{s['pid']}/areas", headers=s["h"][who], json={"name": name, **extra})


def set_stage(client, s, area_id, stage, status, who="eng"):
    return client.patch(f"/api/areas/{area_id}/stages/{stage}", headers=s["h"][who], json={"status": status})


# ---------- areas ----------

def test_area_gets_all_8_stages_with_default_weights(client, setup):
    r = add_area(client, setup, area_type="room")
    assert r.status_code == 201
    area = r.get_json()["area"]
    assert [s["stage"] for s in area["stages"]] == list(STAGES)
    assert {s["stage"]: s["weight_percent"] for s in area["stages"]} == DEFAULT_STAGE_WEIGHTS
    assert all(s["status"] == "not_started" for s in area["stages"])
    assert area["progress_percent"] == 0
    assert area["stages"][2]["label"] == "RCC/Structure"


def test_area_with_custom_weights(client, setup):
    weights = {s: 0 for s in STAGES} | {"brickwork": 50, "plastering": 50}
    r = add_area(client, setup, weights=weights)
    assert r.status_code == 201
    got = {s["stage"]: s["weight_percent"] for s in r.get_json()["area"]["stages"]}
    assert got == weights


def test_area_custom_weights_must_total_100(client, setup):
    weights = dict(DEFAULT_STAGE_WEIGHTS, finishing=11)
    err = assert_error(add_area(client, setup, weights=weights), 422, "VALIDATION_ERROR")
    assert "101" in str(err["details"])


def test_duplicate_area_name_case_insensitive(client, setup):
    add_area(client, setup, name="Kitchen")
    assert_error(add_area(client, setup, name="kitchen"), 409, "AREA_EXISTS")


def test_area_invalid_type(client, setup):
    assert_error(add_area(client, setup, area_type="garage"), 422, "VALIDATION_ERROR")


@pytest.mark.parametrize("who,status", [("eng", 403), ("worker", 403), ("outsider", 404)])
def test_only_managers_add_areas(client, setup, who, status):
    assert_error(add_area(client, setup, who=who), status)


def test_rename_and_delete_area(client, setup):
    aid = add_area(client, setup).get_json()["area"]["id"]
    add_area(client, setup, name="Hall")
    r = client.patch(f"/api/areas/{aid}", headers=setup["h"]["pm"], json={"name": "Master Bedroom", "area_type": "room"})
    assert r.status_code == 200 and r.get_json()["area"]["name"] == "Master Bedroom"
    assert_error(client.patch(f"/api/areas/{aid}", headers=setup["h"]["pm"], json={"name": "HALL"}), 409)
    assert_error(client.delete(f"/api/areas/{aid}", headers=setup["h"]["eng"]), 403)
    assert client.delete(f"/api/areas/{aid}", headers=setup["h"]["pm"]).status_code == 200
    assert_error(client.get(f"/api/areas/{aid}", headers=setup["h"]["pm"]), 404)


def test_outsider_cannot_see_area(client, setup):
    aid = add_area(client, setup).get_json()["area"]["id"]
    assert_error(client.get(f"/api/areas/{aid}", headers=setup["h"]["outsider"]), 404, "NOT_FOUND")
    assert client.get(f"/api/areas/{aid}/stages", headers=setup["h"]["worker"]).status_code == 200


# ---------- stages ----------

def test_engineer_updates_stage_status(client, setup):
    aid = add_area(client, setup).get_json()["area"]["id"]
    r = set_stage(client, setup, aid, "brickwork", "in_progress")
    assert r.status_code == 200
    body = r.get_json()
    assert body["stage"]["status"] == "in_progress"
    assert body["stage"]["updated_by"] == setup["eng"].id
    assert body["area_progress_percent"] == 7.5  # 15 * 0.5


def test_engineer_cannot_verify_pm_can(client, setup):
    aid = add_area(client, setup).get_json()["area"]["id"]
    set_stage(client, setup, aid, "excavation", "completed")
    assert_error(set_stage(client, setup, aid, "excavation", "verified"), 403, "FORBIDDEN")
    assert set_stage(client, setup, aid, "excavation", "verified", who="pm").status_code == 200
    # Engineer also cannot "un-verify" a verified stage.
    assert_error(set_stage(client, setup, aid, "excavation", "in_progress"), 403, "FORBIDDEN")


def test_worker_cannot_update_stages(client, setup):
    aid = add_area(client, setup).get_json()["area"]["id"]
    assert_error(set_stage(client, setup, aid, "brickwork", "completed", who="worker"), 403, "FORBIDDEN")


def test_stage_errors(client, setup):
    aid = add_area(client, setup).get_json()["area"]["id"]
    assert_error(set_stage(client, setup, aid, "roofing", "completed"), 404, "NOT_FOUND")
    assert_error(set_stage(client, setup, aid, "brickwork", "half_done"), 422, "VALIDATION_ERROR")


# ---------- weights ----------

def test_set_stage_weights(client, setup):
    aid = add_area(client, setup).get_json()["area"]["id"]
    weights = {s: 12 for s in STAGES} | {"finishing": 16}
    r = client.put(f"/api/areas/{aid}/stage-weights", headers=setup["h"]["pm"], json={"weights": weights})
    assert r.status_code == 200
    assert {s["stage"]: s["weight_percent"] for s in r.get_json()["area"]["stages"]} == weights


@pytest.mark.parametrize("weights", [
    {s: 12 for s in STAGES},                                    # totals 96
    {s: 12.5 for s in STAGES},                                  # not whole numbers
    {"brickwork": 100},                                         # missing stages
    {s: 12 for s in STAGES} | {"finishing": 16, "roofing": 0},  # unknown stage
    {s: 0 for s in STAGES} | {"brickwork": 150, "painting": -50},  # out of range
])
def test_invalid_weights_rejected(client, setup, weights):
    aid = add_area(client, setup).get_json()["area"]["id"]
    r = client.put(f"/api/areas/{aid}/stage-weights", headers=setup["h"]["pm"], json={"weights": weights})
    assert_error(r, 422, "VALIDATION_ERROR")


def test_engineer_cannot_change_weights(client, setup):
    aid = add_area(client, setup).get_json()["area"]["id"]
    r = client.put(f"/api/areas/{aid}/stage-weights", headers=setup["h"]["eng"],
                   json={"weights": DEFAULT_STAGE_WEIGHTS})
    assert_error(r, 403, "FORBIDDEN")


# ---------- progress ----------

def test_project_progress_is_average_of_areas(client, setup):
    a1 = add_area(client, setup, name="Bedroom 1").get_json()["area"]["id"]
    add_area(client, setup, name="Bedroom 2")
    set_stage(client, setup, a1, "excavation", "completed")   # 5
    set_stage(client, setup, a1, "foundation", "completed")   # 10
    set_stage(client, setup, a1, "rcc_structure", "in_progress")  # 20 * 0.5 = 10
    set_stage(client, setup, a1, "excavation", "verified", who="pm")  # still 5

    p = client.get(f"/api/projects/{setup['pid']}", headers=setup["h"]["worker"]).get_json()["project"]
    areas = {a["name"]: a["progress_percent"] for a in p["areas"]}
    assert areas == {"Bedroom 1": 25.0, "Bedroom 2": 0.0}
    assert p["progress_percent"] == 12.5
    assert p["progress_source"] == "manual_stage_status"
    assert p["stage_summary"] == {"not_started": 13, "in_progress": 1, "completed": 1, "verified": 1}


# ---------- members ----------

def test_list_members_visible_to_members(client, setup):
    r = client.get(f"/api/projects/{setup['pid']}/members", headers=setup["h"]["worker"])
    assert r.status_code == 200
    assert {m["user_id"] for m in r.get_json()["items"]} == {setup["pm"].id, setup["eng"].id, setup["worker"].id}
    assert_error(client.get(f"/api/projects/{setup['pid']}/members", headers=setup["h"]["outsider"]), 404)


def test_pm_adds_and_removes_member(client, setup, make_user):
    new_worker = make_user(role="worker")
    url = f"/api/projects/{setup['pid']}/members"
    r = client.post(url, headers=setup["h"]["pm"], json={"user_id": new_worker.id})
    assert r.status_code == 201 and r.get_json()["member"]["project_role"] == "worker"
    assert_error(client.post(url, headers=setup["h"]["pm"], json={"user_id": new_worker.id}), 409, "ALREADY_MEMBER")
    assert client.delete(f"{url}/{new_worker.id}", headers=setup["h"]["pm"]).status_code == 200
    assert_error(client.delete(f"{url}/{new_worker.id}", headers=setup["h"]["pm"]), 404)


def test_member_rules(client, setup, make_user):
    url = f"/api/projects/{setup['pid']}/members"
    h = setup["h"]["admin"]
    worker = make_user(role="worker")
    inactive = make_user(role="site_engineer", is_active=False)
    admin2 = make_user(role="admin")
    engineer = make_user(role="site_engineer")

    assert_error(client.post(url, headers=h, json={"user_id": worker.id, "project_role": "project_manager"}), 422)
    assert_error(client.post(url, headers=h, json={"user_id": inactive.id}), 422)
    assert_error(client.post(url, headers=h, json={"user_id": admin2.id}), 422)
    assert_error(client.post(url, headers=h, json={"user_id": 9999}), 404)
    # A higher system role may take a lower project role.
    r = client.post(url, headers=h, json={"user_id": engineer.id, "project_role": "worker"})
    assert r.status_code == 201 and r.get_json()["member"]["project_role"] == "worker"


def test_engineer_cannot_manage_members(client, setup, make_user):
    w = make_user(role="worker")
    url = f"/api/projects/{setup['pid']}/members"
    assert_error(client.post(url, headers=setup["h"]["eng"], json={"user_id": w.id}), 403)
    assert_error(client.delete(f"{url}/{setup['worker'].id}", headers=setup["h"]["eng"]), 403)


def test_pm_cannot_remove_self(client, setup):
    r = client.delete(f"/api/projects/{setup['pid']}/members/{setup['pm'].id}", headers=setup["h"]["pm"])
    assert_error(r, 400, "SELF_MODIFICATION_NOT_ALLOWED")


def test_assignable_users(client, setup, make_user):
    make_user(role="worker", name="Zara New", email="zara@example.com")
    r = client.get(f"/api/projects/{setup['pid']}/assignable-users", headers=setup["h"]["pm"])
    ids = {u["id"] for u in r.get_json()["items"]}
    assert setup["outsider"].id in ids
    assert setup["eng"].id not in ids and setup["admin"].id not in ids
    r = client.get(f"/api/projects/{setup['pid']}/assignable-users?search=zara", headers=setup["h"]["pm"])
    assert [u["email"] for u in r.get_json()["items"]] == ["zara@example.com"]
