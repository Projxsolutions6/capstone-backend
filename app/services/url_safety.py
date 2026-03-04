"""
app/services/url_safety.py
──────────────────────────
URL Safety Validation Service

Features
--------
* Local blacklist checks for known malicious domains
* Suspicious domain pattern matching (regex)
* Google Safe Browsing API integration (optional — requires GOOGLE_SAFE_BROWSING_API_KEY)
* URL extraction from arbitrary text
* Simple in-memory result cache (1-hour TTL)
* Fully async — safe to call from FastAPI route handlers

PRIVACY: URLs are checked against local patterns without storing raw content.
External API calls (Safe Browsing) only send the URL string, not surrounding text.
"""

from __future__ import annotations

import re
import hashlib
import logging
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx

logger = logging.getLogger(__name__)


# ── Result type ───────────────────────────────────────────────────────────────

@dataclass
class URLSafetyResult:
    """Result of a URL safety check."""

    url: str
    is_safe: bool
    threat_type: Optional[str] = None        # "MALWARE" | "PHISHING" | "SOCIAL_ENGINEERING" | "SCAM" | "SUSPICIOUS"
    confidence: float = 1.0                  # 0.0 – 1.0
    warning_message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "is_safe": self.is_safe,
            "threat_type": self.threat_type,
            "confidence": round(self.confidence, 2),
            "warning_message": self.warning_message,
        }


# ── Static blacklist ──────────────────────────────────────────────────────────
# Maps exact domain → threat type.  Keep updated; in production load from DB or file.

_BLACKLISTED_DOMAINS: Dict[str, str] = {
    # PayPal phishing
    "paypa1.com": "PHISHING",
    "paypall.com": "PHISHING",
    "paypa1.net": "PHISHING",
    "paypal-secure-login.com": "PHISHING",
    # Apple phishing
    "appleid-security.com": "PHISHING",
    "apple-id-verify.com": "PHISHING",
    "secure-apple.com": "PHISHING",
    "appleid-unlock.com": "PHISHING",
    # Google phishing
    "accounts-google.com": "PHISHING",
    "google-security-alert.com": "PHISHING",
    "google-login-secure.com": "PHISHING",
    # Amazon phishing
    "amazon-security.net": "PHISHING",
    "amazon-verify.com": "PHISHING",
    "amazon-account-update.com": "PHISHING",
    # Microsoft phishing
    "microsoft-security.net": "PHISHING",
    "microsoft-verify.com": "PHISHING",
    "microsoftsupport-alert.com": "PHISHING",
    # Banking phishing
    "bank0famerica.com": "PHISHING",
    "bankofamerica-verify.com": "PHISHING",
    "wellsfargo-secure.com": "PHISHING",
    "chase-bank-secure.com": "PHISHING",
    # Government impersonation
    "irs-refund.com": "PHISHING",
    "irs-gov.net": "PHISHING",
    "irs-gov.org": "PHISHING",
    "socialsecurity-gov.com": "PHISHING",
    # COVID/stimulus scams
    "covid-relief-fund.com": "SCAM",
    "stimulus-check.net": "SCAM",
    "covid-payment.com": "SCAM",
    # Cryptocurrency scams
    "freecrypto.net": "SCAM",
    "bitcoin-giveaway.com": "SCAM",
    "elon-musk-crypto.com": "SCAM",
    "crypto-doubler.com": "SCAM",
    "btc-giveaway.net": "SCAM",
    "eth-giveaway.com": "SCAM",
    "free-nft.net": "SCAM",
    "crypto-airdrop.net": "SCAM",
    "cryptogiveaway.org": "SCAM",
    # Malware
    "onlyfans-leaks.net": "MALWARE",
    "free-robux-generator.com": "MALWARE",
    "v-bucks-free.com": "MALWARE",
}


# ── Suspicious domain patterns ────────────────────────────────────────────────
# Applied via regex to the extracted domain.

