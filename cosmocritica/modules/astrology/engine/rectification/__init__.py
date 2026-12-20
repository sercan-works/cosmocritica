"""Birth-time rectification: which rising sign, and which minutes, fit what a person knows.

The birth day (or a narrower window) is cut into slices about one degree of Ascendant
apart (:func:`build_grid`). Every piece of evidence, from a birth-story anchor ("the
news came after the afternoon call to prayer") to a questionnaire answer or a life
event, is a log-likelihood per slice (:class:`Evidence`). :func:`infer` combines them
with a prior that is uniform in time, and :func:`explain` reports the sign shares, the
likeliest time ranges and what each piece changed.

Everything here is deterministic: the same answers always give the same percentages.
No language model computes a figure; text is written from :func:`explain`'s report.

``RECTIFICATION_VERSION``: PATCH = report shape or labels only; MINOR = scoring changed
(weights, caps, floor: stored sessions should be re-scored); MAJOR = the grid changed.
"""

from __future__ import annotations

from . import tuning
from .anchors import (
    Anchor,
    Channel,
    DayClock,
    DayPart,
    Mark,
    Moment,
    Relation,
    Teller,
    UnavailableMarkError,
    anchor_evidence,
    day_clock,
    local_instant,
)
from .events import (
    EVENT_BOOST,
    EVENT_FOCUS,
    Axis,
    EventKind,
    LifeEvent,
    Timing,
    event_evidence,
    event_timing,
)
from .evidence import DEFAULT_MAX_RATIO, Evidence, Window, categorical, soft_interval, soft_windows
from .family import (
    ECHO_BOOST,
    KIN_BODIES,
    KIN_TARGETS,
    KIN_WEIGHT,
    Kin,
    Point,
    Relative,
    Target,
    echo_evidence,
    relative_points,
)
from .grid import Grid, build_grid, sign_names
from .ledger import explain
from .posterior import DEFAULT_FLOOR, Posterior, TimeRange, infer
from .questions import (
    BANK,
    BANK_BY_KEY,
    MAX_QUESTIONS,
    SKIP,
    TARGET_SHARE,
    Option,
    Pick,
    Question,
    answer_evidence,
    expected_gain,
    features,
    next_question,
)

RECTIFICATION_VERSION = "0.7.0"

__all__ = [
    "BANK",
    "BANK_BY_KEY",
    "DEFAULT_FLOOR",
    "DEFAULT_MAX_RATIO",
    "ECHO_BOOST",
    "EVENT_BOOST",
    "EVENT_FOCUS",
    "KIN_BODIES",
    "KIN_TARGETS",
    "KIN_WEIGHT",
    "MAX_QUESTIONS",
    "RECTIFICATION_VERSION",
    "SKIP",
    "TARGET_SHARE",
    "Anchor",
    "Axis",
    "Channel",
    "DayClock",
    "DayPart",
    "EventKind",
    "Evidence",
    "Grid",
    "Kin",
    "LifeEvent",
    "Mark",
    "Moment",
    "Option",
    "Pick",
    "Point",
    "Posterior",
    "Question",
    "Relation",
    "Relative",
    "Target",
    "Teller",
    "TimeRange",
    "Timing",
    "UnavailableMarkError",
    "Window",
    "anchor_evidence",
    "answer_evidence",
    "build_grid",
    "categorical",
    "day_clock",
    "echo_evidence",
    "event_evidence",
    "event_timing",
    "expected_gain",
    "explain",
    "features",
    "infer",
    "local_instant",
    "next_question",
    "relative_points",
    "sign_names",
    "soft_interval",
    "soft_windows",
    "tuning",
]
