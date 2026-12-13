"""Surface groups used across the pipeline (from ADE20K classes)."""

SURFACES = ("other", "wall", "floor", "ceiling", "opening", "ground", "structure", "building", "sky")
SURFACE_ID = {name: i for i, name in enumerate(SURFACES)}

# ADE20K label names (as written in the model config, e.g. "floor, flooring") -> surface group.
_SYNONYMS = {
    "wall": {"wall"},
    "floor": {"floor", "flooring", "rug", "carpet"},
    "ceiling": {"ceiling"},
    "opening": {"windowpane", "window", "door", "double door", "screen door", "screen"},
    "ground": {"earth", "ground", "sand", "dirt track", "land", "soil", "field", "road", "route", "path"},
    "structure": {"column", "pillar", "stairs", "steps", "stairway", "staircase", "step", "stair", "railing",
                  "rail", "fence", "fencing"},
    "building": {"building", "edifice", "house", "skyscraper"},
    "sky": {"sky"},
}


def surface_for_label(label: str) -> str:
    names = {part.strip().lower() for part in label.split(",")}
    for group, synonyms in _SYNONYMS.items():
        if names & synonyms:
            return group
    return "other"
