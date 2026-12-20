"""How well the rising-sign finder guesses, from its trial sessions; and tuning its weights.

A trial ("calibration") session is someone who knows their birth time and used the finder
without it; at the end the true rising sign is stored next to the guess. The report reads
only what those sessions stored (their reports and answers), so it costs no ephemeris work:

- accuracy: how often the first guess (and the first three) was right, the true sign's mean
  share, and the *information gain*: how many bits per session the evidence added over the
  starting shares (each sign's time on the horizon that day). Negative means it misled.
- reliability: when the first guess was given about 70 %, was it right about 70 % of the time?
- each question and source: how much it moved the true sign's share (the report's
  leave-one-out ``shift``), so questions that mislead or that most people skip stand out.

:func:`run_tuning` re-scores the trial sessions with the current engine and fits a weight per
evidence kind (``engine.rectification.tuning``); the result is saved as an inactive
:class:`RectificationTuning` for the owner to review and activate.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from ..engine import rectification as R
from ..models import Rectification, RectificationStatus, RectificationTuning, TuningSource
from . import services
from . import texts as T

logger = logging.getLogger(__name__)

#: Trial sessions read for the report (most recent first).
MAX_TRIALS = 2000
#: Fewer answers than this and a question's figures are only shown as "few data".
MIN_ANSWERS = 10
#: A question that moves the true sign's share by less than this (points) is "no effect".
EFFECT_POINTS = 0.5
#: More skips than this share and a question is flagged as one most people cannot answer.
SKIP_SHARE = 0.5
#: Fewer trial sessions than this and a fitted tuning is not recommended.
MIN_SESSIONS = 30
RELIABILITY_BINS = ((0.0, 0.3), (0.3, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 1.0001))
USAGE_DAYS = 30

KIND_LABELS = {
    "anchor": "Doğum hikâyesi",
    "family": "Aile tarihleri",
    "event": "Hayat olayları",
    "question": "Sorular",
}
TELLER_LABELS = {
    "mother": "anne anlattı",
    "witness": "doğumda bulunan anlattı",
    "family": "aile hikâyesi",
    "unsure": "emin değil",
}
KIN_LABELS = {
    "mother": "anne",
    "father": "baba",
    "spouse": "eş",
    "child": "çocuk",
    "sibling": "kardeş",
}


@dataclass
class Trial:
    """One finished trial session, as the report needs it."""

    public_id: str
    truth: str
    report: dict
    answers: list
    anchors: list
    relatives: list
    events: list
    accepted: set
    engine_version: str

    @property
    def shares(self) -> dict[str, float]:
        return {s["sign"]: s["p"] for s in self.report.get("signs", [])}

    @property
    def ranked(self) -> list[str]:
        return [s["sign"] for s in self.report.get("signs", [])]

    @property
    def true_share(self) -> float:
        return self.shares.get(self.truth, 0.0)

    @property
    def prior_share(self) -> float | None:
        prior = {s["sign"]: s["p"] for s in self.report.get("prior", [])}
        return prior.get(self.truth) if prior else None

    @property
    def gain_bits(self) -> float | None:
        prior = self.prior_share
        if not prior:
            return None
        return math.log2(max(self.true_share, 1e-6)) - math.log2(prior)

    def shift(self, entry: dict) -> float:
        """How much one piece of evidence moved the true sign's share (0–1)."""
        return float(entry.get("shift", {}).get(self.truth, 0.0))


def trial_sessions(version: str = ""):
    rows = Rectification.objects.filter(
        calibration=True, status=RectificationStatus.DONE, person__deleted_at__isnull=True
    ).exclude(true_sign="")
    if version:
        rows = rows.filter(engine_version=version)
    return rows.order_by("-created_at")


def trials(version: str = "") -> list[Trial]:
    fields = (
        "public_id",
        "true_sign",
        "report",
        "answers",
        "anchors",
        "relatives",
        "events",
        "ai",
        "engine_version",
    )
    out = []
    for row in trial_sessions(version).values(*fields)[:MAX_TRIALS]:
        out.append(
            Trial(
                public_id=str(row["public_id"]),
                truth=row["true_sign"],
                report=row["report"] or {},
                answers=row["answers"] or [],
                anchors=row["anchors"] or [],
                relatives=row["relatives"] or [],
                events=row["events"] or [],
                accepted=set((row["ai"] or {}).get("accepted", [])),
                engine_version=row["engine_version"],
            )
        )
    return out


