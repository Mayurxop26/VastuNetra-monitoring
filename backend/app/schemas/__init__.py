from marshmallow import EXCLUDE, Schema, pre_load


class BaseSchema(Schema):
    """Ignores unknown fields and trims whitespace from string values."""

    class Meta:
        unknown = EXCLUDE

    @pre_load
    def strip_strings(self, data, **kwargs):
        if isinstance(data, dict):
            return {k: (v.strip() if isinstance(v, str) else v) for k, v in data.items()}
        return data
