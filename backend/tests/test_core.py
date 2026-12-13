"""Module 1 - health check, error format, seed command."""
from conftest import assert_error

from app.models import User


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok", "database": "ok"}


def test_unknown_route_uses_json_error_format(client):
    assert_error(client.get("/api/does-not-exist"), 404, "NOT_FOUND")


def test_wrong_method_uses_json_error_format(client):
    assert_error(client.get("/api/auth/login"), 405, "METHOD_NOT_ALLOWED")


def test_seed_admin_creates_once(app):
    runner = app.test_cli_runner()
    args = ["seed-admin", "--name", "Boss", "--email", "Boss@Example.com", "--password", "Admin1234"]
    result = runner.invoke(args=args)
    assert result.exit_code == 0, result.output
    assert "Admin user created" in result.output
    admin = User.query.filter_by(email="boss@example.com").one()
    assert admin.role == "admin" and admin.is_active

    again = runner.invoke(args=args)
    assert again.exit_code == 0
    assert "already exists" in again.output
    assert User.query.count() == 1


def test_seed_admin_rejects_weak_password(app):
    result = app.test_cli_runner().invoke(args=["seed-admin", "--email", "a@b.com", "--password", "weak"])
    assert result.exit_code != 0
    assert User.query.count() == 0


def test_seed_admin_requires_credentials(app, monkeypatch):
    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    result = app.test_cli_runner().invoke(args=["seed-admin"])
    assert result.exit_code != 0
    assert "ADMIN_EMAIL" in result.output
