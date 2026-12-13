"""Construction stages (same keys and order as the backend, Module 2) and the text
descriptions used for zero-shot classification.

The prompts are the only "knowledge" given to the zero-shot model. They describe what
each stage LOOKS like; they are not results.
"""

STAGES = (
    "excavation",
    "foundation",
    "rcc_structure",
    "brickwork",
    "plastering",
    "flooring",
    "painting",
    "finishing",
)
STAGE_LABELS = {
    "excavation": "Excavation",
    "foundation": "Foundation",
    "rcc_structure": "RCC/Structure",
    "brickwork": "Brickwork",
    "plastering": "Plastering",
    "flooring": "Flooring",
    "painting": "Painting",
    "finishing": "Finishing",
}

# Extra class so photos that are not construction sites are caught, not forced into a stage.
NOT_CONSTRUCTION = "not_construction"
CLASSES = (*STAGES, NOT_CONSTRUCTION)

STAGE_DESCRIPTIONS = {
    "excavation": [
        "an excavated pit in the ground with loose soil",
        "earth excavation for a building foundation",
        "an excavator digging soil at a construction site",
    ],
    "foundation": [
        "concrete footings with steel reinforcement bars in a trench",
        "a building foundation with rebar and fresh concrete",
        "foundation work with column starter bars sticking out of concrete",
    ],
    "rcc_structure": [
        "reinforced concrete columns and beams with wooden formwork",
        "a bare concrete building frame with columns and slabs and no walls",
        "steel rebar cages and shuttering for concrete columns",
    ],
    "brickwork": [
        "a bare unplastered red brick wall with mortar joints",
        "exposed brick masonry walls under construction",
        "a wall of concrete blocks without plaster",
    ],
    "plastering": [
        "a grey cement plastered wall that is not painted",
        "a wall covered with fresh rough cement plaster",
        "unpainted plastered walls in an unfinished room",
    ],
    "flooring": [
        "floor tiles being laid on a cement floor",
        "a newly tiled floor in an unfinished room",
        "workers installing ceramic floor tiles",
    ],
    "painting": [
        "a freshly painted smooth wall in an empty room",
        "a wall being painted with a paint roller",
        "smooth painted interior walls with no furniture",
    ],
    "finishing": [
        "a finished room with doors, light fixtures and switches installed",
        "a completed clean interior with finished floor and painted walls",
        "a ready to use room with fittings and fixtures",
    ],
    NOT_CONSTRUCTION: [
        "a photo of a person's face",
        "a screenshot or a photo of a document",
        "a nature landscape with no buildings",
        "a close-up photo of a random household object",
    ],
}

PROMPT_TEMPLATES = (
    "a photo of {}.",
    "a construction site photo of {}.",
    "{}.",
)


def prompts_for(cls: str) -> list[str]:
    return [t.format(d) for d in STAGE_DESCRIPTIONS[cls] for t in PROMPT_TEMPLATES]


def stage_index(stage: str | None) -> int | None:
    return STAGES.index(stage) if stage in STAGES else None
