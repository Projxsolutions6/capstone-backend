"""
app/services/moderation.py
──────────────────────────
Local, rule-based content moderation — no external API calls.

Features
--------
* Profanity filtering using a configurable word list
* Hate-speech signal detection using regex patterns
* Spam / unsolicited-link detection
* Severity scoring (0.0 – 1.0)
* All processing is synchronous and on-device

PRIVACY: This module processes raw text locally.  It does NOT log, store,
or transmit the text to any external service.  Callers should rely on the
returned ModerationResult and dispose of raw text promptly.
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)


# ── Data classes ───────────────────────────────────────────────────────────────

@dataclass
class ModerationResult:
    """Result of local moderation analysis."""

    is_flagged: bool = False
    severity: float = 0.0               # 0.0 (clean) → 1.0 (severely harmful)
    categories: List[str] = field(default_factory=list)
    action: str = "allow"               # "allow" | "warn" | "block"
    reason: Optional[str] = None        # Human-readable reason (no raw text)
    has_url_warning: bool = False       # True if content contains potentially unsafe URLs
    scam_detected: bool = False         # True if scam/social-engineering patterns found
    scam_types: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "is_flagged": self.is_flagged,
            "severity": round(self.severity, 2),
            "categories": self.categories,
            "action": self.action,
            "reason": self.reason,
            "has_url_warning": self.has_url_warning,
            "scam_detected": self.scam_detected,
            "scam_types": self.scam_types,
        }


# ── Word lists ─────────────────────────────────────────────────────────────────
# These are conservative / broadly recognised terms.
# Extend as needed; keep the list in a separate config file for easy updates.

_PROFANITY_WORDS: frozenset = frozenset([
    # Explicit slurs and strong profanity — deliberately abbreviated here.
    # In production, load from a curated word-list file.
    'fuck', 'shit', 'bitch', 'asshole', 'bastard', 'cunt', 'damn',
    'piss', 'cock', 'dick', 'pussy', 'faggot', 'nigger', 'nigga',
    'whore', 'slut', 'motherfucker',
])

_HATE_SPEECH_PATTERNS: List[str] = [
    r'\bkill\s+all\s+\w+',
    r'\b(hate|destroy|eliminate)\s+(jews|muslims|christians|gays|blacks|whites)\b',
    r'\b(go\s+back\s+to\s+your\s+country)\b',
    r'\b(racial|ethnic)\s+cleansing\b',
    r'\b(inferior|subhuman)\s+(race|people|group)\b',
]

_THREAT_PATTERNS: List[str] = [
    r'\b(i\s+will\s+kill|gonna\s+kill|want\s+to\s+kill)\s+(you|him|her|them)\b',
    r'\b(i\s+know\s+where\s+you\s+live)\b',
    r'\b(watch\s+your\s+back)\b',
    r'\b(you\s+are\s+dead|you\'re\s+dead)\b',
]

_SPAM_PATTERNS: List[str] = [
    r'(https?://\S+\s*){3,}',             # 3+ URLs in a message
    r'(\$\s*\d+[,.]?\d*\s*(USD|€|£)){2,}',  # Multiple currency references
    r'\b(click\s+here|free\s+money|earn\s+fast|make\s+\$\d+)\b',
    r'\b(WhatsApp|Telegram)\s*:\s*\+?\d{7,}',
    r'(?i)\b(onlyfans|cashapp|venmo)\s*\.?\s*com\b',
]

_SELF_HARM_PATTERNS: List[str] = [
    r'\b(want\s+to\s+die|kill\s+myself|end\s+my\s+life)\b',
    r'\b(suicid(e|al)|self.harm|cut\s+myself)\b',
]

# ── Scam / fraud indicator patterns (for enhanced moderation) ────────────────
_SCAM_INDICATOR_PATTERNS: List[str] = [
    r'\b(send\s+(me\s+)?(money|bitcoin|btc|eth|gift\s+card))\b',
    r'\b(you\s+(have\s+)?won|claim\s+your\s+prize)\b',
    r'\b(free\s+(bitcoin|btc|eth|crypto|nft|money))\b',
    r'\b(crypto\s+(giveaway|doubler|airdrop))\b',
    r'\b(guaranteed\s+(profit|return|income|yield))\b',
    r'\b(your\s+account\s+(has\s+been\s+)?(hacked|compromised|suspended))\b',
    r'\b(verify\s+your\s+(account|identity)\s+(now|immediately))\b',
    r'\b(western\s+union|moneygram|wire\s+transfer\s+to)\b',
]

# ── Phishing indicator patterns ───────────────────────────────────────────────
_PHISHING_INDICATOR_PATTERNS: List[str] = [
    r'\b(enter\s+your\s+(password|credentials|bank\s+details))\b',
    r'\b(your\s+(password|card)\s+(has\s+been\s+)?(compromised|leaked))\b',
    r'\b(click\s+(the\s+)?(link|button)\s+(below|here)\s+to\s+(verify|confirm|unlock))\b',
    r'\b(i\s+(have\s+)?(hacked|accessed)\s+your\s+(device|camera|webcam))\b',
    r'\b(pay\s+(bitcoin|crypto)\s+(or|and)\s+i\s+will\s+(post|share|release))\b',
]


# ── Moderator ─────────────────────────────────────────────────────────────────

class ContentModerator:
    """
    Local rule-based content moderator.

    Usage
    -----
    moderator = ContentModerator()
    result = moderator.moderate("some user text")
    if result.action == "block":
        raise HTTPException(400, "Content violates community guidelines")
    """

    def __init__(self):
        self._hate_speech_re = [re.compile(p, re.IGNORECASE) for p in _HATE_SPEECH_PATTERNS]
        self._threat_re = [re.compile(p, re.IGNORECASE) for p in _THREAT_PATTERNS]
        self._spam_re = [re.compile(p, re.IGNORECASE) for p in _SPAM_PATTERNS]
        self._self_harm_re = [re.compile(p, re.IGNORECASE) for p in _SELF_HARM_PATTERNS]
        self._scam_re = [re.compile(p, re.IGNORECASE) for p in _SCAM_INDICATOR_PATTERNS]
        self._phishing_re = [re.compile(p, re.IGNORECASE) for p in _PHISHING_INDICATOR_PATTERNS]

    def moderate(self, text: str) -> ModerationResult:
        """
        Run all moderation checks on `text`.

        PRIVACY: `text` is processed in-memory only.  No logging of raw
        content; only category flags and severity score are returned.
        """
        if not text or not text.strip():
            return ModerationResult(is_flagged=False, severity=0.0, action="allow")

        text_lower = text.lower()
        words = set(re.findall(r'\b\w+\b', text_lower))

        categories: List[str] = []
        severity = 0.0

        # ── 1. Profanity ──────────────────────────────────────────────────────
        profanity_hits = words.intersection(_PROFANITY_WORDS)
        if profanity_hits:
            categories.append("profanity")
            # Mild profanity: 0.2 per hit, capped at 0.5
            severity = max(severity, min(0.2 * len(profanity_hits), 0.5))

        # ── 2. Hate speech ────────────────────────────────────────────────────
        if any(p.search(text) for p in self._hate_speech_re):
            categories.append("hate_speech")
            severity = max(severity, 0.9)

        # ── 3. Threats ────────────────────────────────────────────────────────
        if any(p.search(text) for p in self._threat_re):
            categories.append("threat")
            severity = max(severity, 0.95)

        # ── 4. Self-harm ──────────────────────────────────────────────────────
        if any(p.search(text) for p in self._self_harm_re):
            categories.append("self_harm")
            # Flag for support resources but don't block
            severity = max(severity, 0.6)

        # ── 5. Spam ───────────────────────────────────────────────────────────
        if any(p.search(text) for p in self._spam_re):
            categories.append("spam")
            severity = max(severity, 0.7)

        # ── 6. Scam indicators ────────────────────────────────────────────────
        scam_hits = sum(1 for p in self._scam_re if p.search(text))
        scam_detected = scam_hits >= 1
        if scam_detected:
            categories.append("scam")
            severity = max(severity, min(0.60 + scam_hits * 0.05, 0.85))

        # ── 7. Phishing indicators ────────────────────────────────────────────
        phishing_hits = sum(1 for p in self._phishing_re if p.search(text))
        phishing_detected = phishing_hits >= 1
        if phishing_detected:
            categories.append("phishing")
            severity = max(severity, 0.90)

        # ── Determine action ──────────────────────────────────────────────────
        is_flagged = bool(categories)
        action, reason = self._decide_action(severity, categories)

        # ── URL warning (synchronous flag — full async scan done in route) ────
        has_url_warning = bool(re.search(r'https?://\S+|\b\w+\.\w{2,}/', text))

        # Collect scam_types for caller convenience
        scam_types = []
        if scam_detected:
            scam_types.append("scam")
        if phishing_detected:
            scam_types.append("phishing")

        return ModerationResult(
            is_flagged=is_flagged,
            severity=round(severity, 2),
            categories=categories,
            action=action,
            reason=reason,
            has_url_warning=has_url_warning,
            scam_detected=scam_detected or phishing_detected,
            scam_types=scam_types,
        )

    def is_safe(self, text: str) -> bool:
        """Convenience method — returns True only when action is 'allow'."""
        return self.moderate(text).action == "allow"

    def check_profanity_only(self, text: str) -> bool:
        """Return True if any profanity is detected (no other checks)."""
        words = set(re.findall(r'\b\w+\b', text.lower()))
        return bool(words.intersection(_PROFANITY_WORDS))

    # ── Private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _decide_action(severity: float, categories: List[str]) -> tuple[str, Optional[str]]:
        if "hate_speech" in categories or "threat" in categories:
            return "block", "Content violates community safety guidelines"
        if "phishing" in categories:
            return "block", "Content contains phishing indicators and has been blocked"
        if "spam" in categories:
            return "block", "Spam content detected"
        if "scam" in categories and severity >= 0.80:
            return "block", "Content contains scam indicators and has been blocked"
        if severity >= 0.7:
            return "block", "Content violates community guidelines"
        if "scam" in categories:
            return "warn", "Content may contain scam or fraud indicators — please verify before sharing"
        if severity >= 0.3:
            return "warn", "Content may not meet community standards"
        if categories:
            return "warn", "Mild content advisory"
        return "allow", None


# ── Singleton ─────────────────────────────────────────────────────────────────

content_moderator = ContentModerator()
