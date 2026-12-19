"""Case endings on names by vowel harmony."""

import pytest

from cosmocritica.core.turkish import ending, inflect


@pytest.mark.parametrize(
    ("name", "case", "expected"),
    [
        ("Ayşe", "nin", "Ayşe’nin"),
        ("Mehmet", "nin", "Mehmet’in"),
        ("Can", "nin", "Can’ın"),
        ("Oğuz", "nin", "Oğuz’un"),
        ("Gönül", "nin", "Gönül’ün"),
        ("Ali", "nin", "Ali’nin"),
        ("Duru", "nin", "Duru’nun"),
        ("Ayşe", "i", "Ayşe’yi"),
        ("Mehmet", "i", "Mehmet’i"),
        ("Burak", "i", "Burak’ı"),
        ("Ayşe", "e", "Ayşe’ye"),
        ("Burak", "e", "Burak’a"),
        ("Mehmet", "de", "Mehmet’te"),
        ("Can", "de", "Can’da"),
        ("Ayşe", "de", "Ayşe’de"),
        ("Mehmet", "den", "Mehmet’ten"),
        ("Oya", "den", "Oya’dan"),
        ("Ayşe", "le", "Ayşe’yle"),
        ("Burak", "le", "Burak’la"),
        ("Mehmet", "le", "Mehmet’le"),
        # Upper-case dotless I and dotted İ fold the Turkish way; the last word decides.
        ("IŞIK", "nin", "IŞIK’ın"),
        ("Zeynep Yıldız", "e", "Zeynep Yıldız’a"),
        ("  Elif ", None, "Elif"),
    ],
)
def test_inflect(name, case, expected):
    assert inflect(name, case) == expected


def test_a_name_without_a_vowel_reads_as_front():
    assert ending("Ş.", "nin") == "’in"


def test_unknown_case_is_an_error():
    with pytest.raises(ValueError, match="unknown case"):
        ending("Ayşe", "x")
