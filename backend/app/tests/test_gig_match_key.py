from __future__ import annotations

import pytest

from backend.app.services.gig_discovery_text import classify_gig_category, match_key


@pytest.mark.parametrize(
    "a, b",
    [
        ("DMA’s", "DMA's"),  # curly vs straight apostrophe, as seen on Setlist.fm vs Skiddle
        ("DMA's", "DMAs"),
        ("Fontaines D.C.", "Fontaines DC"),
        ("Beyoncé", "Beyonce"),
        ("Echo & The Bunnymen", "echo  AND the bunnymen"),
        ("The Snuts", "Snuts"),
        ("Mumford & Sons", "Mumford and Sons"),
        ("  Fat   Dog ", "fat dog"),
        ("Guns N’ Roses", "Guns N' Roses"),
    ],
)
def test_spellings_of_the_same_band_match(a: str, b: str):
    assert match_key(a) == match_key(b) != ""


@pytest.mark.parametrize(
    "a, b",
    [
        ("DMA's", "DMA"),
        ("Fat Dog", "Fat Cat"),
        ("Supergrass", "Super Grass Tribute"),
        ("The 1975", "The 1974"),
    ],
)
def test_different_bands_do_not_match(a: str, b: str):
    assert match_key(a) != match_key(b)


def test_a_bare_the_is_kept_and_empty_input_is_empty():
    assert match_key("The") == "the"
    assert match_key("The The") == "the the"
    assert match_key(None) == ""
    assert match_key("   ") == ""


def test_punctuation_only_names_do_not_collapse_into_each_other():
    assert match_key("!!!") == ""


@pytest.mark.parametrize(
    "title, description, genres, expected",
    [
        ("Pure Queen - Tribute to Queen", "", None, "tribute"),
        ("Definitely Oasis", "The UK's leading Oasis tribute band live on stage", None, "tribute"),
        ("Caroline Lowe as Amy Winehouse", "", None, "tribute"),
        ("The Music of Hans Zimmer", "", None, "tribute"),
        ("Sunday Open Mic Night", "", None, "open_mic"),
        ("Thursday Jam Session", "Bring your acoustic guitar for our open-mic jam", None, "open_mic"),
        ("Irish Folk Session", "", None, "open_mic"),
        ("Electric Covers Band", "", None, "covers"),
        ("80s Hits Party", "Playing all the biggest classics from the 80s", None, "covers"),
        ("Candlelight: Vivaldi's Four Seasons", "", None, "classical"),
        ("City of Birmingham Symphony Orchestra", "", None, "classical"),
        ("Evening Recital", "", ["Classical"], "classical"),
        ("The Feeling", "Playing their new album live", ["Indie"], "original"),
        ("Fontaines D.C.", "Romance UK Tour", ["Post-Punk"], "original"),
    ],
)
def test_classify_gig_category_identifies_music_types(
    title: str, description: str, genres: list[str] | None, expected: str
):
    assert classify_gig_category(title, description=description, genres=genres) == expected
