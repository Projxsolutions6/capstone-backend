"""
app/services/sanitizer.py
─────────────────────────
Privacy-preserving input sanitization and metadata extraction.

DESIGN PRINCIPLES
-----------------
1. Raw text NEVER leaves this module as-is.  Every public method either
   returns abstract metadata (sentiment label, signal flags, counts) or a
   scrubbed version of the input with PII removed.
2. All processing is synchronous and local — no network calls.
3. Callers should pass the OUTPUT of these functions to external APIs,
   never the original user-supplied string.
"""

from __future__ import annotations

import re
import logging
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


# ── Regex helpers ──────────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b')
_PHONE_RE = re.compile(r'\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b')
_URL_RE = re.compile(r'https?://\S+|www\.\S+', re.IGNORECASE)
_CREDIT_CARD_RE = re.compile(r'\b(?:\d[ -]?){13,16}\b')

_POSITIVE_WORDS = frozenset([
    'happy', 'great', 'love', 'amazing', 'wonderful', 'excited', 'blessed',
    'grateful', 'joy', 'celebrate', 'success', 'beautiful', 'fantastic',
    'awesome', 'proud', 'thrilled',
])
_NEGATIVE_WORDS = frozenset([
    'sad', 'bad', 'hate', 'terrible', 'awful', 'angry', 'upset',
    'disappointed', 'frustrated', 'struggle', 'hurt', 'pain', 'worry',
])
_CONFLICT_KEYWORDS = frozenset([
    'angry', 'mad', 'upset', 'annoyed', 'frustrated', 'pissed',
    'argue', 'fight', 'disagree', 'problem', 'issue',
])
_ROMANTIC_KEYWORDS = frozenset([
    'love', 'adore', 'miss', 'heart', 'beautiful', 'gorgeous',
    'babe', 'baby', 'honey', 'sweetheart', 'darling',
])

_MAX_INPUT_LENGTH = 4_000  # chars — hard cap before any processing


# ── Public API ─────────────────────────────────────────────────────────────────

def extract_message_metadata(message: str) -> Dict:
    """
    Extract abstract metadata from a private message WITHOUT exposing content.

    Safe to pass to external APIs.  Contains no raw text.

    Returns
    -------
    {
        "word_count": int,
        "char_count": int,
        "has_question": bool,
        "has_exclamation": bool,
        "sentiment_label": "positive" | "negative" | "neutral" | "mixed",
        "has_conflict_signals": bool,
        "has_romantic_signals": bool,
        "emoji_count": int,
        "contains_url": bool,
        "contains_email": bool,
    }
    """
    if not message:
        return _empty_metadata()

    text = _truncate(message)
    text_lower = text.lower()
    words = re.findall(r'\b\w+\b', text_lower)

    pos = sum(1 for w in words if w in _POSITIVE_WORDS)
    neg = sum(1 for w in words if w in _NEGATIVE_WORDS)

    if pos > neg * 1.5:
        sentiment = "positive"
    elif neg > pos * 1.5:
        sentiment = "negative"
    elif pos > 0 and neg > 0:
        sentiment = "mixed"
    else:
        sentiment = "neutral"

    emoji_count = _count_emoji(text)

    return {
        "word_count": len(words),
        "char_count": len(text),
        "has_question": "?" in text,
        "has_exclamation": "!" in text,
        "sentiment_label": sentiment,
        "has_conflict_signals": any(w in _CONFLICT_KEYWORDS for w in words),
        "has_romantic_signals": any(w in _ROMANTIC_KEYWORDS for w in words),
        "emoji_count": emoji_count,
        "contains_url": bool(_URL_RE.search(text)),
        "contains_email": bool(_EMAIL_RE.search(text)),
    }