# --- figures -----------------------------------------------------------------------------


def _mean(values: Iterable[float]) -> float | None:
    values = list(values)
    return sum(values) / len(values) if values else None


def _pct(part: int, whole: int) -> int | None:
    return round(100 * part / whole) if whole else None


def accuracy(items: list[Trial]) -> dict:
    n = len(items)
    hits = sum(t.ranked[:1] == [t.truth] for t in items)
    top3 = sum(t.truth in t.ranked[:3] for t in items)
    gains = [g for t in items if (g := t.gain_bits) is not None]
    ranks = [t.ranked.index(t.truth) + 1 for t in items if t.truth in t.ranked]
    return {
        "n": n,
        "hit": _pct(hits, n),
        "top3": _pct(top3, n),
        "share": round(100 * _mean(t.true_share for t in items)) if n else None,
        "rank": round(_mean(ranks), 1) if ranks else None,
        "gain": round(_mean(gains), 2) if gains else None,
        "gain_n": len(gains),
        "prior_share": round(100 * _mean(priors))
        if (priors := [p for t in items if (p := t.prior_share)])
        else None,
        # A blind guess of the sign rising longest that day: the bar the finder has to clear.
        "prior_hit": _pct(sum(_prior_first(t) == t.truth for t in items), n),
    }


def _prior_first(trial: Trial) -> str | None:
    prior = trial.report.get("prior") or []
    return prior[0]["sign"] if prior else None


def reliability(items: list[Trial]) -> list[dict]:
    rows = []
    for low, high in RELIABILITY_BINS:
        inside = [t for t in items if t.ranked and low <= t.shares[t.ranked[0]] < high]
        n = len(inside)
        rows.append(
            {
                "label": f"%{round(low * 100)}–{min(round(high * 100), 100)}",
                "n": n,
                "said": round(100 * _mean(t.shares[t.ranked[0]] for t in inside)) if n else None,
                "right": _pct(sum(t.ranked[0] == t.truth for t in inside), n),
            }
        )
    return rows


GROUPS: tuple[tuple[str, Callable[[Trial], bool]], ...] = (
    ("Yalnızca sorular", lambda t: not (t.anchors or t.relatives or t.events)),
    ("Doğum hikâyesi var", lambda t: bool(t.anchors)),
    ("Claude önerisi eklenmiş", lambda t: bool(t.accepted & {a["key"] for a in t.anchors})),
    ("Aile tarihi var", lambda t: bool(t.relatives)),
    ("Hayat olayı var", lambda t: bool(t.events)),
)


def groups(items: list[Trial]) -> list[dict]:
    rows = []
    for label, keep in GROUPS:
        acc = accuracy([t for t in items if keep(t)])
        rows.append({"label": label, **acc})
    return rows


@dataclass
class Effect:
    label: str
    shifts: list[float] = field(default_factory=list)
    asked: int = 0
    skipped: int = 0
    key: str = ""

    @property
    def n(self) -> int:
        return len(self.shifts)

    @property
    def points(self) -> float | None:
        return round(100 * _mean(self.shifts), 1) if self.shifts else None

    @property
    def helped(self) -> int | None:
        return _pct(sum(s > 0.001 for s in self.shifts), self.n)

    @property
    def skip_share(self) -> int | None:
        return _pct(self.skipped, self.asked)


def _entries(trial: Trial, kind: str) -> Iterable[dict]:
    return (e for e in trial.report.get("evidence", []) if e.get("kind") == kind)


def question_effects(items: list[Trial], disabled: frozenset[str]) -> list[dict]:
    effects = {q.key: Effect(str(T.QUESTIONS[q.key]["title"]), key=q.key) for q in R.BANK}
    for trial in items:
        for answer in trial.answers:
            effect = effects.get(answer["question"])
            if effect is None:
                continue
            effect.asked += 1
            effect.skipped += answer["option"] == R.SKIP
        for entry in _entries(trial, "question"):
            effect = effects.get(entry["meta"].get("question"))
            if effect is not None:
                effect.shifts.append(trial.shift(entry))
    rows = []
    for effect in effects.values():
        rows.append({**_effect_row(effect), "status": _question_status(effect, disabled)})
    return sorted(rows, key=lambda r: (r["points"] is None, -(r["points"] or 0)))


