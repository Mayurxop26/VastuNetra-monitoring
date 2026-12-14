"""Module 8 - PDF reports (reportlab) and CSV / Excel export of transactions.

Every figure comes from the same services the screens use (progress_service, finance_service,
authenticity_service, audit log), read at generation time. Nothing is estimated for the report.

The built-in PDF fonts have no rupee sign, so amounts in PDFs are written "Rs 12,34,567.50".
"""
import csv
import io
from datetime import datetime
from decimal import Decimal

from flask import current_app
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from ..errors import Forbidden
from ..extensions import db
from ..models import AuditLog, AuthenticityReport, Comparison, SiteImage, User
from ..models.project import STAGE_LABELS
from ..utils.time import as_utc, site_timezone, utcnow
from . import finance_service, progress_service, project_service
from .authenticity_service import VERDICT_LABELS
from .storage import get_storage

LOW_CONFIDENCE_MESSAGE = progress_service.LOW_CONFIDENCE_MESSAGE
MAX_AREAS_WITH_PHOTOS = 40
MAX_AUDIT_ROWS = 1500
MAX_TRANSACTION_ROWS = 2000
MAX_EXPORT_ROWS = 20000

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#5f6b76")
LINE = colors.HexColor("#d5dbe1")
HEAD = colors.HexColor("#26323d")
ACCENT = colors.HexColor("#e8a317")
DANGER = colors.HexColor("#b3261e")
WARN = colors.HexColor("#9a5b00")
OK = colors.HexColor("#2e7d32")

_styles = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=_styles["Heading1"], fontName="Helvetica-Bold", fontSize=17, textColor=INK,
                    spaceAfter=4)
H2 = ParagraphStyle("h2", parent=_styles["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, textColor=INK,
                    spaceBefore=10, spaceAfter=5)
H3 = ParagraphStyle("h3", parent=_styles["Heading3"], fontName="Helvetica-Bold", fontSize=10.5, textColor=INK,
                    spaceBefore=6, spaceAfter=3)
BODY = ParagraphStyle("body", parent=_styles["BodyText"], fontName="Helvetica", fontSize=9, leading=12,
                      textColor=INK, alignment=TA_LEFT)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.8, leading=10, textColor=MUTED)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8, leading=10)
CELL_B = ParagraphStyle("cellb", parent=CELL, fontName="Helvetica-Bold")


# ----------------------------------------------------------------- helpers ----

def rs(value) -> str:
    """Rs with Indian digit grouping: 1234567.5 -> Rs 12,34,567.50."""
    return finance_service._rupees(Decimal(value or 0)).replace("₹", "Rs ")


def pct(value) -> str:
    return "-" if value is None else f"{value:g}%"


def esc(text) -> str:
    return (str(text) if text is not None else "-").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _when(value) -> str:
    value = as_utc(value)
    return value.astimezone(site_timezone()).strftime("%d %b %Y %H:%M") if value else "-"


def _table(rows, widths, header=True, zebra=True, styles=()):
    data = [[c if not isinstance(c, str) else Paragraph(esc(c), CELL_B if (header and i == 0) else CELL)
             for c in row] for i, row in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f4"))]
    if zebra:
        for r in range(2 if header else 1, len(rows), 2):
            style.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#f8f9fa")))
    t.setStyle(TableStyle(style + list(styles)))
    return t


def _image(key: str | None, max_w: float, max_h: float):
    """A storage image scaled to fit, or a note when the file is missing (never a placeholder picture)."""
    if not key:
        return Paragraph("Not available", SMALL)
    try:
        data = get_storage().read(key)
        with PILImage.open(io.BytesIO(data)) as img:
            img = img.convert("RGB")
            img.thumbnail((900, 900))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=80)
            w, h = img.size
    except (FileNotFoundError, OSError):
        return Paragraph("File missing from storage", SMALL)
    scale = min(max_w / w, max_h / h)
    buf.seek(0)
    return Image(buf, width=w * scale, height=h * scale)


