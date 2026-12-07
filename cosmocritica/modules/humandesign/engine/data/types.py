"""Types, strategies, authorities and profiles (language-neutral keys)."""

REFLECTOR = "reflector"
GENERATOR = "generator"
MANIFESTING_GENERATOR = "manifesting_generator"
MANIFESTOR = "manifestor"
PROJECTOR = "projector"

TYPES: tuple[str, ...] = (MANIFESTOR, GENERATOR, MANIFESTING_GENERATOR, PROJECTOR, REFLECTOR)

#: type → (strategy, signature, not-self theme)
TYPE_TRAITS: dict[str, tuple[str, str, str]] = {
    GENERATOR: ("respond", "satisfaction", "frustration"),
    MANIFESTING_GENERATOR: ("respond_then_inform", "satisfaction", "frustration_anger"),
    MANIFESTOR: ("inform", "peace", "anger"),
    PROJECTOR: ("wait_for_invitation", "success", "bitterness"),
    REFLECTOR: ("wait_lunar_cycle", "surprise", "disappointment"),
}

PROJECTOR_KINDS: tuple[str, ...] = ("mental", "energy", "classic")

# Authorities, in order of precedence.
EMOTIONAL = "emotional"
SACRAL = "sacral"
SPLENIC = "splenic"
EGO_MANIFESTED = "ego_manifested"
EGO_PROJECTED = "ego_projected"
SELF_PROJECTED = "self_projected"
MENTAL = "mental"
LUNAR = "lunar"

AUTHORITIES: tuple[str, ...] = (
    EMOTIONAL,
    SACRAL,
    SPLENIC,
    EGO_MANIFESTED,
    EGO_PROJECTED,
    SELF_PROJECTED,
    MENTAL,
    LUNAR,
)

#: Which authorities are mechanically possible for each type (invariant tests use this).
ALLOWED_AUTHORITIES: dict[str, frozenset[str]] = {
    GENERATOR: frozenset({EMOTIONAL, SACRAL}),
    MANIFESTING_GENERATOR: frozenset({EMOTIONAL, SACRAL}),
    MANIFESTOR: frozenset({EMOTIONAL, SPLENIC, EGO_MANIFESTED}),
    PROJECTOR: frozenset({EMOTIONAL, SPLENIC, EGO_PROJECTED, SELF_PROJECTED, MENTAL}),
    REFLECTOR: frozenset({LUNAR}),
}

# Profiles: (personality line, design line) → (angle, group)
#   angle: R right angle, J juxtaposition, L left angle
#   group: personal (right angle), fixed_fate (juxtaposition), transpersonal (4/6, left angle)
PROFILES: dict[tuple[int, int], tuple[str, str]] = {
    (1, 3): ("R", "personal"),
    (1, 4): ("R", "personal"),
    (2, 4): ("R", "personal"),
    (2, 5): ("R", "personal"),
    (3, 5): ("R", "personal"),
    (3, 6): ("R", "personal"),
    (4, 6): ("R", "transpersonal"),
    (4, 1): ("J", "fixed_fate"),
    (5, 1): ("L", "transpersonal"),
    (5, 2): ("L", "transpersonal"),
    (6, 2): ("L", "transpersonal"),
    (6, 3): ("L", "transpersonal"),
}

LINE_ARCHETYPES: dict[int, str] = {
    1: "investigator",
    2: "hermit",
    3: "martyr",
    4: "opportunist",
    5: "heretic",
    6: "role_model",
}

DEFINITIONS: tuple[str, ...] = ("none", "single", "split", "triple_split", "quadruple_split")
SPLIT_KINDS: tuple[str, ...] = ("simple", "wide")