def _question_status(effect: Effect, disabled: frozenset[str]) -> str:
    if effect.key in disabled:
        return "kapalı"
    if effect.asked and effect.skipped / effect.asked > SKIP_SHARE and effect.asked >= MIN_ANSWERS:
        return "çoğu bilmiyor"
    if effect.n < MIN_ANSWERS:
        return "az veri"
    if effect.points is not None and effect.points <= -EFFECT_POINTS:
        return "yanıltıyor"
    if effect.points is not None and effect.points < EFFECT_POINTS:
        return "etkisiz"
    return "işe yarıyor"


def _effect_row(effect: Effect) -> dict:
    return {
        "label": effect.label,
        "key": effect.key,
        "n": effect.n,
        "asked": effect.asked,
        "skip": effect.skip_share,
        "points": effect.points,
        "helped": effect.helped,
    }


def source_effects(items: list[Trial]) -> list[dict]:
    effects: dict[str, Effect] = {}

    def add(label: str, value: float) -> None:
        effects.setdefault(label, Effect(label)).shifts.append(value)

    for trial in items:
        for entry in _entries(trial, "anchor"):
            anchor = entry["meta"].get("anchor", {})
            teller = TELLER_LABELS.get(anchor.get("teller", ""), anchor.get("teller", "?"))
            add(f"Doğum hikâyesi · {teller}", trial.shift(entry))
            origin = "Claude önerisi" if anchor.get("key") in trial.accepted else "elle eklenen"
            add(f"Doğum hikâyesi · {origin}", trial.shift(entry))
        for entry in _entries(trial, "family"):
            kin = entry["meta"].get("kin", "")
            add(f"Aile · {KIN_LABELS.get(kin, kin)}", trial.shift(entry))
        for entry in _entries(trial, "event"):
            kind = entry["meta"].get("event", "")
            add(f"Hayat olayı · {T.EVENT_TITLES.get(kind, kind)}", trial.shift(entry))
    rows = [_effect_row(e) for e in effects.values()]
    return sorted(rows, key=lambda r: r["label"])


def usage(now=None) -> dict:
    """The last 30 days of every session, trial or not, and what the Claude layer cost."""
    now = now or timezone.now()
    since = now - timedelta(days=USAGE_DAYS)
    recent = Rectification.objects.filter(created_at__gte=since)
    counts = recent.aggregate(
        started=Count("pk"),
        finished=Count("pk", filter=Q(status=RectificationStatus.DONE)),
        applied=Count("pk", filter=Q(applied_at__isnull=False)),
        trials=Count("pk", filter=Q(calibration=True)),
        ai_on=Count("pk", filter=Q(ai_consent_at__isnull=False)),
    )
    calls = cost = 0.0
    for data in recent.filter(ai_consent_at__isnull=False).values_list("ai", flat=True):
        calls += sum((data or {}).get("calls", {}).values())
        cost += float((data or {}).get("usage", {}).get("cost_usd", 0.0))
    return {**counts, "ai_calls": int(calls), "ai_cost": round(cost, 2), "days": USAGE_DAYS}


def versions() -> list[tuple[str, int]]:
    rows = trial_sessions().values_list("engine_version").annotate(n=Count("pk")).order_by("-engine_version")
    return [(version or "?", n) for version, n in rows]


def tuning_rows() -> dict:
    active = RectificationTuning.objects.filter(is_active=True).first()
    latest = RectificationTuning.objects.filter(source=TuningSource.CALIBRATION).first()
    return {"active": active, "latest": latest, "weights": services.active_tuning().weights}


def _num(value: float | None, digits: int = 1, sign: bool = False) -> str:
    if value is None:
        return "—"
    text = f"{value:+.{digits}f}" if sign else f"{value:.{digits}f}"
    return text.replace(".", ",")


def _percent(value: int | None) -> str:
    return "—" if value is None else f"%{value}"


def _table(headers: list[str], rows: list[list]) -> dict:
    return {"headers": headers, "rows": [[("—" if cell is None else cell) for cell in row] for row in rows]}