class _Doc:
    """A4 document with the VastuNetra header and a footer on every page."""

    def __init__(self, title: str, project_name: str, user: User):
        self.buf = io.BytesIO()
        self.title, self.project_name = title, project_name
        self.generated = (f"Generated {utcnow().astimezone(site_timezone()).strftime('%d %b %Y %H:%M')} "
                          f"(site time) by {user.name}")
        self.doc = SimpleDocTemplate(self.buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                                     topMargin=22 * mm, bottomMargin=18 * mm, title=f"{title} - {project_name}",
                                     author="VastuNetra", creator="VastuNetra")
        self.width = A4[0] - 32 * mm

    def _page(self, canvas, doc):
        canvas.saveState()
        canvas.setFillColor(HEAD)
        canvas.rect(0, A4[1] - 14 * mm, A4[0], 14 * mm, stroke=0, fill=1)
        canvas.setFillColor(ACCENT)
        canvas.rect(0, A4[1] - 14 * mm, 4 * mm, 14 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 10.5)
        canvas.drawString(16 * mm, A4[1] - 9 * mm, "VastuNetra")
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(A4[0] - 16 * mm, A4[1] - 9 * mm, f"{self.title} - {self.project_name}"[:90])
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(16 * mm, 9 * mm, self.generated + ". Figures are from the database at generation time.")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    def build(self, story) -> bytes:
        self.doc.build(story, onFirstPage=self._page, onLaterPages=self._page)
        return self.buf.getvalue()


def _need(perms: dict, key: str, message: str):
    if not perms[key]:
        raise Forbidden(message)


def filename(kind: str, project) -> str:
    safe = "".join(ch if ch.isalnum() else "-" for ch in project.name).strip("-")[:40] or "project"
    return f"vastunetra-{kind}-{safe}-{utcnow().astimezone(site_timezone()).strftime('%Y%m%d')}.pdf"


# --------------------------------------------------------- progress report ----

def _latest_report(image_id: int) -> AuthenticityReport | None:
    return (AuthenticityReport.query.filter_by(image_id=image_id)
            .order_by(AuthenticityReport.created_at.desc(), AuthenticityReport.id.desc()).first())


def _verdict_text(image: SiteImage) -> str:
    r = _latest_report(image.id)
    if r is None:
        return "Authenticity: not checked yet"
    review = {"pending": "waiting for review", "approved": "reviewed: accepted", "rejected": "reviewed: REJECTED",
              "not_required": "no review needed", "superseded": "superseded"}.get(r.review_status, r.review_status)
    return f"Authenticity: {VERDICT_LABELS[r.verdict]} (score {r.score:.2f}, {review})"


