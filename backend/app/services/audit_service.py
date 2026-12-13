"""Module 5 - append-only audit log."""
from ..extensions import db
from ..models import AuditLog, User


def log(actor: User | None, action: str, entity_type: str, entity_id: int, project_id: int | None,
        **details) -> AuditLog:
    """Add (without committing) one audit entry. Commit together with the change it describes."""
    entry = AuditLog(actor_id=actor.id if actor else None, action=action, entity_type=entity_type,
                     entity_id=entity_id, project_id=project_id, details=details)
    db.session.add(entry)
    return entry


def to_dict(entry: AuditLog) -> dict:
    return {
        "id": entry.id,
        "action": entry.action,
        "entity_type": entry.entity_type,
        "entity_id": entry.entity_id,
        "project_id": entry.project_id,
        "actor": {"id": entry.actor.id, "name": entry.actor.name, "role": entry.actor.role} if entry.actor
        else {"id": None, "name": "System (AI worker)", "role": None},
        "details": entry.details,
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
    }