def tables(data: dict) -> dict:
    """The report's lists as the admin's table component wants them (text cells)."""
    return {
        "reliability": _table(
            ["İlk tahminin payı", "Oturum", "Ortalama söylenen", "Gerçekte tutan"],
            [[r["label"], r["n"], _percent(r["said"]), _percent(r["right"])] for r in data["reliability"]],
        ),
        "groups": _table(
            ["Oturumlar", "Sayı", "İlk tahmin isabeti", "İlk üçte", "Bilgi kazancı (bit)"],
            [
                [g["label"], g["n"], _percent(g["hit"]), _percent(g["top3"]), _num(g["gain"], 2, sign=True)]
                for g in data["groups"]
            ],
        ),
        "questions": _table(
            ["Soru", "Soruldu", "Bilmiyorum", "Doğru burca katkı (puan)", "Yardım ettiği", "Durum"],
            [
                [
                    q["label"],
                    q["asked"],
                    _percent(q["skip"]),
                    _num(q["points"], sign=True),
                    _percent(q["helped"]),
                    q["status"],
                ]
                for q in data["questions"]
            ],
        ),
        "sources": _table(
            ["Kaynak", "Sayı", "Doğru burca katkı (puan)", "Yardım ettiği"],
            [
                [r["label"], r["n"], _num(r["points"], sign=True), _percent(r["helped"])]
                for r in data["sources"]
            ],
        ),
        "weights": _table(
            ["Kanıt türü", "Etkin ağırlık"],
            [[KIND_LABELS[k], _num(w, 2)] for k, w in data["tuning"]["weights"].items()],
        ),
    }


def report(version: str = "") -> dict:
    items = trials(version)
    tuning = services.active_tuning()
    data = {
        "version": version,
        "versions": versions(),
        "accuracy": accuracy(items),
        "reliability": reliability(items),
        "groups": groups(items),
        "questions": question_effects(items, tuning.disabled),
        "sources": source_effects(items),
        "usage": usage(),
        "tuning": tuning_rows(),
        "disabled": [str(T.QUESTIONS[k]["title"]) for k in sorted(tuning.disabled)],
        "min_answers": MIN_ANSWERS,
        "min_sessions": MIN_SESSIONS,
    }
    data["tables"] = tables(data)
    return data


# --- tuning ------------------------------------------------------------------------------


class NoTrials(Exception):
    """There is no finished trial session to tune on."""


def cases(limit: int | None = None) -> list[R.tuning.Case]:
    """The trial sessions re-scored by the current engine, every weight 1."""
    rows = trial_sessions().select_related("person")
    if limit:
        rows = rows[:limit]
    out = []
    for session in rows:
        try:
            ws = services.workspace(session)
            out.append(R.tuning.Case(grid=ws.grid, evidence=tuple(ws.raw_evidence), truth=session.true_sign))
        except Exception:  # one broken session must not stop the run
            logger.exception("Rectify calibration: could not re-score session %s", session.public_id)
    return out


def run_tuning(
    *, min_sessions: int = MIN_SESSIONS, folds: int = 5, save: bool = True, limit: int | None = None
) -> tuple[RectificationTuning, list[R.tuning.Case]]:
    """Fit weights on the trial sessions; the result is saved inactive (unless ``save`` is off)."""
    found = cases(limit)
    if not found:
        raise NoTrials
    active = services.active_tuning()
    start = active.weights
    silent = dict.fromkeys(R.tuning.KINDS, 0.0)
    fitted = R.tuning.fit(found, start)
    cv_gain = R.tuning.cross_validate(found, start, folds=folds) if len(found) >= 2 else None
    scores = {
        "prior": round(R.tuning.log_score(found, silent), 4),
        "start": round(R.tuning.log_score(found, start), 4),
        "fitted": round(R.tuning.log_score(found, fitted), 4),
        "cv_gain": None if cv_gain is None else round(cv_gain, 4),
        "folds": min(folds, len(found)),
        "start_weights": start,
        "enough": len(found) >= min_sessions and cv_gain is not None and cv_gain > 0,
    }
    row = RectificationTuning(
        name=f"Deneme verisi · {timezone.localdate():%d.%m.%Y} · {len(found)} oturum",
        source=TuningSource.CALIBRATION,
        weights=fitted,
        disabled_questions=sorted(active.disabled),
        sessions=len(found),
        engine_version=R.RECTIFICATION_VERSION,
        scores=scores,
    )
    if save:
        row.save()
    return row, found


__all__ = [
    "MIN_SESSIONS",
    "NoTrials",
    "accuracy",
    "cases",
    "question_effects",
    "reliability",
    "report",
    "run_tuning",
    "source_effects",
    "trials",
    "usage",
]