def progress_pdf(user: User, project_id: int) -> tuple[bytes, str]:
    project, perms = project_service.get_project_for(user, project_id)
    _need(perms, "can_update_stages", "Progress reports are for Site Engineers, Project Managers and Admins.")
    roll = progress_service.project_rollup(project)
    p = roll["project"]
    ai = p["ai_estimate"]
    lowest = "-" if ai["lowest_confidence"] is None else f"{ai['lowest_confidence']:.2f}"
    d = _Doc("Project progress report", project.name, user)
    w = d.width
    story = [Paragraph(esc(project.name), H1),
             Paragraph(f"{esc(project.location)} · Client: {esc(project.client_name)} · Status: {esc(project.status)}"
                       f" · {len(roll['areas'])} site area(s)", SMALL), Spacer(1, 6)]

    story += [Paragraph("Progress summary", H2), _table([
        ["Figure", "Value", "What it means"],
        ["Verified progress", pct(p["verified_percent"]), "Stages signed off as verified by an Admin / PM."],
        ["Reported progress", pct(p["reported_percent"]),
         "Stage status entered by people (in progress counts half)."],
        ["AI-estimated progress", pct(ai["percent"]),
         f"Mean of {ai['areas_with_estimate']} of {ai['area_count']} areas with an AI estimate; lowest "
         f"confidence {lowest}. "
         f"{ai['message']}"],
        ["Delayed stages", str(p["delayed_stage_count"]), "Against the planned stage dates."],
    ], [w * 0.25, w * 0.13, w * 0.62])]
    if ai["needs_manual_review"]:
        story.append(Paragraph(f"<b>{LOW_CONFIDENCE_MESSAGE}.</b> " + esc(" ".join(ai["reasons"])),
                               ParagraphStyle("warn", parent=BODY, textColor=WARN)))
    story.append(Paragraph("The three figures are kept apart on purpose: the AI never changes a stage, a person "
                           "confirms it.", SMALL))

    rows = [["Area", "Verified", "Reported", "AI estimate (confidence)", "Delays"]]
    for a in roll["areas"]:
        e = a["ai_estimate"]
        ai_text = (f"{pct(e['percent'])} ({e['confidence']:.2f})" + (f" - {LOW_CONFIDENCE_MESSAGE}"
                   if e.get("needs_manual_review") else "")) if e["percent"] is not None else (e.get("reason") or "-")
        rows.append([a["name"], pct(a["verified_percent"]), pct(a["reported_percent"]), ai_text,
                     "; ".join(f"{x['stage_label']}: {x['label']}" for x in a["delayed_stages"]) or "None"])
    story += [Paragraph("Areas", H2), _table(rows, [w * 0.2, w * 0.1, w * 0.1, w * 0.32, w * 0.28])]

    story += [Paragraph("Stage status by area", H2)]
    for a in roll["areas"]:
        srows = [["Stage", "Weight", "Status", "Planned", "Actual", "Delay"]]
        for s in a["stages"]:
            srows.append([s["label"], f"{s['weight_percent']}%", s["status"].replace("_", " "),
                          f"{s.get('planned_start') or '-'} to {s.get('planned_end') or '-'}",
                          f"{s.get('actual_start') or '-'} to {s.get('actual_end') or '-'}", s["delay"]["label"]])
        story.append(KeepTogether([Paragraph(esc(a["name"]), H3),
                                   _table(srows, [w * 0.18, w * 0.09, w * 0.13, w * 0.21, w * 0.21, w * 0.18])]))

    story += [PageBreak(), Paragraph("Photo evidence (latest analysed pair per area)", H2),
              Paragraph("Before / after photos as uploaded, the AI change heatmap, the AI stage with its confidence, "
                        "and the authenticity verdict of each photo.", SMALL)]
    shown = 0
    for area in sorted(project.areas, key=lambda a: a.name):
        if shown >= MAX_AREAS_WITH_PHOTOS:
            story.append(Paragraph(f"Only the first {MAX_AREAS_WITH_PHOTOS} areas are shown.", SMALL))
            break
        result, reason = progress_service.latest_ai_result(area)
        if result is None:
            comp = (Comparison.query.filter_by(area_id=area.id).order_by(Comparison.created_at.desc()).first())
            story.append(Paragraph(esc(area.name), H3))
            story.append(Paragraph(esc(reason) + (" A photo pair exists but is not analysed yet." if comp else ""),
                                   SMALL))
            continue
        shown += 1
        comp = result.comparison
        prev, cur = comp.previous_image, comp.current_image
        cell_w = w / 3 - 4
        imgs = [[_image(prev.thumb_path, cell_w, 55 * mm), _image(cur.thumb_path, cell_w, 55 * mm),
                 _image(result.heatmap_path, cell_w, 55 * mm)],
                [Paragraph(f"<b>Before</b> · {esc(STAGE_LABELS.get(prev.stage))} · uploaded {_when(prev.uploaded_at)}"
                           f"<br/>{esc(_verdict_text(prev))}", SMALL),
                 Paragraph(f"<b>After</b> · {esc(STAGE_LABELS.get(cur.stage))} · uploaded {_when(cur.uploaded_at)}"
                           f"<br/>{esc(_verdict_text(cur))}", SMALL),
                 Paragraph("<b>Change heatmap</b> (warmer = more change)", SMALL)]]
        grid = Table(imgs, colWidths=[w / 3] * 3)
        grid.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (0, 0), (-1, 0), "CENTER")]))
        conf_line = (f"AI detected stage: <b>{esc(STAGE_LABELS.get(result.detected_stage, 'none recognised'))}</b> · "
                     f"confidence {result.confidence:.2f} · AI estimate "
                     f"{pct(None if result.progress_estimate is None else round(result.progress_estimate, 1))} · "
                     f"analysed {_when(result.created_at)}")
        flag = (f"<font color='#9a5b00'><b>{LOW_CONFIDENCE_MESSAGE}</b></font>" if result.needs_manual_review
                else "Confidence above the threshold.")
        story.append(KeepTogether([Paragraph(esc(area.name), H3), grid, Paragraph(conf_line, BODY),
                                   Paragraph(flag, BODY), Spacer(1, 6)]))

    story += [Paragraph("Method and limits", H2), Paragraph(
        "AI estimate: stages before the detected stage count fully, the detected stage half, later stages zero, "
        "times the planned weights. Confidence is a transparent rule (weighted geometric mean of six components), "
        "not a calibrated probability. Authenticity checks point at evidence; a person decides.", SMALL)]
    return d.build(story), filename("progress", project)


