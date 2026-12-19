import bcrypt
from flask import current_app

from ..extensions import db
from ..utils.time import utcnow

ROLE_ADMIN = "admin"
ROLE_PROJECT_MANAGER = "project_manager"
ROLE_SITE_ENGINEER = "site_engineer"
ROLE_WORKER = "worker"
ROLES = (ROLE_ADMIN, ROLE_PROJECT_MANAGER, ROLE_SITE_ENGINEER, ROLE_WORKER)

# Colour theme for the website and the app; "system" follows the computer/phone setting.
THEMES = ("system", "light", "dark")

# Higher number = more authority. Used to compare roles.
ROLE_RANK = {ROLE_WORKER: 1, ROLE_SITE_ENGINEER: 2, ROLE_PROJECT_MANAGER: 3, ROLE_ADMIN: 4}


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint(f"role IN {ROLES}", name="valid_role"),
        db.CheckConstraint(f"theme IN {THEMES}", name="valid_theme"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    phone = db.Column(db.String(20))
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), nullable=False, default=ROLE_WORKER)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    theme = db.Column(db.String(10), nullable=False, default="system", server_default="system")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def set_password(self, password: str) -> None:
        rounds = current_app.config.get("BCRYPT_ROUNDS", 12)
        self.password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds)).decode("utf-8")

    def check_password(self, password: str) -> bool:
        try:
            return bcrypt.checkpw(password.encode("utf-8"), self.password_hash.encode("utf-8"))
        except ValueError:
            return False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "phone": self.phone,
            "role": self.role,
            "is_active": self.is_active,
            "theme": self.theme or "system",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<User {self.id} {self.email} {self.role}>"
