"""The nine centres and their functional groups."""

HEAD = "head"
AJNA = "ajna"
THROAT = "throat"
G = "g"
HEART = "heart"
SPLEEN = "spleen"
SOLAR_PLEXUS = "solar_plexus"
SACRAL = "sacral"
ROOT = "root"

#: Top-to-bottom display order.
CENTERS: tuple[str, ...] = (HEAD, AJNA, THROAT, G, HEART, SPLEEN, SOLAR_PLEXUS, SACRAL, ROOT)

MOTORS: frozenset[str] = frozenset({SACRAL, SOLAR_PLEXUS, HEART, ROOT})
AWARENESS: frozenset[str] = frozenset({SPLEEN, AJNA, SOLAR_PLEXUS})
PRESSURE: frozenset[str] = frozenset({HEAD, ROOT})
IDENTITY: frozenset[str] = frozenset({G})
MANIFESTATION: frozenset[str] = frozenset({THROAT})

#: Centres that alone (with each other) make a "mental" projector.
MENTAL_CENTERS: frozenset[str] = frozenset({HEAD, AJNA, THROAT})

CENTER_GROUPS: dict[str, tuple[str, ...]] = {
    c: tuple(
        group
        for group, members in (
            ("pressure", PRESSURE),
            ("awareness", AWARENESS),
            ("motor", MOTORS),
            ("identity", IDENTITY),
            ("manifestation", MANIFESTATION),
        )
        if c in members
    )
    for c in CENTERS
}
