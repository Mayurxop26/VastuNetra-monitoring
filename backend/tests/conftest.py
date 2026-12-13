import sys
from pathlib import Path

import pytest
from flask_jwt_extended import create_access_token

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import User  # noqa: E402

PASSWORD = "Password123"


@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_user(app):
    counter = {"n": 0}

    def _make(role="worker", email=None, password=PASSWORD, is_active=True, name=None):
        counter["n"] += 1
        email = email or f"{role}{counter['n']}@example.com"
        user = User(name=name or f"{role.title()} {counter['n']}", email=email, role=role, is_active=is_active)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    return _make


@pytest.fixture
def headers_for(app):
    """Authorization header for a user, built without going through /login."""

    def _headers(user):
        token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
        return {"Authorization": f"Bearer {token}"}

    return _headers


def assert_error(response, status: int, code: str | None = None):
    assert response.status_code == status, response.get_json()
    body = response.get_json()
    assert "error" in body and "code" in body["error"] and "message" in body["error"]
    if code:
        assert body["error"]["code"] == code, body
    return body["error"]
