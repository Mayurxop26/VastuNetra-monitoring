"""Consistent JSON error format for every error the API returns:

    {"error": {"code": "SOME_CODE", "message": "Human readable", "details": {...}}}
"""
import logging

from flask import jsonify
from marshmallow import ValidationError as MarshmallowValidationError
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

logger = logging.getLogger(__name__)


def error_response(code: str, message: str, status: int, details=None):
    body = {"error": {"code": code, "message": message}}
    if details:
        body["error"]["details"] = details
    return jsonify(body), status


class APIError(Exception):
    status = 400
    code = "BAD_REQUEST"

    def __init__(self, message: str, code: str | None = None, status: int | None = None, details=None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status:
            self.status = status
        self.details = details


class ValidationFailed(APIError):
    status = 422
    code = "VALIDATION_ERROR"


class Unauthorized(APIError):
    status = 401
    code = "UNAUTHORIZED"


class Forbidden(APIError):
    status = 403
    code = "FORBIDDEN"


class NotFound(APIError):
    status = 404
    code = "NOT_FOUND"


class Conflict(APIError):
    status = 409
    code = "CONFLICT"


def register_error_handlers(app):
    @app.errorhandler(APIError)
    def handle_api_error(err: APIError):
        return error_response(err.code, err.message, err.status, err.details)

    @app.errorhandler(MarshmallowValidationError)
    def handle_validation_error(err: MarshmallowValidationError):
        return error_response("VALIDATION_ERROR", "Invalid input data.", 422, err.messages)

    @app.errorhandler(RequestEntityTooLarge)
    def handle_too_large(err):
        limit_mb = (app.config.get("MAX_CONTENT_LENGTH") or 0) // (1024 * 1024)
        return error_response("FILE_TOO_LARGE", f"Upload is larger than the {limit_mb} MB request limit.", 413)

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException):
        code = (err.name or "HTTP_ERROR").upper().replace(" ", "_").replace("'", "")
        return error_response(code, err.description or err.name, err.code or 500)

    @app.errorhandler(Exception)
    def handle_unexpected(err: Exception):
        logger.exception("Unhandled error: %s", err)
        return error_response("INTERNAL_ERROR", "An unexpected error occurred.", 500)


def register_jwt_error_handlers(jwt):
    """Make Flask-JWT-Extended errors use the same JSON format."""

    @jwt.unauthorized_loader
    def missing_token(reason):
        return error_response("AUTH_REQUIRED", "Authentication token is missing.", 401)

    @jwt.invalid_token_loader
    def invalid_token(reason):
        return error_response("INVALID_TOKEN", f"Invalid token: {reason}", 401)

    @jwt.expired_token_loader
    def expired_token(jwt_header, jwt_payload):
        return error_response("TOKEN_EXPIRED", "Token has expired.", 401)

    @jwt.revoked_token_loader
    def revoked_token(jwt_header, jwt_payload):
        return error_response("TOKEN_REVOKED", "Token has been revoked. Please log in again.", 401)

    @jwt.user_lookup_error_loader
    def user_lookup_failed(jwt_header, jwt_payload):
        return error_response("ACCOUNT_UNAVAILABLE", "Account not found or deactivated.", 401)
