"""The pure tarot engine: deck facts, spreads, drawing and spread patterns."""

from __future__ import annotations

import random
from collections import Counter

import pytest

from cosmocritica.modules.tarot.engine import CARD_KEYS, CARDS, SPREADS, card, draw, spread_patterns
from cosmocritica.modules.tarot.engine import patterns as P
from cosmocritica.modules.tarot.engine.deck import SUITS
from cosmocritica.modules.tarot.engine.draw import valid_picks

# --- deck ------------------------------------------------------------------------------


def test_deck_has_78_unique_cards():
    assert len(CARD_KEYS) == len(set(CARD_KEYS)) == 78
    assert [c.order for c in CARDS.values()] == list(range(78))


def test_majors_and_suits():
    majors = [c for c in CARDS.values() if c.is_major]
    assert [c.key for c in majors] == [f"major-{n:02d}" for n in range(22)]
    per_suit = Counter(c.suit for c in CARDS.values() if not c.is_major)
    assert per_suit == dict.fromkeys(SUITS, 14)
    assert sum(c.is_court for c in CARDS.values()) == 16
    assert sum(c.is_pip for c in CARDS.values()) == 40


def test_smith_waite_order_and_golden_dawn_correspondences():
    assert (card("major-08").name, card("major-08").astro) == ("strength", "sign:leo")
    assert (card("major-11").name, card("major-11").astro) == ("justice", "sign:libra")
    assert (card("major-00").astro, card("major-00").element) == ("element:air", "air")
    assert (card("major-01").astro, card("major-01").element) == ("planet:mercury", "")
    assert card("major-13").element == "water"  # Death ↔ Scorpio


def test_minor_elements_follow_the_suit():
    assert {card(f"{suit}-05").element for suit in SUITS} == {"fire", "water", "air", "earth"}
    assert card("cups-01").element == "water"


# --- spreads ---------------------------------------------------------------------------


def test_spread_sizes():
    assert {key: s.size for key, s in SPREADS.items()} == {
        "daily": 1,
        "three": 3,
        "celtic": 10,
        "relationship": 5,
    }
    assert sum(s.size for s in SPREADS.values()) == 19
    for s in SPREADS.values():
        assert len(set(s.position_keys)) == s.size


def test_only_the_celtic_challenge_crosses():
    crossing = [(k, p.key) for k, s in SPREADS.items() for p in s.positions if p.crossing]
    assert crossing == [("celtic", "challenge")]


# --- drawing ---------------------------------------------------------------------------


@pytest.mark.parametrize("spread_key", list(SPREADS))
def test_draw_deals_distinct_cards_in_position_order(spread_key):
    drawn = draw(spread_key, rng=random.Random(7))
    assert [d.position for d in drawn] == list(SPREADS[spread_key].position_keys)
    assert len({d.card for d in drawn}) == len(drawn)
    assert all(d.card in CARDS for d in drawn)


def test_picks_index_into_the_server_shuffle():
    shuffled = list(CARD_KEYS)
    random.Random(3).shuffle(shuffled)
    drawn = draw("three", picks=[5, 0, 77], reversals=False, rng=random.Random(3))
    assert [d.card for d in drawn] == [shuffled[5], shuffled[0], shuffled[77]]


def test_without_picks_the_top_cards_are_dealt():
    shuffled = list(CARD_KEYS)
    random.Random(3).shuffle(shuffled)
    drawn = draw("three", reversals=False, rng=random.Random(3))
    assert [d.card for d in drawn] == shuffled[:3]


@pytest.mark.parametrize(
    "picks",
    [None, [1, 2], [1, 2, 3, 4], [1, 1, 2], [0, 1, 78], [-1, 2, 3], ["a", 2, 3]],
)
def test_unusable_picks_are_ignored(picks):
    assert valid_picks(picks, 3) is None


def test_reversals_off_means_upright():
    assert not any(d.reversed for d in draw("celtic", reversals=False, rng=random.Random(1)))


def test_reversals_on_turns_some_cards():
    rng = random.Random(11)
    flags = [d.reversed for _ in range(50) for d in draw("celtic", rng=rng)]
    assert 0.35 < sum(flags) / len(flags) < 0.65


def test_draw_as_dict():
    drawn = draw("daily", reversals=False, rng=random.Random(0))[0]
    assert drawn.as_dict() == {"position": "card", "card": drawn.card, "reversed": False}


# --- patterns --------------------------------------------------------------------------


def up(*keys: str) -> list[tuple[str, bool]]:
    return [(k, False) for k in keys]


def test_a_single_card_has_no_patterns():
    assert spread_patterns(up("major-00")) == []


def test_two_majors_in_three_cards():
    assert spread_patterns(up("major-00", "major-01", "cups-05")) == [P.MAJORS_MANY]


def test_dominant_suit_needs_a_clear_lead():
    assert P.suit_pattern("cups") in spread_patterns(up("cups-02", "cups-09", "wands-05"))
    assert not any(p.startswith("suit:") for p in spread_patterns(up("cups-02", "wands-09", "major-05")))
    # Ten cards: three of a suit is not enough, four is.
    ten = up(
        "cups-02",
        "cups-03",
        "cups-04",
        "wands-05",
        "wands-06",
        "swords-07",
        *[f"major-{n:02d}" for n in range(4)],
    )
    assert not any(p.startswith("suit:") for p in spread_patterns(ten))
    ten[3] = ("cups-05", False)
    assert P.suit_pattern("cups") in spread_patterns(ten)


def test_no_majors_in_a_larger_spread():
    found = spread_patterns(up("cups-02", "wands-03", "swords-04", "pentacles-05", "cups-06"))
    assert P.MAJORS_NONE in found


def test_court_cards_and_repeated_ranks():
    found = spread_patterns(up("cups-11", "wands-13", "swords-01", "pentacles-01", "major-03"))
    assert P.COURT_MANY in found
    assert P.rank_pattern(1) in found


def test_many_reversed():
    cards = [("cups-02", True), ("wands-03", True), ("swords-04", False)]
    assert P.REVERSED_MANY in spread_patterns(cards)
    assert P.REVERSED_MANY not in spread_patterns(
        [("cups-02", True), ("wands-03", False), ("swords-04", False)]
    )


def test_every_found_pattern_is_catalogued():
    rng = random.Random(5)
    for _ in range(300):
        for spread_key in ("three", "celtic", "relationship"):
            drawn = draw(spread_key, rng=rng)
            assert set(spread_patterns([(d.card, d.reversed) for d in drawn])) <= set(P.ALL_PATTERNS)
