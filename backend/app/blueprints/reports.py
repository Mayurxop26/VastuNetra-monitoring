"""Module 8 - chart data, PDF reports and transaction export."""
from flask import Blueprint, Response, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ..errors import APIError
from ..services import analytics_service, report_service

bp = Blueprint("reports", __name__, url_prefix="/api")


def _download(data: bytes, filename: str, mimetype: str) -> Response:
    resp = Response(data, mimetype=mimetype)
    resp.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


@bp.get("/projects/<int:project_id>/analytics")
@jwt_required()
def project_analytics(project_id: int):
    return jsonify(analytics_service.project_analytics(current_user, project_id))


REPORTS = {
    "progress": report_service.progress_pdf,
    "finance": report_service.finance_pdf,
    "verification": report_service.verification_pdf,
}


@bp.get("/projects/<int:project_id>/reports/<kind>.pdf")
@jwt_required()
def project_report(project_id: int, kind: str):
    builder = REPORTS.get(kind)
    if builder is None:
        raise APIError("Unknown report. Use progress, finance or verification.", code="NOT_FOUND", status=404)
    data, name = builder(current_user, project_id)
    return _download(data, name, "application/pdf")


@bp.get("/finance/transactions/export")
@jwt_required()
def export_transactions():
    fmt = (request.args.get("format") or "csv").lower()
    if fmt == "csv":
        data, name = report_service.export_csv(current_user, request.args)
        return _download(data, name, "text/csv")
    if fmt == "xlsx":
        data, name = report_service.export_xlsx(current_user, request.args)
        return _download(data, name,
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    raise APIError("format must be csv or xlsx.", code="VALIDATION_ERROR", status=422)