_SUSPICIOUS_DOMAIN_PATTERNS: List[str] = [
    r"paypa[l1][-.]",                          # PayPal lookalikes
    r"app[l1]e[-.]id[-.]",                     # Apple ID lookalikes
    r"g[o0]{2}g[l1]e[-.]security",             # Google security lookalikes
    r"amaz[o0]n[-.](?!com\b)",                 # Amazon lookalikes (not amazon.com)
    r"micr[o0]s[o0]ft[-.]security",            # Microsoft security lookalikes
    r"irs[-.](?!gov\b)",                        # IRS lookalikes (not irs.gov)
    r"verify[-.].*\.(?:net|org|info|biz|cc)\b", # Suspicious verify sites
    r"secure[-.].*\.(?:net|org|info|biz|cc)\b", # Suspicious secure sites
    r"login[-.].*\.(?:net|org|info|biz|cc)\b",  # Suspicious login sites
    r"account[-.].*\.(?:net|org|info|biz|cc)\b",# Suspicious account sites
    r"support[-.].*\.(?:net|info|biz|cc)\b",    # Suspicious support sites
    r"update[-.].*\.(?:net|info|biz|cc)\b",     # Suspicious update sites
    r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}",     # Raw IPv4 addresses
    r"[a-z0-9-]+-[a-z]+-[a-z]+-[a-z0-9-]+\.(?:tk|ml|ga|cf|gq)\b",  # Free TLD abuse
]


# ── URL extraction regex ───────────────────────────────────────────────────────

_URL_RE = re.compile(
    r"https?://(?:[-\w.]|(?:%[\da-fA-F]{2}))+(?:/[^\s]*)?"
    r"|(?:[-\w]+\.)+(?:com|org|net|edu|gov|io|co|uk|de|fr|jp|au|ca|info|biz|me|tv|cc|app)(?:/[^\s]*)?",
    re.IGNORECASE,
)


# ── In-memory cache ───────────────────────────────────────────────────────────

_CACHE: Dict[str, Tuple[URLSafetyResult, float]] = {}
_CACHE_TTL = 3600  # seconds


# ── Main service class ────────────────────────────────────────────────────────