# ---------------------------------------------------------- finance report ----

def finance_pdf(user: User, project_id: int) -> tuple[bytes, str]:
    project, perms = project_service.get_project_for(user, project_id)
    _need(perms, "can_manage", "The finance report is for the Admin and the project's PM.")
    s = finance_service.summary(project)
    d = _Doc("Finance report", project.name, user)
    w = d.width
    t = s["totals"]
    story = [Paragraph(esc(project.name), H1), Paragraph("All amounts in Indian Rupees. Spent = approved expenses "
                                                         "only; pending ones are listed separately.", SMALL)]
    story += [Paragraph("Totals", H2), _table([
        ["Project budget", "Spent (approved)", "Pending approval", "Remaining", "Used"],
        [rs(t["budget"]), rs(t["spent"]), rs(t["pending"]), rs(t["remaining"]), pct(t["percent_used"])],
    ], [w / 5] * 5)]
    a = s["allocation"]
    story.append(Paragraph(f"Budget split: {rs(a['allocated'])} allocated of {rs(a['project_budget'])} "
                           f"({rs(a['unallocated'])} not split).", SMALL))

    sp = s["spend_vs_progress"]
    colour = {"flagged": DANGER, "ok": OK}.get(sp["status"], MUTED)
    story += [Paragraph("Spend vs verified progress", H2),
              Paragraph(f"<b>{ {'flagged': 'CHECK SPENDING', 'ok': 'In line', 'cannot_check': 'Cannot check'}[sp['status']] }</b>"
                        f" - {esc(sp['explanation'])}", ParagraphStyle("sp", parent=BODY, textColor=colour)),
              Paragraph("Rule: " + esc(sp["rule"]), SMALL)]

    status_name = {"ok": "OK", "near": "Near limit", "over": "OVER BUDGET", "no_budget": "No budget set", "none": "-"}
    for title, rows_in in (("Budget vs actual by category", s["categories"]), ("Budget vs actual by stage", s["stages"])):
        rows = [["Line", "Budget", "Spent", "Pending", "Remaining", "Used", "Status"]]
        extra = []
        for i, r in enumerate(rows_in, start=1):
            rows.append([r["label"], rs(r["budget"]), rs(r["spent"]), rs(r["pending"]), rs(r["remaining"]),
                         pct(r["percent_used"]), status_name[r["status"]]])
            if r["status"] in ("over", "no_budget"):
                extra.append(("TEXTCOLOR", (6, i), (6, i), DANGER))
        story += [Paragraph(title, H2), _table(rows, [w * 0.2, w * 0.14, w * 0.14, w * 0.13, w * 0.14, w * 0.09,
                                                      w * 0.16], styles=extra)]
    if s["alerts"]:
        story += [Paragraph("Alerts", H2)] + [Paragraph("• " + esc(x["message"].replace("₹", "Rs ")), BODY)
                                              for x in s["alerts"]]

    query = finance_service.list_query(user, {"project_id": str(project.id)})
    total = query.count()
    rows = [["Date", "Description", "Category", "Vendor / worker", "Amount", "Status", "Entered / reviewed by"]]
    for txn in query.limit(MAX_TRANSACTION_ROWS):
        rows.append([txn.txn_date.strftime("%d %b %y"), txn.description, finance_service.CATEGORY_LABELS[txn.category],
                     (txn.vendor.name if txn.vendor else (txn.labour.worker_name if txn.labour else "-")),
                     rs(txn.amount), txn.status,
                     f"{txn.enterer.name}" + (f" / {txn.approver.name}" if txn.approver else "")])
    story += [PageBreak(), Paragraph(f"Transactions ({total})", H2),
              _table(rows, [w * 0.11, w * 0.23, w * 0.13, w * 0.15, w * 0.14, w * 0.09, w * 0.15])]
    if total > MAX_TRANSACTION_ROWS:
        story.append(Paragraph(f"Only the latest {MAX_TRANSACTION_ROWS} are listed; use the Excel export for all.",
                               SMALL))
    return d.build(story), filename("finance", project)


# ---------------------------------------------------- verification report ----

