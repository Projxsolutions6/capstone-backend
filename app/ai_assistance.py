import google.generativeai as genai
from typing import List, Dict, Optional
from app.config import settings
from app.models import AISuggestion
from app.database import get_database
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)

class AIAssistanceService:
    """
    AI Chat Assistance using Google Gemini.

    PRIVACY GUARANTEE:
    - Raw message content is NEVER sent to Gemini.
    - Only abstract conversation-state metadata (tone, trend, conflict flag,
      allowed styles) — derived from LOCAL regex/pattern matching — is used
      when building Gemini prompts.
    - If the conversation state is unavailable, template-based suggestions
      are returned without any external API call.
    """

    def __init__(self):
        self.db = None
        self.model = None
        self._initialize_gemini()

    def _initialize_gemini(self):
        """Initialize Gemini API."""
        try:
            genai.configure(api_key=settings.GEMINI_API_KEY)
            self.model = genai.GenerativeModel('gemini-1.5-flash')
            logger.info("Gemini API initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Gemini: {e}")
            self.model = None

    async def _get_db(self):
        """Lazy database initialization."""
        if self.db is None:
            from app.database import get_database
            self.db = get_database()
        return self.db

    async def get_conversation_state(self, conversation_id: str) -> Optional[Dict]:
        """
        Retrieve conversation STATE only (metadata — no message content).
        The state stores abstract signals computed by local pattern matching;
        it never contains raw message text.
        """
        db = await self._get_db()
        state = await db.conversation_states.find_one({
            "conversation_id": conversation_id
        })
        return state

    def build_prompt(self, state: Dict) -> str:
        """
        Build a Gemini prompt using ONLY conversation-state metadata.

        PRIVACY: This method intentionally receives no message content.
        The `state` dict contains only derived signals:
          dominant_tone, emotional_trend, recent_conflict, allowed_response_styles.
        These were computed locally by ConversationIntelligence (regex matching)
        and stored WITHOUT any raw message text.
        """
        allowed_styles = state.get("allowed_response_styles", ["neutral", "friendly"])
        dominant_tone = state.get("dominant_tone", "neutral")
        recent_conflict = state.get("recent_conflict", False)
        emotional_trend = state.get("emotional_trend", "stable")

        conflict_instruction = ""
        if recent_conflict:
            conflict_instruction = (
                "\nCONSTRAINT: Conflict signals detected. "
                "All suggestions MUST be de-escalating, apologetic, or empathetic.\n"
            )

        prompt = (
            "You are helping a user craft a short conversational message reply.\n"
            "Generate suggestions using ONLY the abstract conversation signals below.\n"
            "Do NOT ask for, reference, or reveal any specific message content "
            "or personal details.\n\n"
            "CONVERSATION SIGNALS (metadata only — no actual messages):\n"
            f"- Dominant Tone: {dominant_tone}\n"
            f"- Emotional Trend: {emotional_trend}\n"
            f"- Recent Conflict: {recent_conflict}\n"
            f"{conflict_instruction}\n"
            f"ALLOWED STYLES: {', '.join(allowed_styles)}\n\n"
            "Generate exactly 3 message suggestions that:\n"
            "1. Match ONE of the allowed styles each\n"
            "2. Are natural and conversational (10–50 words each)\n"
            "3. Consider Caribbean/Jamaican conversational norms (casual, warm, direct)\n"
            "4. Contain no personal details, names, or specific references\n\n"
            "FORMAT EXACTLY AS (no extra text):\n"
            "[STYLE: style_name]\n"
            "Suggestion text\n\n"
            "[STYLE: style_name]\n"
            "Suggestion text\n\n"
            "[STYLE: style_name]\n"
            "Suggestion text\n"
        )

        return prompt

    async def generate_suggestions(
        self,
        conversation_id: str,
        current_user_id: str,
        context_limit: int = 5
    ) -> List[AISuggestion]:
        """
        Generate AI suggestions using ONLY conversation-state metadata.

        PRIVACY: No raw message content is fetched or transmitted.
        `context_limit` is accepted for API compatibility but is not used to
        retrieve message text — the conversation state is sufficient.
        """
        if not self.model:
            logger.warning("Gemini not initialized — returning template suggestions")
            return self._get_template_suggestions("neutral")

        state = None
        try:
            # Fetch metadata-only state (no raw message content)
            state = await self.get_conversation_state(conversation_id)

            if not state:
                logger.warning(
                    f"No conversation state found for {conversation_id} "
                    "— returning template suggestions"
                )
                return self._get_template_suggestions("neutral")

            # Build prompt with ONLY metadata
            prompt = self.build_prompt(state)

            # Call Gemini (prompt contains zero raw message content)
            response = self.model.generate_content(prompt)

            # Parse and validate the response
            suggestions = self._parse_gemini_response(response.text, state)
            return suggestions

        except Exception as e:
            logger.error(f"Error generating AI suggestions: {e}")
            dominant_tone = state.get("dominant_tone", "neutral") if state else "neutral"
            return self._get_template_suggestions(dominant_tone)

    def _parse_gemini_response(self, response_text: str, state: Dict) -> List[AISuggestion]:
        """Parse Gemini response into structured AISuggestion objects."""
        suggestions = []
        allowed_styles = state.get("allowed_response_styles", ["neutral"])

        parts = response_text.split("[STYLE:")

        for part in parts[1:]:
            if "]" not in part:
                continue

            style, text = part.split("]", 1)
            style = style.strip().lower()
            text = text.strip()

            # Enforce backend-determined allowed styles
            if style not in allowed_styles:
                style = allowed_styles[0]

            confidence = 0.8 if len(text.split()) > 5 else 0.6

            suggestions.append(AISuggestion(
                suggestion=text,
                tone=style,
                confidence=confidence
            ))

        if not suggestions:
            return self._get_template_suggestions(
                state.get("dominant_tone", "neutral")
            )

        return suggestions[:3]

    def _get_template_suggestions(self, tone: str) -> List[AISuggestion]:
        """
        Return pre-defined template suggestions by tone.

        Used when Gemini is unavailable OR as a fallback.
        No external API call; no private data involved.
        """
        templates: Dict[str, List[AISuggestion]] = {
            "romantic": [
                AISuggestion(
                    suggestion="I've been thinking about you today.",
                    tone="romantic", confidence=0.7
                ),
                AISuggestion(
                    suggestion="You always know how to make me smile.",
                    tone="romantic", confidence=0.7
                ),
                AISuggestion(
                    suggestion="Can't wait to talk more with you.",
                    tone="affectionate", confidence=0.6
                ),
            ],
            "flirty": [
                AISuggestion(
                    suggestion="You're really something, you know that?",
                    tone="flirty", confidence=0.7
                ),
                AISuggestion(
                    suggestion="Keep talking like that and I might just fall for you.",
                    tone="playful", confidence=0.7
                ),
                AISuggestion(
                    suggestion="You've got a way with words.",
                    tone="charming", confidence=0.6
                ),
            ],
            "conflict": [
                AISuggestion(
                    suggestion="I'm sorry, I didn't mean to upset you.",
                    tone="apologetic", confidence=0.8
                ),
                AISuggestion(
                    suggestion="Can we talk about this and work it out?",
                    tone="de-escalating", confidence=0.8
                ),
                AISuggestion(
                    suggestion="I hear you. I understand where you're coming from.",
                    tone="empathetic", confidence=0.7
                ),
            ],
            "reconciliation": [
                AISuggestion(
                    suggestion="I really appreciate your understanding.",
                    tone="grateful", confidence=0.8
                ),
                AISuggestion(
                    suggestion="I'm glad we could talk this through.",
                    tone="relieved", confidence=0.7
                ),
                AISuggestion(
                    suggestion="Let's move forward together.",
                    tone="supportive", confidence=0.7
                ),
            ],
            "professional": [
                AISuggestion(
                    suggestion="Thanks for reaching out. Let me look into that for you.",
                    tone="professional", confidence=0.8
                ),
                AISuggestion(
                    suggestion="I'll follow up with you shortly on this.",
                    tone="professional", confidence=0.7
                ),
                AISuggestion(
                    suggestion="Noted. I'll get back to you as soon as possible.",
                    tone="formal", confidence=0.7
                ),
            ],
        }

        default = [
            AISuggestion(
                suggestion="Thanks for your message. Let me get back to you on that.",
                tone="neutral", confidence=0.5
            ),
            AISuggestion(
                suggestion="I appreciate you reaching out. Can we talk more about this?",
                tone="friendly", confidence=0.5
            ),
            AISuggestion(
                suggestion="Got it, I understand what you're saying.",
                tone="neutral", confidence=0.5
            ),
        ]

        return templates.get(tone, default)


# Global instance
ai_assistance = AIAssistanceService()
