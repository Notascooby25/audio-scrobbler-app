"""Small text helpers shared by every gig discovery source (no database or network use)."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

_WHITESPACE = re.compile(r"\s+")
_AMPERSAND = re.compile(r"\s*&\s*")
_DROPPED_MARKS = re.compile(r"['\u2019\u2018`\u00b4\u02bc.]")  # apostrophes of every kind, and full stops
_NOT_ALPHANUMERIC = re.compile(r"[\W_]+")


def sanitize_external_url(url: str | None) -> str | None:
    """Allow only http/https external URLs; drop javascript:, data:, or malformed strings."""
    if not url or not isinstance(url, str):
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    return cleaned[:512]


def normalize_artist_key(name: str | None) -> str:
    return (name or "").strip().lower()


def canonical_artist_key(name: str | None) -> str:
    """Lower-case, collapse spaces and treat '&' and 'and' alike, so spellings compare equal."""
    text = _AMPERSAND.sub(" and ", normalize_artist_key(name))
    return _WHITESPACE.sub(" ", text).strip()


def match_key(name: str | None) -> str:
    """Key for deciding two spellings are the same band or act.

    Ignores case, accents, apostrophes of every kind (DMA's, DMA\u2019s, DMAs), full stops
    (Fontaines D.C. = Fontaines DC), other punctuation and spacing, treats '&' and 'and' alike,
    and drops a leading 'The' (The Snuts = Snuts). Used only to compare names, never stored.
    """
    text = unicodedata.normalize("NFKD", name or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    text = _AMPERSAND.sub(" and ", text)
    text = _DROPPED_MARKS.sub("", text)
    text = _NOT_ALPHANUMERIC.sub(" ", text).strip()
    if text.startswith("the "):
        remainder = text[4:]
        if remainder and remainder != "the":
            text = remainder
    return text


_TRIBUTE_PATTERN = re.compile(
    r"\b(?:tributes?|soundalike|lookalike|impersonator|celebrating\s+the\s+music\s+of|the\s+music\s+of)\b"
    r"|\buk['\u2019]?s\s+(?:no\.?\s*1|number\s+one|premier|leading|finest|official|top|best)\s+"
    r"(?:[\w&'-]+\s+){0,4}(?:tribute|band|act|show|experience)\b",
    re.IGNORECASE,
)
_PERFORMER_AS_STAR = re.compile(
    r"^[A-Z][A-Za-z'\u2019.-]+\s+[A-Z][A-Za-z'\u2019.-]+(?:\s+[A-Z][A-Za-z'\u2019.-]+)?\s+as\s+[A-Z][A-Za-z'\u2019.-]+"
)
_OPEN_MIC_PATTERN = re.compile(
    r"\b(?:open[\s-]*mi[ck]e?|jam\s+(?:night|session)s?|(?:acoustic|folk)\s+sessions?|songwriters?\s+circle)\b",
    re.IGNORECASE,
)
_COVERS_PATTERN = re.compile(
    r"\b(?:covers?\s+(?:band|night|duo|trio|show|act)s?|(?:party|function|wedding)\s+band)\b"
    r"|\bplaying\s+(?:all\s+)?the\s+(?:best|biggest|greatest)?\s*(?:hits|classics)\b"
    r"|\b(?:50s|60s|70s|80s|90s|00s)\s+(?:hits|classics|covers|party|revival)\b",
    re.IGNORECASE,
)
_CLASSICAL_PATTERN = re.compile(
    r"\b(?:candlelight|symphony|philharmonic|orchestra|orchestral|string\s+quartet|"
    r"chamber\s+music|classical|recital|choral|concerto|opera\s+gala)\b",
    re.IGNORECASE,
)
_CLASSICAL_GENRES = frozenset({"classical", "opera", "chamber music", "orchestral", "choral"})


def classify_gig_category(
    event_name: str | None,
    description: str | None = None,
    genres: list[str] | None = None,
) -> str:
    """Classify a listing into original, tribute, open_mic, covers, or classical."""
    title = (event_name or "").strip()
    desc = (description or "").strip()
    combined = f"{title}\n{desc}" if desc else title

    if _TRIBUTE_PATTERN.search(combined) or _PERFORMER_AS_STAR.search(title):
        return "tribute"
    if _OPEN_MIC_PATTERN.search(combined):
        return "open_mic"
    if _COVERS_PATTERN.search(combined):
        return "covers"
    if _CLASSICAL_PATTERN.search(combined):
        return "classical"
    for genre in genres or []:
        if str(genre or "").strip().lower() in _CLASSICAL_GENRES:
            return "classical"
    return "original"
