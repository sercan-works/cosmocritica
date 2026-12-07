"""Variables ("arrows") and their colour/tone vocabularies (language-neutral keys).

Arrow *direction* comes from the activation's tone (1–3 left, 4–6 right);
the variable's *kind* comes from its colour.
"""

#: Variable → (side, body, row) of the activation it is read from.
VARIABLE_SOURCES: dict[str, tuple[str, str, str]] = {
    "determination": ("design", "sun", "top"),  # top-left arrow (a.k.a. digestion / diet)
    "environment": ("design", "north_node", "bottom"),  # bottom-left arrow
    "motivation": ("personality", "sun", "top"),  # top-right arrow
    "perspective": ("personality", "north_node", "bottom"),  # bottom-right arrow (a.k.a. view)
}

#: colour (1–6) → (kind, left variant, right variant)
DETERMINATION: dict[int, tuple[str, str, str]] = {
    1: ("appetite", "consecutive", "alternating"),
    2: ("taste", "open", "closed"),
    3: ("thirst", "hot", "cold"),
    4: ("touch", "calm", "nervous"),
    5: ("sound", "high", "low"),
    6: ("light", "direct", "indirect"),
}
ENVIRONMENT: dict[int, tuple[str, str, str]] = {
    1: ("caves", "selective", "blending"),
    2: ("markets", "internal", "external"),
    3: ("kitchens", "wet", "dry"),
    4: ("mountains", "active", "passive"),
    5: ("valleys", "narrow", "wide"),
    6: ("shores", "natural", "artificial"),
}
MOTIVATION: dict[int, str] = {1: "fear", 2: "hope", 3: "desire", 4: "need", 5: "guilt", 6: "innocence"}
PERSPECTIVE: dict[int, str] = {
    1: "survival",
    2: "possibility",
    3: "power",
    4: "wanting",
    5: "probability",
    6: "personal",
}

#: Arrow orientation names per variable: (left, right).
ORIENTATION_NAMES: dict[str, tuple[str, str]] = {
    "determination": ("active", "passive"),
    "environment": ("observed", "observing"),
    "motivation": ("strategic", "receptive"),
    "perspective": ("focused", "peripheral"),
}

#: Tone (1–6) → cognition (Design Sun tone) / sense (Personality Sun tone).
COGNITION: dict[int, str] = {
    1: "smell",
    2: "taste",
    3: "outer_vision",
    4: "inner_vision",
    5: "feeling",
    6: "touch",
}
SENSE: dict[int, str] = {
    1: "security",
    2: "uncertainty",
    3: "action",
    4: "meditation",
    5: "judgment",
    6: "acceptance",
}
