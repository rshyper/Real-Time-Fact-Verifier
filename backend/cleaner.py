"""Regex-based claim and headline cleaner (no ML required)."""

from __future__ import annotations

import hashlib
import re

# URLs (http/https, www, and common shortener/domain patterns)
_URL_RE = re.compile(
    r"""(?i)\b(?:https?://|www\.)\S+|"""
    r"""\b(?:t\.co|bit\.ly|tinyurl\.com|youtu\.be|lnkd\.in|goo\.gl|ow\.ly)/\S+""",
    re.VERBOSE,
)

# Email addresses and social handles
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_MENTION_RE = re.compile(r"(?<!\w)@[A-Za-z0-9_]+")
_HASHTAG_RE = re.compile(r"#(\w+)")

# Emojis, pictographs, dingbats, flags, variation selectors, and zero-width joiners
_EMOJI_RE = re.compile(
    "["
    "\U0001F1E0-\U0001F1FF"  # flags
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F680-\U0001F6FF"  # transport & map symbols
    "\U0001F700-\U0001F77F"  # alchemical symbols
    "\U0001F780-\U0001F7FF"  # geometric shapes extended
    "\U0001F800-\U0001F8FF"  # supplemental arrows-C
    "\U0001F900-\U0001F9FF"  # supplemental symbols & pictographs
    "\U0001FA00-\U0001FA6F"  # chess symbols
    "\U0001FA70-\U0001FAFF"  # symbols & pictographs extended-A
    "\U00002600-\U000027BF"  # misc symbols & dingbats
    "\U00002300-\U000023FF"  # misc technical
    "\U0000FE0E-\U0000FE0F"  # variation selectors
    "\U0000200D"             # zero-width joiner
    "]+",
    flags=re.UNICODE,
)

# Bracketed media/newsroom tags such as [VIDEO], (WATCH), [EXCLUSIVE]
_TAG_BRACKETS_RE = re.compile(
    r"(?i)[\[\(]\s*(?:video|watch|audio|live|update|updated|exclusive|breaking|"
    r"developing|urgent|photos?|pic|pics|viral|fact\s*check|thread|sponsored)\s*[\]\)]"
)

# Common spam, sensationalist, and forwarded-message filler phrases
_FILLER_PHRASES_RE = re.compile(
    r"""(?i)\b(?:
        breaking\s+news|
        breaking|
        just\s+in|
        urgent\s+alert|
        red\s+alert|
        high\s+alert|
        urgent|
        shocking\s+truth|
        shocking|
        bombshell|
        must\s+(?:read|watch|share|see)|
        you\s+won'?t\s+believe(?:\s+what\s+happened|\s+this)?|
        share\s+(?:this\s+)?before\s+(?:it\s+is\s+|it'?s\s+)?(?:deleted|removed|banned|taken\s+down)|
        forward(?:ed)?\s+as\s+received|
        forward\s+(?:this|to\s+(?:all|everyone|your\s+groups?|\d+\s+people))|
        please\s+(?:share|forward|read|repost)|
        spread\s+the\s+word|
        exposed|
        100\s*%\s*(?:real|true|confirmed|fake|verified)|
        viral\s+(?:video|news|post|claim|message)|
        big\s+news|
        exclusive|
        confirmed\s*:|
        alert\s*:|
        warning\s*:|
        watch\s+now|
        click\s+here|
        read\s+more|
        subscribe\s+now
    )\b""",
    re.VERBOSE,
)

# Smart quotes / dashes / weird unicode punctuation normalization
_CHAR_NORMALIZE = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": " ",
        "\u2026": " ",
        "\u00a0": " ",
    }
)

# Repeated punctuation and stray symbols (keep apostrophes, hyphens, %, $, and alphanumeric)
_STRAY_PUNCT_RE = re.compile(r"""[!?.,;:/*+=_|\\~`^<>[\]{}()"']+""")
_REPEATED_HYPHEN_RE = re.compile(r"(?<!\w)-+|-(?!\w)")
_WHITESPACE_RE = re.compile(r"\s+")

MAX_QUERY_WORDS = 8
MAX_QUERY_CHARS = 100

# Short stopwords that hurt strict AND matching on Fact Check / GNews APIs.
_STOPWORDS = frozenset(
    {
        "a", "an", "the", "of", "in", "on", "at", "to", "for", "with", "by",
        "from", "into", "about", "that", "this", "these", "those", "and", "or",
        "is", "are", "was", "were", "be", "been", "being", "has", "have", "had",
        "will", "would", "could", "should", "may", "might", "can", "it", "its",
        "his", "her", "their", "our", "your", "as",
    }
)


def clean_claim(raw_text: str, *, max_words: int = MAX_QUERY_WORDS, max_chars: int = MAX_QUERY_CHARS) -> str:
    """Turn a messy headline, viral forward, or URL-filled post into a concise search query."""
    if not raw_text:
        return ""

    text = raw_text.translate(_CHAR_NORMALIZE)
    text = _URL_RE.sub(" ", text)
    text = _EMAIL_RE.sub(" ", text)
    text = _MENTION_RE.sub(" ", text)
    text = _HASHTAG_RE.sub(r" \1 ", text)
    text = _EMOJI_RE.sub(" ", text)
    text = _TAG_BRACKETS_RE.sub(" ", text)
    text = _FILLER_PHRASES_RE.sub(" ", text)
    text = _STRAY_PUNCT_RE.sub(" ", text)
    text = _REPEATED_HYPHEN_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()

    if not text:
        # Fallback: keep alphanumeric tokens from the original text (minus URLs/emojis)
        fallback = _URL_RE.sub(" ", raw_text.translate(_CHAR_NORMALIZE))
        fallback = _EMOJI_RE.sub(" ", fallback)
        fallback = _STRAY_PUNCT_RE.sub(" ", fallback)
        text = _WHITESPACE_RE.sub(" ", fallback).strip()

    words = text.split()
    if max_words > 0 and len(words) > max_words:
        words = words[:max_words]
    concise = " ".join(words)

    if max_chars > 0 and len(concise) > max_chars:
        trimmed = concise[:max_chars].rsplit(" ", 1)[0].strip()
        concise = trimmed if trimmed else concise[:max_chars].strip()

    return concise


def simplify_query(cleaned_query: str, *, max_words: int = 3) -> str:
    """Extract a shorter core-keyword query for fallback search recall."""
    words = [w for w in cleaned_query.split() if w.lower() not in _STOPWORDS]
    if not words:
        words = cleaned_query.split()
    return " ".join(words[:max_words])


def build_cache_key(cleaned_query: str, language: str = "en") -> str:
    """Create a deterministic SHA-256 cache key for a cleaned query and language."""
    normalized = _WHITESPACE_RE.sub(" ", cleaned_query.strip().lower())
    lang = language.strip().lower()
    payload = f"{lang}:{normalized}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
