"""Custom Flask CLI commands."""
import os

import click
from marshmallow import ValidationError

from .extensions import db
from .models import User
from .models.user import ROLE_ADMIN
from .schemas.auth import UserCreateSchema
from .services.auth_service import create_user, normalize_email


def register_cli(app):
    @app.cli.command("seed-admin")
    @click.option("--name", default=None, help="Admin name (default: ADMIN_NAME from .env)")
    @click.option("--email", default=None, help="Admin email (default: ADMIN_EMAIL from .env)")
    @click.option("--password", default=None, help="Admin password (default: ADMIN_PASSWORD from .env)")
    def seed_admin(name, email, password):
        """Create the first Admin user. Safe to run more than once."""
        name = name or os.getenv("ADMIN_NAME", "System Admin")
        email = email or os.getenv("ADMIN_EMAIL")
        password = password or os.getenv("ADMIN_PASSWORD")
        if not email or not password:
            raise click.ClickException("Set ADMIN_EMAIL and ADMIN_PASSWORD in .env or pass --email/--password.")

        existing = User.query.filter_by(email=normalize_email(email)).first()
        if existing:
            click.echo(f"User {existing.email} already exists (role: {existing.role}). Nothing to do.")
            return

        try:
            data = UserCreateSchema().load({"name": name, "email": email, "password": password, "role": ROLE_ADMIN})
        except ValidationError as err:
            raise click.ClickException(f"Invalid admin details: {err.messages}")

        user = create_user(data["name"], data["email"], data["password"], ROLE_ADMIN)
        click.echo(f"Admin user created: {user.email}")

    @app.cli.command("create-tables")
    def create_tables():
        """Create tables directly (quick local SQLite use only; prefer `flask db upgrade`)."""
        db.create_all()
        click.echo("Tables created.")
