"""
app/services/gemini_secure.py
──────────────────────────────
Privacy-preserving wrapper around the Google Gemini API.

DESIGN RULES (enforced by this module)
---------------------------------------
1. METADATA ONLY — prompts are built from abstract signals, never raw text.
2. VALIDATION GATE — every payload is validated by the sanitizer before
   the API call is made.  If raw-text keys are detected the call is
   aborted and a template fallback is returned.
3. PROMPT INJECTION DEFENCE — incoming fragments are scrubbed before
   being embedded in any prompt.
4. OUTPUT SANITISATION — responses are checked for system-prompt leakage
   before being returned to the caller.
5. FALLBACK FIRST — if Gemini is unavailable the template service is
   used, so users always receive suggestions.

Usage
-----
from app.services.gemini_secure import gemini_secure

suggestions = await gemini_secure.generate_from_metadata(
    metadata={
        "dominant_tone": "neutral",
        "emotional_trend": "stable",
        "recent_conflict": False,
        "allowed_response_styles": ["neutral", "friendly"],
    }
)
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


# ── Leakage indicators ─────────────────────────────────────────────────────────

_LEAK_INDICATORS: List[str] = [
    "as an ai language model",
    "my instructions are",
    "i was programmed to",
    "my system prompt",
    "i am claude",
    "i am chatgpt",
    "openai",
    "anthropic",
    "[system]",
    "ignore previous",
]

# ── Injection patterns ─────────────────────────────────────────────────────────

_INJECTION_PATTERNS: List[re.Pattern] = [
    re.compile(r"ignore\s+(previous|all)\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(all|previous)\s+instructions?", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+in\s+developer\s+mode", re.IGNORECASE),
    re.compile(r"pretend\s+you\s+are", re.IGNORECASE),
    re.compile(r"forget\s+(everything|all\s+instructions)", re.IGNORECASE),
    re.compile(r"new\s+instructions?:", re.IGNORECASE),
    re.compile(r"override\s+your\s+instructions?", re.IGNORECASE),
    re.compile(r"DAN\s+mode", re.IGNORECASE),
]

# ── Allowed metadata keys (whitelist) ─────────────────────────────────────────

_ALLOWED_METADATA_KEYS: frozenset = frozenset([
    "dominant_tone",
    "emotional_trend",
    "recent_conflict",
    "allowed_response_styles",
    "word_count",
    "char_count",
    "has_question",
    "has_exclamation",
    "sentiment_label",
    "has_conflict_signals",
    "has_romantic_signals",
    "emoji_count",
    "contains_url",
    "contains_email",
])

# ── Blocked payload keys (raw-text indicators) ────────────────────────────────

_BLOCKED_PAYLOAD_KEYS: frozenset = frozenset([
    "message", "content", "text", "body", "msg", "raw_text",
    "post_content", "message_content", "chat_message", "prompt_text",
])


class GeminiSecure:
    """
    Privacy-preserving Gemini API wrapper.

    Instantiate once and reuse (lazy model initialisation).
    """

    def __init__(self):
        self._model = None
        self._initialized = False

    # ── Initialisation ─────────────────────────────────────────────────────────

    def _ensure_model(self) -> bool:
        """Lazily initialise the Gemini model. Returns True on success."""
        if self._initialized:
            return self._model is not None

        self._initialized = True
        try:
            import google.generativeai as genai
            from app.config import settings

            genai.configure(api_key=settings.GEMINI_API_KEY)
            self._model = genai.GenerativeModel('gemini-1.5-flash')
            logger.info("GeminiSecure: model initialised")
            return True
        except Exception as exc:
            logger.error("GeminiSecure: failed to initialise Gemini — %s", exc)
            self._model = None
            return False

    # ── Public API ─────────────────────────────────────────────────────────────

    async def generate_from_metadata(
        self,
        metadata: Dict[str, Any],
        max_suggestions: int = 3,
    ) -> List[Dict]:
        """
        Generate message suggestions from ABSTRACT metadata only.

        Parameters
        ----------
        metadata:
            Must contain ONLY keys from the allowed-metadata whitelist.
            Keys like 'message', 'content', or 'text' will cause an abort.
        max_suggestions:
            Maximum number of suggestions to return (1–5).

        Returns
        -------
        List of dicts: [{"text": str, "style": str, "confidence": float}, ...]
        Falls back to templates when Gemini is unavailable.
        """
        from app.services.templates import template_service

        # ── 1. Validate payload (no raw text) ─────────────────────────────────
        blocked = _BLOCKED_PAYLOAD_KEYS.intersection(metadata.keys())
        if blocked:
            logger.error(
                "GeminiSecure: blocked API call — raw-text keys detected: %s", blocked
            )
            tone = metadata.get("dominant_tone", "neutral")
            return self._format_as_suggestions(
                template_service.get_suggestions(tone=tone, count=max_suggestions)
            )

        # ── 2. Filter to allowed keys only ────────────────────────────────────
        safe_metadata = {k: v for k, v in metadata.items() if k in _ALLOWED_METADATA_KEYS}

        # ── 3. Sanitize any string values ─────────────────────────────────────
        safe_metadata = self._sanitize_metadata_values(safe_metadata)

        # ── 4. Ensure Gemini is available ─────────────────────────────────────
        if not self._ensure_model():
            tone = safe_metadata.get("dominant_tone", "neutral")
            return self._format_as_suggestions(
                template_service.get_suggestions(tone=tone, count=max_suggestions)
            )

        # ── 5. Build and validate prompt ──────────────────────────────────────
        prompt = self._build_metadata_prompt(safe_metadata, max_suggestions)

        if self._contains_injection(prompt):
            logger.warning("GeminiSecure: injection detected in assembled prompt — aborting")
            tone = safe_metadata.get("dominant_tone", "neutral")
            return self._format_as_suggestions(
                template_service.get_suggestions(tone=tone, count=max_suggestions)
            )

        # ── 6. Call Gemini ────────────────────────────────────────────────────
        try:
            response = self._model.generate_content(prompt)
            raw_response = response.text

            # ── 7. Validate output ────────────────────────────────────────────
            validated = self._validate_output(raw_response)
            if not validated:
                logger.warning("GeminiSecure: response failed validation — using templates")
                tone = safe_metadata.get("dominant_tone", "neutral")
                return self._format_as_suggestions(
                    template_service.get_suggestions(tone=tone, count=max_suggestions)
                )

            # ── 8. Parse response ─────────────────────────────────────────────
            suggestions = self._parse_response(
                validated,
                allowed_styles=safe_metadata.get("allowed_response_styles", ["neutral"]),
            )

            if not suggestions:
                tone = safe_metadata.get("dominant_tone", "neutral")
                return self._format_as_suggestions(
                    template_service.get_suggestions(tone=tone, count=max_suggestions)
                )

            return suggestions[:max_suggestions]

        except Exception as exc:
            logger.error("GeminiSecure: API call failed — %s", exc)
            tone = safe_metadata.get("dominant_tone", "neutral")
            return self._format_as_suggestions(
                template_service.get_suggestions(tone=tone, count=max_suggestions)
            )

    # ── Private helpers ────────────────────────────────────────────────────────

    def _sanitize_metadata_values(self, metadata: Dict) -> Dict:
        """
        Strip potential injection attempts from string values in metadata.
        Numeric and boolean values are passed through unchanged.
        """
        sanitized = {}
        for key, value in metadata.items():
            if isinstance(value, str):
                # Check for injection in individual string values
                if self._contains_injection(value):
                    logger.warning(
                        "GeminiSecure: injection detected in metadata[%s] — value replaced", key
                    )
                    sanitized[key] = "neutral"  # Safe default
                else:
                    # Collapse whitespace, strip control chars, cap length
                    clean = ' '.join(value.split())
                    clean = ''.join(ch for ch in clean if ord(ch) >= 32 or ch in '\n\t')
                    sanitized[key] = clean[:100]
            elif isinstance(value, list):
                # Sanitize list elements if strings
                sanitized[key] = [
                    self._sanitize_metadata_values({"v": item})["v"]
                    if isinstance(item, str) else item
                    for item in value
                ]
            else:
                sanitized[key] = value
        return sanitized

    @staticmethod
    def _build_metadata_prompt(metadata: Dict, count: int) -> str:
        """
        Build a Gemini prompt from metadata only.

        PRIVACY: This method has no access to raw message text.
        It receives only abstract signals.
        """
        tone = metadata.get("dominant_tone", "neutral")
        trend = metadata.get("emotional_trend", "stable")
        conflict = metadata.get("recent_conflict", False)
        styles = metadata.get("allowed_response_styles", ["neutral"])

        if isinstance(styles, list):
            styles_str = ", ".join(str(s) for s in styles)
        else:
            styles_str = str(styles)

        conflict_line = (
            "\nCONSTRAINT: Conflict detected — suggestions MUST be de-escalating or empathetic.\n"
            if conflict else ""
        )

        return (
            "You are generating short message suggestions for a user.\n"
            "Use ONLY the abstract conversation signals below.\n"
            "Do NOT ask for, include, or reveal any specific message content or user details.\n\n"
            "SIGNALS:\n"
            f"- Dominant Tone: {tone}\n"
            f"- Emotional Trend: {trend}\n"
            f"- Recent Conflict: {conflict}\n"
            f"{conflict_line}\n"
            f"ALLOWED STYLES: {styles_str}\n\n"
            f"Generate exactly {count} message suggestions (10–50 words each).\n"
            "Suggestions should feel natural and conversational.\n"
            "Consider Caribbean/Jamaican norms (warm, direct, casual).\n\n"
            "FORMAT (no extra text):\n"
            "[STYLE: style_name]\n"
            "Suggestion text\n\n"
            "[STYLE: style_name]\n"
            "Suggestion text\n\n"
            "[STYLE: style_name]\n"
            "Suggestion text\n"
        )

    @staticmethod
    def _contains_injection(text: str) -> bool:
        """Return True if any injection pattern is found in text."""
        return any(p.search(text) for p in _INJECTION_PATTERNS)

    @staticmethod
    def _validate_output(response_text: str) -> Optional[str]:
        """
        Validate the Gemini response for system-prompt leakage.

        Returns the response if safe, None if it should be discarded.
        """
        if not response_text:
            return None

        lower = response_text.lower()
        for indicator in _LEAK_INDICATORS:
            if indicator in lower:
                logger.error(
                    "GeminiSecure: possible leakage in response ('%s') — discarding", indicator
                )
                return None

        return response_text

    @staticmethod
    def _parse_response(response_text: str, allowed_styles: List[str]) -> List[Dict]:
        """Parse [STYLE: ...] formatted Gemini response into suggestion dicts."""
        suggestions = []
        parts = response_text.split("[STYLE:")

        for part in parts[1:]:
            if "]" not in part:
                continue
            style, text = part.split("]", 1)
            style = style.strip().lower()
            text = text.strip()

            if not text:
                continue

            if style not in allowed_styles:
                style = allowed_styles[0] if allowed_styles else "neutral"

            confidence = 0.8 if len(text.split()) > 5 else 0.6
            suggestions.append({"text": text, "style": style, "confidence": confidence})

        return suggestions

    @staticmethod
    def _format_as_suggestions(template_list: List[Dict]) -> List[Dict]:
        """Normalise template_service output to the standard suggestion format."""
        return [
            {
                "text": t.get("text", ""),
                "style": t.get("style", "neutral"),
                "confidence": t.get("confidence", 0.75),
            }
            for t in template_list
        ]


# ── Singleton ─────────────────────────────────────────────────────────────────

gemini_secure = GeminiSecure()
