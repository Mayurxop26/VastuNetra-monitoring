"""Module 7 - validation of finance input (budget lines, transactions, labour, vendors, reviews)."""
import re
from decimal import Decimal

from marshmallow import ValidationError, fields, pre_load, validate, validates, validates_schema

from ..models.finance import FINANCE_CATEGORIES, PAYMENT_MODES
from ..models.project import STAGES
from ..utils.time import site_today
from . import BaseSchema
from .auth import PHONE_MESSAGE, is_valid_phone
from .project import MAX_BUDGET

MAX_DAYS = Decimal("9999.99")
MAX_RATE = Decimal("9999999999.99")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

# Optional fields: an empty form value ("") means "not given".
_OPTIONAL = ("area_id", "stage", "vendor_id", "reference_no", "amount",
             "labour_worker_id", "labour_worker_name", "labour_days", "labour_rate")


def _money(required: bool = False, allow_zero: bool = False):
    low = Decimal("0") if allow_zero else Decimal("0.01")
    return fields.Decimal(required=required, places=2, allow_none=not required, as_string=False,
                          validate=validate.Range(min=low, max=MAX_BUDGET))


class BudgetLineSchema(BaseSchema):
    category = fields.String(required=True, validate=validate.OneOf(FINANCE_CATEGORIES))
    stage = fields.String(load_default=None, allow_none=True, validate=validate.OneOf(STAGES))
    amount = _money(required=True, allow_zero=True)

    @pre_load
    def empty_stage(self, data, **kwargs):
        if isinstance(data, dict) and data.get("stage") == "":
            data = {**data, "stage": None}
        return data


class BudgetSchema(BaseSchema):
    lines = fields.List(fields.Nested(BudgetLineSchema), required=True)

    @validates_schema(skip_on_field_errors=True)
    def unique_lines(self, data, **kwargs):
        keys = [(line["category"], line.get("stage")) for line in data.get("lines", [])]
        if len(keys) != len(set(keys)):
            raise ValidationError("Each category/stage combination may appear only once.", field_name="lines")


class TransactionSchema(BaseSchema):
    """Create (multipart form) or edit (JSON, partial) a transaction. Labour fields go with category=labour."""

    txn_date = fields.Date(required=True)
    category = fields.String(required=True, validate=validate.OneOf(FINANCE_CATEGORIES))
    description = fields.String(required=True, validate=validate.Length(min=2, max=500))
    amount = _money()
    payment_mode = fields.String(required=True, validate=validate.OneOf(PAYMENT_MODES))
    reference_no = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=100))
    vendor_id = fields.Integer(load_default=None, allow_none=True)
    area_id = fields.Integer(load_default=None, allow_none=True)
    stage = fields.String(load_default=None, allow_none=True, validate=validate.OneOf(STAGES))
    labour_worker_id = fields.Integer(load_default=None, allow_none=True)
    labour_worker_name = fields.String(load_default=None, allow_none=True, validate=validate.Length(min=2, max=150))
    labour_days = fields.Decimal(load_default=None, allow_none=True, places=2,
                                 validate=validate.Range(min=Decimal("0.5"), max=MAX_DAYS))
    labour_rate = fields.Decimal(load_default=None, allow_none=True, places=2,
                                 validate=validate.Range(min=Decimal("0.01"), max=MAX_RATE))

    @pre_load
    def blank_is_none(self, data, **kwargs):
        if hasattr(data, "to_dict"):          # werkzeug MultiDict from a form
            data = data.to_dict()
        if isinstance(data, dict):
            data = {k: (None if k in _OPTIONAL and isinstance(v, str) and not v.strip() else v)
                    for k, v in data.items()}
        return data

    @validates("txn_date")
    def not_in_future(self, value, **kwargs):
        if value > site_today():
            raise ValidationError("The date cannot be in the future.")


class ReviewSchema(BaseSchema):
    note = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=500))


class RejectSchema(BaseSchema):
    note = fields.String(required=True, validate=validate.Length(min=3, max=500,
                                                                 error="Give a reason (3-500 characters)."))


class VendorSchema(BaseSchema):
    name = fields.String(required=True, validate=validate.Length(min=2, max=150))
    phone = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=20))
    gstin = fields.String(load_default=None, allow_none=True)
    address = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=255))
    is_active = fields.Boolean(load_default=True)

    @pre_load
    def normalise(self, data, **kwargs):
        if isinstance(data, dict):
            data = {k: (None if k in ("phone", "gstin", "address") and v == "" else v) for k, v in data.items()}
            if isinstance(data.get("gstin"), str):
                data["gstin"] = data["gstin"].strip().upper()
        return data

    @validates("phone")
    def valid_phone(self, value, **kwargs):
        if value and not is_valid_phone(value):
            raise ValidationError(PHONE_MESSAGE)

    @validates("gstin")
    def valid_gstin(self, value, **kwargs):
        if value and not GSTIN_RE.match(value):
            raise ValidationError("Enter a valid 15-character GSTIN (e.g. 27ABCDE1234F1Z5).")