ACTION_TEXT = {
    "image.uploaded": "Photo uploaded", "image.approved": "Photo approved", "image.flagged": "Photo rejected",
    "analysis.completed": "AI analysis completed", "analysis.failed": "AI analysis failed",
    "authenticity.report_created": "Authenticity check completed",
    "authenticity.check_requested": "Authenticity re-check requested",
    "authenticity.reviewed": "Authenticity reviewed", "stage.status_changed": "Stage status changed",
    "stage.plan_changed": "Stage plan changed", "finance.created": "Expense entered",
    "finance.edited": "Expense edited", "finance.approved": "Expense approved", "finance.rejected": "Expense rejected",
    "finance.receipt_added": "Receipt attached", "finance.receipt_replaced": "Receipt replaced",
    "budget.changed": "Budget changed",
}


def _audit_detail(e: AuditLog) -> str:
    d = e.details or {}
    if e.action == "stage.status_changed":
        return f"{STAGE_LABELS.get(d.get('stage'), d.get('stage'))}: {d.get('status_before')} -> {d.get('status_after')}"
    if e.action == "budget.changed":
        return f"{d.get('category')}{'/' + d['stage'] if d.get('stage') else ''}: {d.get('old_amount')} -> {d.get('new_amount')}"
    keep = {k: v for k, v in d.items() if k in ("note", "decision", "verdict", "amount", "category", "fields", "stage",
                                                "confidence", "detected_stage", "via")}
    return ", ".join(f"{k}: {v}" for k, v in keep.items())


def verification_pdf(user: User, project_id: int) -> tuple[bytes, str]:
    project, perms = project_service.get_project_for(user, project_id)
    _need(perms, "can_update_stages", "The verification report is for Site Engineers, Project Managers and Admins.")
    d = _Doc("Verification audit report", project.name, user)
    w = d.width
    story = [Paragraph(esc(project.name), H1),
             Paragraph("Who verified, approved or rejected what, and when. Taken from the append-only audit log.", SMALL)]

    verified = (AuditLog.query.filter(AuditLog.project_id == project.id, AuditLog.action == "stage.status_changed")
                .order_by(AuditLog.created_at).all())
    verified = [e for e in verified if (e.details or {}).get("status_after") == "verified"]
    areas = {a.id: a.name for a in project.areas}
    rows = [["When", "Area", "Stage", "Verified by"]]
    rows += [[_when(e.created_at), areas.get(e.area_id, "-"), STAGE_LABELS.get(e.details.get("stage"), "-"),
              e.actor.name if e.actor else "System"] for e in verified]
    story += [Paragraph(f"Stage verifications ({len(verified)})", H2),
              _table(rows, [w * 0.22, w * 0.28, w * 0.22, w * 0.28]) if verified else
              Paragraph("No stage has been verified yet.", BODY)]

    reports = (AuthenticityReport.query.filter_by(project_id=project.id)
               .order_by(AuthenticityReport.created_at).all())
    rows = [["Photo", "Checked", "Verdict (score)", "Review", "Reviewed by / note"]]
    for r in reports:
        reviewer = db.session.get(User, r.reviewed_by) if r.reviewed_by else None
        rows.append([f"#{r.image_id}", _when(r.created_at), f"{VERDICT_LABELS[r.verdict]} ({r.score:.2f})",
                     r.review_status.replace("_", " "),
                     (f"{reviewer.name}, {_when(r.reviewed_at)}" if reviewer else "-")
                     + (f": {r.review_note}" if r.review_note else "")])
    story += [Paragraph(f"Photo authenticity checks ({len(reports)})", H2),
              _table(rows, [w * 0.09, w * 0.18, w * 0.22, w * 0.15, w * 0.36]) if reports else
              Paragraph("No authenticity checks yet.", BODY)]

    photos = (SiteImage.query.filter(SiteImage.project_id == project.id, SiteImage.reviewed_by.isnot(None))
              .order_by(SiteImage.reviewed_at).all())
    rows = [["Photo", "Area / stage", "Uploaded by", "Decision", "By / when / note"]]
    for img in photos:
        rows.append([f"#{img.id}", f"{img.area.name} / {STAGE_LABELS.get(img.stage)}", img.uploader.name,
                     "Approved" if img.status == "approved" else "Rejected" if img.status == "flagged" else img.status,
                     f"{img.reviewer.name if img.reviewer else '-'}, {_when(img.reviewed_at)}"
                     + (f": {img.status_note}" if img.status_note else "")])
    story += [Paragraph(f"Site photo reviews ({len(photos)})", H2),
              _table(rows, [w * 0.09, w * 0.25, w * 0.18, w * 0.12, w * 0.36]) if photos else
              Paragraph("No photo has been reviewed yet.", BODY)]

    q = AuditLog.query.filter(AuditLog.project_id == project.id)
    if not perms["can_manage"]:   # Engineers: everything except money
        q = q.filter(~AuditLog.action.like("finance.%"), ~AuditLog.action.like("budget.%"))
    total = q.count()
    entries = q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(MAX_AUDIT_ROWS).all()
    rows = [["When", "Who", "Action", "Area", "Details"]]
    rows += [[_when(e.created_at), e.actor.name if e.actor else "System (AI worker)", ACTION_TEXT.get(e.action, e.action),
              areas.get(e.area_id, "-"), _audit_detail(e)] for e in entries]
    story += [PageBreak(), Paragraph(f"Full audit trail ({total} entries, newest first)", H2),
              _table(rows, [w * 0.17, w * 0.17, w * 0.2, w * 0.14, w * 0.32])]
    if total > MAX_AUDIT_ROWS:
        story.append(Paragraph(f"Only the latest {MAX_AUDIT_ROWS} entries are listed.", SMALL))
    if not perms["can_manage"]:
        story.append(Paragraph("Finance entries are left out for Site Engineers.", SMALL))
    return d.build(story), filename("verification", project)


