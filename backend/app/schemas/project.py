from decimal import Decimal

from marshmallow import ValidationError, fields, validate, validates_schema

from ..models.project import AREA_TYPES, MEMBER_ROLES, PROJECT_STATUSES, STAGE_STATUSES, STAGES
from . import BaseSchema

MAX_BUDGET = Decimal("999999999999.99")


class ProjectSchema(BaseSchema):
    name = fields.String(required=True, validate=validate.Length(min=2, max=200))
    client_name = fields.String(required=True, validate=validate.Length(min=2, max=200))
    location = fields.String(required=True, validate=validate.Length(min=2, max=255))
    start_date = fields.Date(required=True)
    end_date = fields.Date(load_default=None, allow_none=True)
    budget = fields.Decimal(required=True, places=2, validate=validate.Range(min=0, max=MAX_BUDGET))
    status = fields.String(load_default="planning", validate=validate.OneOf(PROJECT_STATUSES))
    # Module 5: optional site position for the photo GPS check (entered manually, no geocoding).
    latitude = fields.Float(load_default=None, allow_none=True, validate=validate.Range(min=-90, max=90))
    longitude = fields.Float(load_default=None, allow_none=True, validate=validate.Range(min=-180, max=180))
    site_radius_m = fields.Integer(load_default=500, validate=validate.Range(min=50, max=50000))

    @validates_schema
    def check_dates(self, data, **kwargs):
        start, end = data.get("start_date"), data.get("end_date")
        if start and end and end < start:
            raise ValidationError("End date cannot be before start date.", field_name="end_date")

    @validates_schema
    def check_coordinates(self, data, partial=False, **kwargs):
        if partial and "latitude" not in data and "longitude" not in data:
            return
        if (data.get("latitude") is None) != (data.get("longitude") is None):
            raise ValidationError("Give both latitude and longitude, or neither.", field_name="latitude")


def _validate_weights(weights: dict) -> None:
    errors = {}
    missing = [s for s in STAGES if s not in weights]
    unknown = [s for s in weights if s not in STAGES]
    if missing:
        errors["missing"] = missing
    if unknown:
        errors["unknown"] = unknown
    if errors:
        raise ValidationError({"weights": [f"Provide a weight for exactly these stages: {', '.join(STAGES)}.", errors]})
    for stage, value in weights.items():
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
            raise ValidationError({"weights": [f"Weight for '{stage}' must be a whole number from 0 to 100."]})
    total = sum(weights.values())
    if total != 100:
        raise ValidationError({"weights": [f"Stage weights must total 100 (currently {total})."]})


class StageWeightsSchema(BaseSchema):
    weights = fields.Dict(keys=fields.String(), values=fields.Raw(), required=True)

    @validates_schema
    def check_weights(self, data, **kwargs):
        _validate_weights(data.get("weights") or {})


class AreaSchema(BaseSchema):
    name = fields.String(required=True, validate=validate.Length(min=1, max=150))
    area_type = fields.String(load_default="room", validate=validate.OneOf(AREA_TYPES))
    weights = fields.Dict(keys=fields.String(), values=fields.Raw(), load_default=None, allow_none=True)

    @validates_schema
    def check_weights(self, data, partial=False, **kwargs):
        if data.get("weights") is not None:
            _validate_weights(data["weights"])


class AreaUpdateSchema(BaseSchema):
    name = fields.String(validate=validate.Length(min=1, max=150))
    area_type = fields.String(validate=validate.OneOf(AREA_TYPES))


class StageStatusSchema(BaseSchema):
    status = fields.String(required=True, validate=validate.OneOf(STAGE_STATUSES))


class MemberSchema(BaseSchema):
    user_id = fields.Integer(required=True, strict=True)
    project_role = fields.String(load_default=None, allow_none=True, validate=validate.OneOf(MEMBER_ROLES))