def extract_post_metadata(post_text: str) -> Dict:
    """
    Extract abstract metadata from a public post WITHOUT exposing its text.

    Safe to pass to external APIs.

    Returns
    -------
    {
        "word_count": int,
        "char_count": int,
        "sentiment_label": str,
        "has_hashtags": bool,
        "hashtag_count": int,
        "has_mentions": bool,
        "has_url": bool,
        "estimated_reading_seconds": int,
    }
    """
    if not post_text:
        return {}

    text = _truncate(post_text)
    text_lower = text.lower()
    words = re.findall(r'\b\w+\b', text_lower)

    pos = sum(1 for w in words if w in _POSITIVE_WORDS)
    neg = sum(1 for w in words if w in _NEGATIVE_WORDS)

    if pos > neg * 1.5:
        sentiment = "positive"
    elif neg > pos * 1.5:
        sentiment = "negative"
    else:
        sentiment = "neutral"

    hashtags = re.findall(r'#\w+', text)
    mentions = re.findall(r'@\w+', text)
    word_count = len(words)

    return {
        "word_count": word_count,
        "char_count": len(text),
        "sentiment_label": sentiment,
        "has_hashtags": bool(hashtags),
        "hashtag_count": len(hashtags),
        "has_mentions": bool(mentions),
        "has_url": bool(_URL_RE.search(text)),
        "estimated_reading_seconds": max(1, word_count // 3),
    }


def scrub_pii(text: str) -> str:
    """
    Remove known PII patterns from text.

    Replaces emails, phone numbers, URLs, and card numbers with placeholder
    tokens.  The scrubbed string is safer to log or pass externally, but
    callers should still prefer metadata-only functions where possible.
    """
    if not text:
        return text

    text = _truncate(text)
    text = _EMAIL_RE.sub('[EMAIL]', text)
    text = _PHONE_RE.sub('[PHONE]', text)
    text = _URL_RE.sub('[URL]', text)
    text = _CREDIT_CARD_RE.sub('[CARD]', text)
    return text


def validate_for_external_call(data: Dict) -> bool:
    """
    Validate that a dict intended for an external API call contains no
    raw message/post text fields.

    Raises ValueError if a suspicious key is found.
    Returns True when the dict is considered safe.
    """
    blocked_keys = {
        'message', 'content', 'text', 'body', 'msg', 'raw_text',
        'post_content', 'message_content', 'chat_message',
    }
    found = blocked_keys.intersection(set(data.keys()))
    if found:
        raise ValueError(
            f"External API payload contains raw-text keys: {found}. "
            "Replace with metadata extracted by sanitizer.py."
        )
    return True


def sanitize_ai_prompt_fragment(fragment: str, max_length: int = 200) -> str:
    """
    Sanitize a short string fragment before embedding it in an AI prompt.

    Only use for non-sensitive data (e.g. style labels, tone names).
    Do NOT use this to sanitize actual user message content — use
    extract_message_metadata instead.
    """
    if not fragment:
        return ""

    # Strip control characters
    cleaned = ''.join(
        ch for ch in fragment
        if ord(ch) >= 32 or ch in '\n\t'
    )
    # Collapse whitespace
    cleaned = ' '.join(cleaned.split())
    # Enforce max length
    return cleaned[:max_length]


# ── Private helpers ────────────────────────────────────────────────────────────

def _truncate(text: str) -> str:
    if len(text) > _MAX_INPUT_LENGTH:
        logger.warning("Input truncated to %d chars for sanitization", _MAX_INPUT_LENGTH)
        return text[:_MAX_INPUT_LENGTH]
    return text


def _count_emoji(text: str) -> int:
    """Count emoji characters using Unicode ranges."""
    emoji_ranges = [
        (0x1F600, 0x1F64F),
        (0x1F300, 0x1F5FF),
        (0x1F680, 0x1F6FF),
        (0x1F700, 0x1F77F),
        (0x2600,  0x26FF),
        (0x2700,  0x27BF),
    ]
    count = 0
    for ch in text:
        cp = ord(ch)
        if any(lo <= cp <= hi for lo, hi in emoji_ranges):
            count += 1
    return count


def _empty_metadata() -> Dict:
    return {
        "word_count": 0,
        "char_count": 0,
        "has_question": False,
        "has_exclamation": False,
        "sentiment_label": "neutral",
        "has_conflict_signals": False,
        "has_romantic_signals": False,
        "emoji_count": 0,
        "contains_url": False,
        "contains_email": False,
    }