class URLSafetyChecker:
    """Check URLs for known threats using local patterns and optionally Google Safe Browsing."""

    def __init__(self):
        self._suspicious_re = [re.compile(p, re.IGNORECASE) for p in _SUSPICIOUS_DOMAIN_PATTERNS]
        # Lazy import to avoid circular dependency at module load time
        self._api_key: Optional[str] = None
        self._api_key_loaded = False

    def _load_api_key(self) -> Optional[str]:
        if not self._api_key_loaded:
            try:
                from app.config import settings
                self._api_key = getattr(settings, "GOOGLE_SAFE_BROWSING_API_KEY", None)
            except Exception:
                self._api_key = None
            self._api_key_loaded = True
        return self._api_key

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def extract_urls(text: str) -> List[str]:
        """Extract all URLs from a text string."""
        return _URL_RE.findall(text)

    @staticmethod
    def _normalize(url: str) -> str:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        return url.lower().strip()

    @staticmethod
    def _get_domain(url: str) -> str:
        try:
            parsed = urlparse(URLSafetyChecker._normalize(url))
            domain = parsed.netloc.lower()
            if domain.startswith("www."):
                domain = domain[4:]
            return domain
        except Exception:
            return url.lower()

    # ── Cache helpers ─────────────────────────────────────────────────────────

    @staticmethod
    def _cache_key(url: str) -> str:
        return hashlib.md5(url.lower().encode()).hexdigest()

    @staticmethod
    def _get_cached(url: str) -> Optional[URLSafetyResult]:
        key = URLSafetyChecker._cache_key(url)
        entry = _CACHE.get(key)
        if entry:
            result, ts = entry
            if time.time() - ts < _CACHE_TTL:
                return result
            del _CACHE[key]
        return None

    @staticmethod
    def _set_cache(url: str, result: URLSafetyResult) -> None:
        key = URLSafetyChecker._cache_key(url)
        _CACHE[key] = (result, time.time())

    # ── Local checks ──────────────────────────────────────────────────────────

    def check_local(self, url: str) -> URLSafetyResult:
        """Check URL against local blacklist and suspicious-domain patterns."""
        cached = self._get_cached(url)
        if cached:
            return cached

        domain = self._get_domain(url)

        # Blacklist
        if domain in _BLACKLISTED_DOMAINS:
            threat = _BLACKLISTED_DOMAINS[domain]
            result = URLSafetyResult(
                url=url,
                is_safe=False,
                threat_type=threat,
                confidence=0.99,
                warning_message=f"This URL is on the known-{threat.lower()} list and may be harmful.",
            )
            self._set_cache(url, result)
            return result

        # Suspicious patterns
        for pattern in self._suspicious_re:
            if pattern.search(domain):
                result = URLSafetyResult(
                    url=url,
                    is_safe=False,
                    threat_type="SUSPICIOUS",
                    confidence=0.80,
                    warning_message="This URL has characteristics commonly associated with phishing or scam sites.",
                )
                self._set_cache(url, result)
                return result

        result = URLSafetyResult(url=url, is_safe=True, confidence=0.70)
        self._set_cache(url, result)
        return result

    # ── Google Safe Browsing ──────────────────────────────────────────────────

    async def _check_safe_browsing(self, url: str) -> Optional[URLSafetyResult]:
        """Query Google Safe Browsing v4 API. Returns None if unavailable."""
        api_key = self._load_api_key()
        if not api_key:
            return None

        try:
            normalized = self._normalize(url)
            payload = {
                "client": {"clientId": "safepath-social", "clientVersion": "1.0"},
                "threatInfo": {
                    "threatTypes": [
                        "MALWARE",
                        "SOCIAL_ENGINEERING",
                        "UNWANTED_SOFTWARE",
                        "POTENTIALLY_HARMFUL_APPLICATION",
                    ],
                    "platformTypes": ["ANY_PLATFORM"],
                    "threatEntryTypes": ["URL"],
                    "threatEntries": [{"url": normalized}],
                },
            }
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    f"https://safebrowsing.googleapis.com/v4/threatMatches:find?key={api_key}",
                    json=payload,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("matches"):
                        threat_type = data["matches"][0].get("threatType", "UNKNOWN")
                        return URLSafetyResult(
                            url=url,
                            is_safe=False,
                            threat_type=threat_type,
                            confidence=0.99,
                            warning_message=(
                                f"Google Safe Browsing flagged this URL as "
                                f"{threat_type.lower().replace('_', ' ')}."
                            ),
                        )
                    return URLSafetyResult(url=url, is_safe=True, confidence=0.95)
        except Exception as exc:
            logger.warning("Safe Browsing API error (url truncated): %s", exc)
        return None

    # ── Public API ────────────────────────────────────────────────────────────

    async def check_url(self, url: str) -> URLSafetyResult:
        """
        Full URL safety check: local blacklist first, then Google Safe Browsing if configured.
        Falls back gracefully when the external API is unavailable.
        """
        local = self.check_local(url)
        if not local.is_safe:
            return local

        api_result = await self._check_safe_browsing(url)
        if api_result is not None:
            self._set_cache(url, api_result)
            return api_result

        return local

    async def scan_text(self, text: str) -> List[URLSafetyResult]:
        """Extract every URL from *text* and run a safety check on each unique one."""
        urls = self.extract_urls(text)
        results: List[URLSafetyResult] = []
        seen: set = set()
        for url in urls:
            key = url.lower()
            if key not in seen:
                seen.add(key)
                results.append(await self.check_url(url))
        return results

    @staticmethod
    def has_unsafe_urls(scan_results: List[URLSafetyResult]) -> bool:
        return any(not r.is_safe for r in scan_results)

    @staticmethod
    def get_warnings(scan_results: List[URLSafetyResult]) -> List[dict]:
        """Return warning dicts for every unsafe URL in *scan_results*."""
        return [r.to_dict() for r in scan_results if not r.is_safe]


# ── Singleton ─────────────────────────────────────────────────────────────────

url_safety_checker = URLSafetyChecker()