# ----------------------------------------------------------- transactions ----

EXPORT_COLUMNS = ["ID", "Date", "Project", "Area", "Stage", "Category", "Description", "Vendor", "Labour worker",
                  "Days", "Rate (INR)", "Amount (INR)", "Payment mode", "Reference", "Status", "Entered by",
                  "Approved/rejected by", "Reviewed at", "Review note", "Receipt"]


def _export_rows(user: User, args):
    query = finance_service.list_query(user, args)
    total = query.count()
    if total > MAX_EXPORT_ROWS:
        from ..errors import APIError
        raise APIError(f"Too many rows ({total}); narrow the filters (max {MAX_EXPORT_ROWS}).",
                       code="EXPORT_TOO_LARGE", status=422)
    for t in query:
        yield [t.id, t.txn_date, t.project.name, t.area.name if t.area else "", STAGE_LABELS.get(t.stage, ""),
               finance_service.CATEGORY_LABELS[t.category], t.description, t.vendor.name if t.vendor else "",
               t.labour.worker_name if t.labour else "", Decimal(t.labour.days) if t.labour else None,
               Decimal(t.labour.rate) if t.labour else None, Decimal(t.amount),
               finance_service.PAYMENT_MODE_LABELS[t.payment_mode], t.reference_no or "", t.status,
               t.enterer.name, t.approver.name if t.approver else "",
               _when(t.reviewed_at) if t.reviewed_at else "", t.review_note or "", "yes" if t.receipt_key else "no"]


def _stamp() -> str:
    return utcnow().astimezone(site_timezone()).strftime("%Y%m%d-%H%M")


def export_csv(user: User, args) -> tuple[bytes, str]:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(EXPORT_COLUMNS)
    for row in _export_rows(user, args):
        writer.writerow(["" if v is None else (v.isoformat() if hasattr(v, "isoformat") else
                                               (f"{v:.2f}" if isinstance(v, Decimal) else v)) for v in row])
    # UTF-8 with BOM so Excel opens Indian names correctly
    return ("﻿" + buf.getvalue()).encode("utf-8"), f"vastunetra-transactions-{_stamp()}.csv"


def export_xlsx(user: User, args) -> tuple[bytes, str]:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Transactions"
    ws.append(EXPORT_COLUMNS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="EEF1F4")
    for row in _export_rows(user, args):
        ws.append(row)
    money_fmt = '"₹"#,##,##0.00'
    for col in ("K", "L"):
        for cell in ws[col][1:]:
            cell.number_format = money_fmt
    for cell in ws["B"][1:]:
        cell.number_format = "DD-MMM-YYYY"
    widths = [6, 12, 22, 16, 14, 13, 40, 22, 18, 6, 12, 14, 13, 16, 10, 18, 18, 17, 30, 8]
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    info = wb.create_sheet("About")
    info.append(["Exported", datetime.now(site_timezone()).strftime("%d %b %Y %H:%M") + " (site time)"])
    info.append(["By", user.name])
    info.append(["Note", "Amounts are exact (DECIMAL, INR). 'Spent' in VastuNetra counts approved rows only."])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), f"vastunetra-transactions-{_stamp()}.xlsx"
