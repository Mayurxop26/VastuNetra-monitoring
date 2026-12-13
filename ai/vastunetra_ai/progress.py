"""Step 6 - progress estimate from the detected stage and the area's planned stage weights.

Rule (same factors as the manual Module 2 progress, so the numbers are comparable):
  stages before the detected stage -> completed   (factor 1.0)
  the detected stage               -> in progress (factor 0.5)
  later stages                     -> not started (factor 0.0)
  progress % = sum(weight x factor)

Assumes stages happen in the standard order (see stages.STAGES). This is a documented
limitation: real sites sometimes overlap stages.
"""
from .stages import STAGE_LABELS, STAGES, stage_index

FACTORS = {"completed": 1.0, "in_progress": 0.5, "not_started": 0.0}


def validate_weights(weights: dict) -> None:
    missing = [s for s in STAGES if s not in weights]
    if missing:
        raise ValueError(f"Missing stage weights: {missing}")
    total = sum(weights[s] for s in STAGES)
    if abs(total - 100) > 1e-6:
        raise ValueError(f"Stage weights must total 100 (got {total}).")


def estimate(stage: str | None, weights: dict) -> dict | None:
    """Return the full calculation table for one detected stage, or None if no stage."""
    idx = stage_index(stage)
    if idx is None:
        return None
    rows, terms, total = [], [], 0.0
    for i, s in enumerate(STAGES):
        status = "completed" if i < idx else "in_progress" if i == idx else "not_started"
        factor = FACTORS[status]
        contribution = weights[s] * factor
        total += contribution
        rows.append({"stage": s, "label": STAGE_LABELS[s], "weight": weights[s], "inferred_status": status,
                     "factor": factor, "contribution": contribution})
        if factor:
            terms.append(f"{weights[s]}×{factor:g}")
    total = round(total, 1)
    return {"detected_stage": stage, "rows": rows, "total": total,
            "formula": f"{' + '.join(terms) if terms else '0'} = {total}"}


def progress_between(previous_stage: str | None, current_stage: str | None, weights: dict) -> dict:
    validate_weights(weights)
    cur = estimate(current_stage, weights)
    prev = estimate(previous_stage, weights)
    pi, ci = stage_index(previous_stage), stage_index(current_stage)
    delta = round(cur["total"] - prev["total"], 1) if cur and prev else None
    return {
        "previous": prev,
        "current": cur,
        "progress_estimate": cur["total"] if cur else None,
        "progress_delta": delta,
        "stages_advanced": (ci - pi) if pi is not None and ci is not None else None,
        "regressed": pi is not None and ci is not None and ci < pi,
        "rule": "stages before detected stage = 1.0, detected stage = 0.5, later stages = 0; "
                "progress = Σ planned weight × factor",
    }
