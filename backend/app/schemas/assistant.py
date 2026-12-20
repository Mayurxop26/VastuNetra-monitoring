from marshmallow import fields, validate

from ..services.assistant_nlu import INTENTS
from . import BaseSchema


class AskContextSchema(BaseSchema):
    intent = fields.String(load_default=None, allow_none=True, validate=validate.OneOf(INTENTS))
    project_id = fields.Integer(load_default=None, allow_none=True)
    area_id = fields.Integer(load_default=None, allow_none=True)
    reuse_area = fields.Boolean(load_default=False)


class AskSchema(BaseSchema):
    text = fields.String(required=True, validate=validate.Length(min=1, max=300,
                         error="Type a question of 1 to 300 characters."))
    context = fields.Nested(AskContextSchema, load_default=None, allow_none=True)
    # set when the user answers "Yes" to "Did you mean ...?"
    intent = fields.String(load_default=None, allow_none=True, validate=validate.OneOf(INTENTS))
