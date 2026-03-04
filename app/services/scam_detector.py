"""
app/services/scam_detector.py
──────────────────────────────
Social Engineering & Scam Pattern Detection Service

Features
--------
* Rule-based pattern matching for scam / social-engineering language
* Financial fraud heuristics (crypto scams, fake giveaways, investment fraud)
* Impersonation-of-authority detection (Microsoft, Apple, IRS, banks …)
* Romance scam indicators
* Urgency / pressure tactic detection
* Phishing / credential-harvesting language detection
* Confidence scoring + tiered warning levels

PRIVACY: All processing is local / in-memory.  No raw text is logged or
         transmitted to any external service.
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)


# ── Result type ───────────────────────────────────────────────────────────────

@dataclass
class ScamDetectionResult:
    """Result of a scam / social-engineering check."""

    is_scam: bool = False
    confidence: float = 0.0                  # 0.0 – 1.0
    scam_types: List[str] = field(default_factory=list)
    warning_level: str = "none"              # "none" | "low" | "medium" | "high" | "critical"
    warning_message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "is_scam": self.is_scam,
            "confidence": round(self.confidence, 2),
            "scam_types": self.scam_types,
            "warning_level": self.warning_level,
            "warning_message": self.warning_message,
        }


# ── Pattern sets ──────────────────────────────────────────────────────────────

_URGENCY_PATTERNS: List[str] = [
    r"\b(act\s+now|limited\s+time|urgent(ly)?|immediate(ly)?|hurry|don'?t\s+wait|last\s+chance)\b",
    r"\b(expire[sd]?\s+(in|soon|today)|offer\s+ends?|deadline\s+today)\b",
    r"\b(only\s+\d+\s+(spots?|seats?|left|remaining|available))\b",
    r"\b(respond\s+within\s+\d+\s+(hours?|minutes?|days?))\b",
    r"\b(your\s+account\s+(will\s+be\s+)?(suspended|closed|terminated|deactivated|deleted))\b",
    r"\b(verify\s+(your\s+)?(account|identity|email)\s+(now|immediately|urgently|today))\b",
    r"\b(this\s+(offer|deal|opportunity)\s+(won'?t|will\s+not)\s+(last|be\s+available))\b",
]

_FINANCIAL_FRAUD_PATTERNS: List[str] = [
    # Crypto scams
    r"\b(send\s+\d+\s*(bitcoin|btc|eth|ethereum|usdt|crypto)\s+(and\s+)?(get|receive|earn|double)\s+\d+x?)\b",
    r"\b(double|triple|10x|100x)\s+(your\s+)?(bitcoin|btc|eth|money|investment)\b",
    r"\b(free\s+(bitcoin|btc|eth|ethereum|crypto|nft|usdt))\b",
    r"\b(crypto\s+(giveaway|airdrop|bonus|reward|doubler))\b",
    r"\b(elon\s+musk|tesla|spacex)\s+(is\s+giving|giveaway|crypto|bitcoin)\b",
    r"\b(bitcoin\s+generator|btc\s+hack|crypto\s+mining\s+profit)\b",
    r"\b(guaranteed\s+(returns?|profits?|earnings?|income|yield))\b",
    r"\b(invest\s+\$?\d[\d,]*\s*(and\s+)?(earn|make|get|receive)\s+\$?\d[\d,]*)\b",
    r"\b(passive\s+income\s+(of\s+)?\$?\d[\d,]*\s*(per|a)\s+(day|week|month))\b",
    # Fake giveaways
    r"\b(you\s+(have\s+)?won|congratulations[,!]?\s+(you|winner))\b",
    r"\b(claim\s+your\s+(prize|reward|gift|winning|payout))\b",
    r"\b(giveaway\s+winner\s+selected)\b",
    r"\b(your\s+(gift\s+card|amazon\s+voucher|cash\s+prize)\s+is\s+(waiting|ready))\b",
    # Money transfer requests
    r"\b(send\s+me\s+(money|funds|cash))\b",
    r"\b(wire\s+transfer\s+to|western\s+union|moneygram)\b",
    r"\b(gift\s+card\s+(number|pin|code))\b",
    r"\b(pay\s+(processing|shipping|handling|insurance|customs)\s+fee)\b",
    r"\b(cashapp\s*\$\w+)\b",
    # Pyramid / MLM
    r"\b(be\s+your\s+own\s+boss|replace\s+your\s+(9.to.5|salary|income)|financial\s+freedom\s+in\s+\d+)\b",
]

_PHISHING_PATTERNS: List[str] = [
    # Credential harvesting
    r"\b(enter\s+your\s+(password|login|credentials|bank\s+details|card\s+number|pin))\b",
    r"\b(confirm\s+your\s+(account|identity|details|information|password))\b",
    r"\b(your\s+(password|account)\s+(has\s+been\s+)?(compromised|hacked|breached))\b",
    r"\b(update\s+your\s+(payment|billing|credit\s+card|bank)\s+(info|information|details))\b",
    r"\b(verify\s+your\s+(payment|credit\s+card|bank\s+account|billing))\b",
    r"\b(click\s+(the\s+)?(link|button)\s+(below|here)\s+to\s+(verify|confirm|update|secure|unlock))\b",
    r"\b(your\s+(apple|google|amazon|paypal|bank|microsoft)\s+account\s+(is|has\s+been)\s+(locked|suspended|compromised|hacked))\b",
    # Sextortion / blackmail
    r"\b(i\s+(found|have|saw)\s+your\s+(nudes?|intimate\s+photos?|explicit\s+content)\s+online)\b",
    r"\b(i\s+(have\s+)?(hacked|accessed|compromised)\s+your\s+(device|computer|phone|webcam|camera))\b",
    r"\b(pay\s+(bitcoin|btc|crypto)\s+(or|and)\s+i\s+will\s+(send|share|post|release))\b",
    r"\b(sextortion|blackmail)\b",
    # Generic click-bait phishing
    r"\b(tap\s+here|click\s+here|follow\s+this\s+link)\s+to\s+(claim|verify|confirm|unlock|secure)\b",
]

_IMPERSONATION_PATTERNS: List[str] = [
    r"\b(i\s+am\s+(from\s+)?(microsoft|apple|google|amazon|paypal|irs|fbi|interpol|homeland\s+security))\b",
    r"\b(this\s+is\s+(microsoft|apple|google|amazon|paypal)\s+(support|security|help\s+desk|team))\b",
    r"\b(official\s+(microsoft|apple|google|amazon|paypal)\s+(team|support|representative|agent))\b",
    r"\b(calling\s+from\s+(the\s+)?(government|irs|social\s+security|medicare|bank|police))\b",
    r"\b(your\s+social\s+security\s+(number\s+)?(has\s+been|is)\s+(suspended|compromised|flagged))\b",
    r"\b(technical\s+support\s+(team\s+)?(detected|found|noticed|identified)\s+(a\s+)?(virus|malware|threat))\b",
    r"\b(your\s+(computer|device|phone)\s+(has\s+been\s+)?(infected|hacked|compromised)\s+(by|with))\b",
]

_ROMANCE_SCAM_PATTERNS: List[str] = [
    r"\b(i\s+(fell|am)\s+(in\s+love|falling\s+in\s+love)\s+with\s+you\s+already)\b",
    r"\b(send\s+me\s+(money|funds|gift\s+card)\s+(so|to)\s+(i\s+can|we\s+can|we\s+could))\b",
    r"\b(i\s+am\s+(a\s+)?(soldier|military|doctor|engineer|nurse|pilot)\s+(deployed|stationed|working)\s+(in|overseas|abroad))\b",
    r"\b(i\s+am\s+(stuck|stranded)\s+(in|at)\s+\w+\s+and\s+(need|require)\s+money)\b",
    r"\b(my\s+(child|son|daughter|mother|father|family\s+member)\s+is\s+sick\s+and\s+i\s+need\s+money)\b",
    r"\b(as\s+soon\s+as\s+i\s+(get|receive)\s+the\s+money\s+i\s+will\s+(come|fly|visit))\b",
]


# ── Detector ──────────────────────────────────────────────────────────────────

class ScamDetector:
    """
    Local, rule-based social-engineering and scam detector.

    Usage
    -----
    detector = ScamDetector()
    result = detector.detect("You've won! Claim your prize now at bit.ly/xyz")
    if result.warning_level in ("high", "critical"):
        # surface warning to user
    """

    def __init__(self):
        self._urgency_re = [re.compile(p, re.IGNORECASE) for p in _URGENCY_PATTERNS]
        self._financial_re = [re.compile(p, re.IGNORECASE) for p in _FINANCIAL_FRAUD_PATTERNS]
        self._phishing_re = [re.compile(p, re.IGNORECASE) for p in _PHISHING_PATTERNS]
        self._impersonation_re = [re.compile(p, re.IGNORECASE) for p in _IMPERSONATION_PATTERNS]
        self._romance_re = [re.compile(p, re.IGNORECASE) for p in _ROMANCE_SCAM_PATTERNS]

    def detect(self, text: str) -> ScamDetectionResult:
        """
        Run all scam-detection checks on *text*.

        PRIVACY: *text* is processed in-memory only.  No logging of raw content.
        """
        if not text or not text.strip():
            return ScamDetectionResult()

        scam_types: List[str] = []
        confidence = 0.0

        # ── Urgency tactics ───────────────────────────────────────────────────
        urgency_hits = sum(1 for p in self._urgency_re if p.search(text))
        if urgency_hits >= 2:
            scam_types.append("urgency_tactics")
            confidence = max(confidence, min(0.40 + urgency_hits * 0.08, 0.65))

        # ── Financial fraud ───────────────────────────────────────────────────
        financial_hits = sum(1 for p in self._financial_re if p.search(text))
        if financial_hits >= 1:
            scam_types.append("financial_fraud")
            confidence = max(confidence, min(0.70 + financial_hits * 0.05, 0.92))

        # ── Phishing / credential harvesting ─────────────────────────────────
        phishing_hits = sum(1 for p in self._phishing_re if p.search(text))
        if phishing_hits >= 1:
            scam_types.append("phishing")
            confidence = max(confidence, 0.80)

        # ── Impersonation ─────────────────────────────────────────────────────
        impersonation_hits = sum(1 for p in self._impersonation_re if p.search(text))
        if impersonation_hits >= 1:
            scam_types.append("impersonation")
            confidence = max(confidence, 0.85)

        # ── Romance scam ──────────────────────────────────────────────────────
        romance_hits = sum(1 for p in self._romance_re if p.search(text))
        if romance_hits >= 1:
            scam_types.append("romance_scam")
            confidence = max(confidence, 0.70)

        # Combined urgency + financial/phishing → higher overall confidence
        if "urgency_tactics" in scam_types and (
            "financial_fraud" in scam_types or "phishing" in scam_types
        ):
            confidence = min(confidence + 0.15, 0.99)

        confidence = min(round(confidence, 2), 0.99)
        is_scam = bool(scam_types) and confidence >= 0.40

        warning_level = self._warning_level(confidence, scam_types)
        warning_message = self._warning_message(scam_types) if is_scam else None

        return ScamDetectionResult(
            is_scam=is_scam,
            confidence=confidence,
            scam_types=scam_types,
            warning_level=warning_level,
            warning_message=warning_message,
        )

    # ── Private helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _warning_level(confidence: float, scam_types: List[str]) -> str:
        if not scam_types:
            return "none"
        if "impersonation" in scam_types or "phishing" in scam_types:
            return "critical"
        if "financial_fraud" in scam_types:
            return "high"
        if confidence >= 0.65:
            return "high"
        if confidence >= 0.50:
            return "medium"
        return "low"

    @staticmethod
    def _warning_message(scam_types: List[str]) -> str:
        _MESSAGES = {
            "phishing": (
                "This content may be attempting to steal your credentials or personal information. "
                "Do not click any links or provide personal details."
            ),
            "impersonation": (
                "This content appears to impersonate a trusted organisation. "
                "Legitimate companies will never ask for passwords or payment via social media."
            ),
            "financial_fraud": (
                "This content contains patterns associated with financial scams. "
                "Be very cautious of any investment offers or requests for money."
            ),
            "romance_scam": (
                "This content shows signs commonly associated with romance scams. "
                "Never send money to someone you have not met in person."
            ),
            "urgency_tactics": (
                "This content uses pressure tactics often found in scam messages. "
                "Take time to verify before taking any action."
            ),
        }
        for key in ("phishing", "impersonation", "financial_fraud", "romance_scam", "urgency_tactics"):
            if key in scam_types:
                return _MESSAGES[key]
        return "This content may contain scam or social-engineering tactics. Proceed with caution."


# ── Singleton ─────────────────────────────────────────────────────────────────

scam_detector = ScamDetector()
