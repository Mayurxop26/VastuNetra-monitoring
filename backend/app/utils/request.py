"""Request parsing helpers: JSON body + marshmallow validation, pagination."""
from flask import current_app, request

from ..errors import APIError, ValidationFailed


def load_json(schema, partial: bool = False) -> dict:
    """Parse the JSON body and validate it with a marshmallow schema."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise APIError("Request body must be a JSON object.", code="INVALID_JSON", status=400)
    return schema.load(data, partial=partial)


def pagination_args() -> tuple[int, int]:
    max_per_page = current_app.config.get("MAX_PER_PAGE", 100)
    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 20))
    except ValueError:
        raise ValidationFailed("page and per_page must be integers.")
    if page < 1 or per_page < 1 or per_page > max_per_page:
        raise ValidationFailed(f"page must be >= 1 and per_page between 1 and {max_per_page}.")
    return page, per_page


def paginate(query, page: int, per_page: int, serializer) -> dict:
    result = query.paginate(page=page, per_page=per_page, error_out=False)
    return {
        "items": [serializer(item) for item in result.items],
        "page": result.page,
        "per_page": result.per_page,
        "total": result.total,
        "pages": result.pages,
    }


def search_term() -> str | None:
    term = (request.args.get("search") or "").strip()
    return term[:100] or None


def bool_arg(name: str):
    value = request.args.get(name)
    if value is None or value == "":
        return None
    if value.lower() in ("true", "1", "yes"):
        return True
    if value.lower() in ("false", "0", "no"):
        return False
    raise ValidationFailed(f"{name} must be true or false.")
