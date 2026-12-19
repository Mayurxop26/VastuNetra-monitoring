import re

from marshmallow import ValidationError, fields, validate, validates

from ..models.user import ROLES, THEMES
from . import BaseSchema

PHONE_CHARS_RE = re.compile(r"^\(?\+?[0-9\s().-]+$")
PHONE_MESSAGE = "Enter a valid phone number: 7 to 15 digits, e.g. 9876543210 or +91 98765 43210."


def is_valid_phone(value: str) -> bool:
    """Digits with optional leading +, spaces, dashes, dots and brackets; 7-15 digits in total."""
    if not PHONE_CHARS_RE.match(value):
        return False
    return 7 <= sum(ch.isdigit() for ch in value) <= 15


def validate_password_strength(value: str) -> None:
    if len(value) < 8:
        raise ValidationError("Password must be at least 8 characters.")
    if len(value.encode("utf-8")) > 72:
        raise ValidationError("Password must be at most 72 bytes.")
    if not re.search(r"[A-Za-z]", value) or not re.search(r"[0-9]", value):
        raise ValidationError("Password must contain at least one letter and one number.")


class RegisterSchema(BaseSchema):
    name = fields.String(required=True, validate=validate.Length(min=2, max=120))
    email = fields.Email(required=True, validate=validate.Length(max=255))
    phone = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=20))
    password = fields.String(required=True, load_only=True, validate=validate_password_strength)

    @validates("phone")
    def validate_phone(self, value, **kwargs):
        if value and not is_valid_phone(value):
            raise ValidationError(PHONE_MESSAGE)


class LoginSchema(BaseSchema):
    email = fields.Email(required=True)
    password = fields.String(required=True, load_only=True, validate=validate.Length(min=1, max=200))


class LogoutSchema(BaseSchema):
    refresh_token = fields.String(load_default=None, allow_none=True)


class UserUpdateSchema(BaseSchema):
    """Admin edit of a user's details. Send only the fields to change; phone null or "" clears it."""

    name = fields.String(validate=validate.Length(min=2, max=120))
    email = fields.Email(validate=validate.Length(max=255))
    phone = fields.String(allow_none=True, validate=validate.Length(max=20))

    @validates("phone")
    def validate_phone(self, value, **kwargs):
        if value and not is_valid_phone(value):
            raise ValidationError(PHONE_MESSAGE)


class UserCreateSchema(RegisterSchema):
    role = fields.String(required=True, validate=validate.OneOf(ROLES))


class RoleUpdateSchema(BaseSchema):
    role = fields.String(required=True, validate=validate.OneOf(ROLES))


class StatusUpdateSchema(BaseSchema):
    is_active = fields.Boolean(required=True)


class PreferencesSchema(BaseSchema):
    """The logged-in user's own display settings. Send only what changes."""

    theme = fields.String(required=True, validate=validate.OneOf(THEMES))
