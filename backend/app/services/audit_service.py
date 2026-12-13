"""Module 5 - append-only audit log."""
from ..extensions import db
from ..models import AuditLog, User
from ..utils.time import iso_utc


def log(actor: User | None, action: str, entity_type: str, entity_id: int, project_id: int | None,
        *, image_id: int | None = None, area_id: int | None = None, **details) -> AuditLog:
    """Add (without committing) one audit entry. Commit together with the change it describes.

    image_id / area_id let the per-photo history and the area timeline find the entry (Module 6).
    """
    if entity_type == "image" and image_id is None:
        image_id = entity_id
    if image_id is not None and area_id is None:
        from ..models import SiteImage

        image = db.session.get(SiteImage, image_id)
        area_id = image.area_id if image else None
    entry = AuditLog(actor_id=actor.id if actor else None, action=action, entity_type=entity_type,
                     entity_id=entity_id, project_id=project_id, area_id=area_id, image_id=image_id,
                     details=details)
    db.session.add(entry)
    return entry


def to_dict(entry: AuditLog) -> dict:
    return {
        "id": entry.id,
        "action": entry.action,
        "entity_type": entry.entity_type,
        "entity_id": entry.entity_id,
        "project_id": entry.project_id,
        "area_id": entry.area_id,
        "image_id": entry.image_id,
        "actor": {"id": entry.actor.id, "name": entry.actor.name, "role": entry.actor.role} if entry.actor
        else {"id": None, "name": "System (AI worker)", "role": None},
        "details": entry.details,
        "created_at": iso_utc(entry.created_at),
    }
