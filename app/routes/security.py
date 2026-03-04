"""
app/routes/security.py
───────────────────────
Security-related endpoints

Endpoints
---------
GET  /security/check-url         Check a single URL for safety threats
POST /security/scan-content      Scan a block of text for URLs + scam patterns
GET  /security/url-warning-info  Explain what URL warnings mean to end-users
"""

from __future__ import annotations

import logging
from typing import List

from fastapi import APIRouter, Depends, Query

from app.auth import get_current_user
from app.models import ContentSecurityScanResult, URLCheckRequest, URLCheckResponse
from app.services.scam_detector import scam_detector
from app.services.url_safety import url_safety_checker

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/security", tags=["Security"])


# ── URL safety check ───────────────────────────────────────────────────────────

@router.get("/check-url", response_model=URLCheckResponse)
async def check_url(
    url: str = Query(..., min_length=3, max_length=2000, description="The URL to check"),
    current_user: dict = Depends(get_current_user),
):
    """
    Check a single URL for known threats (phishing, malware, scam).

    Uses a local blacklist + suspicious domain patterns. If `GOOGLE_SAFE_BROWSING_API_KEY`
    is configured, results are also verified against Google Safe Browsing.

    This endpoint is rate-limited by the general API rate limiter.
    """
    result = await url_safety_checker.check_url(url)

    logger.info(
        "URL check requested by user %s — safe=%s",
        str(current_user["_id"]),
        result.is_safe,
    )

    return URLCheckResponse(
        url=result.url,
        is_safe=result.is_safe,
        threat_type=result.threat_type,
        confidence=result.confidence,
        warning_message=result.warning_message,
    )


# ── Content security scan ──────────────────────────────────────────────────────

@router.post("/scan-content", response_model=ContentSecurityScanResult)
async def scan_content(
    body: URLCheckRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Scan a block of text for:
    * Embedded URLs (safety-checked against blacklist + Safe Browsing)
    * Scam / social-engineering patterns

    Returns a combined `ContentSecurityScanResult` with URL warnings and scam signals.
    """
    text = body.url  # Re-uses the URLCheckRequest model (the field holds raw text here)

    # URL scan
    url_scan = await url_safety_checker.scan_text(text)
    url_warnings = url_safety_checker.get_warnings(url_scan)

    # Scam detection
    scam_result = scam_detector.detect(text)

    return ContentSecurityScanResult(
        url_warnings=url_warnings,
        scam_detected=scam_result.is_scam,
        scam_confidence=scam_result.confidence,
        scam_types=scam_result.scam_types,
        warning_level=scam_result.warning_level,
    )


# ── Warning info ───────────────────────────────────────────────────────────────

@router.get("/url-warning-info")
async def url_warning_info():
    """
    Return human-readable explanations for each URL warning / threat type.
    Intended to power help text shown alongside URL warnings in the UI.
    """
    return {
        "threat_types": {
            "PHISHING": {
                "title": "Phishing Site",
                "description": (
                    "This website is designed to steal your login credentials, "
                    "personal information, or financial details by impersonating a trusted site."
                ),
                "advice": "Do not click the link or enter any personal information.",
            },
            "MALWARE": {
                "title": "Malware Distribution",
                "description": (
                    "This website is known to distribute malicious software that can "
                    "harm your device or steal your data."
                ),
                "advice": "Do not visit this link.",
            },
            "SCAM": {
                "title": "Known Scam Site",
                "description": (
                    "This website is associated with financial scams, fake giveaways, "
                    "or fraudulent investment schemes."
                ),
                "advice": "Do not provide any personal or financial information.",
            },
            "SOCIAL_ENGINEERING": {
                "title": "Social Engineering",
                "description": (
                    "This website uses deceptive tactics to manipulate you into "
                    "revealing sensitive information or taking harmful actions."
                ),
                "advice": "Be very cautious — verify the source through official channels.",
            },
            "SUSPICIOUS": {
                "title": "Suspicious Link",
                "description": (
                    "This URL has characteristics commonly associated with phishing or scam sites, "
                    "such as misspelled brand names or unusual domain formats."
                ),
                "advice": "Proceed with caution and verify the link before clicking.",
            },
        },
        "scam_types": {
            "financial_fraud": "Content promotes fake investments, cryptocurrency scams, or other financial fraud.",
            "phishing": "Content attempts to steal credentials or personal information.",
            "impersonation": "Content impersonates a trusted organisation (e.g. Microsoft, Apple, IRS).",
            "romance_scam": "Content shows signs of a romance scam.",
            "urgency_tactics": "Content uses pressure tactics to rush you into taking an action.",
        },
    }
