"""
app/services/templates.py
─────────────────────────
Pre-defined response templates and smart reply suggestions.

No external API calls — all suggestions come from curated template banks
indexed by conversation tone / signal type.

Usage
-----
from app.services.templates import template_service

suggestions = template_service.get_suggestions(tone="romantic", conflict=False)
smart_replies = template_service.smart_reply(metadata)   # metadata from sanitizer
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional


# ── Template banks ─────────────────────────────────────────────────────────────

_TEMPLATES: Dict[str, List[Dict]] = {

    "neutral": [
        {"text": "Thanks for reaching out! Let me get back to you on that.", "style": "neutral"},
        {"text": "Got it, I understand what you're saying.", "style": "neutral"},
        {"text": "Sounds good to me.", "style": "neutral"},
        {"text": "I appreciate you sharing that with me.", "style": "friendly"},
        {"text": "Let me think about that and I'll reply soon.", "style": "neutral"},
        {"text": "That makes sense. Thanks for explaining.", "style": "neutral"},
        {"text": "I hear you. Let's talk more about it.", "style": "friendly"},
    ],

    "friendly": [
        {"text": "Hey! Good to hear from you 😊", "style": "friendly"},
        {"text": "That sounds like a great idea!", "style": "friendly"},
        {"text": "I appreciate you! Thanks for thinking of me.", "style": "friendly"},
        {"text": "Absolutely, I'm down for that!", "style": "playful"},
        {"text": "You always know how to make things interesting!", "style": "playful"},
    ],

    "romantic": [
        {"text": "I've been thinking about you today.", "style": "romantic"},
        {"text": "You always know how to make me smile.", "style": "romantic"},
        {"text": "Can't wait to talk more with you.", "style": "affectionate"},
        {"text": "You mean a lot to me, you know that?", "style": "affectionate"},
        {"text": "Every conversation with you makes my day better.", "style": "romantic"},
        {"text": "I really enjoy our time together.", "style": "affectionate"},
    ],

    "flirty": [
        {"text": "You're really something, you know that?", "style": "flirty"},
        {"text": "Keep talking like that and I might just fall for you.", "style": "playful"},
        {"text": "You've got a way with words.", "style": "charming"},
        {"text": "Is it just me or is this conversation getting interesting? 😏", "style": "flirty"},
        {"text": "I like where this is going.", "style": "playful"},
    ],

    "platonic": [
        {"text": "Always good vibes when we talk!", "style": "friendly"},
        {"text": "You're one of my favourite people to chat with.", "style": "friendly"},
        {"text": "Let's link up soon and catch up properly!", "style": "casual"},
        {"text": "Same as always, just rolling with it 😂", "style": "casual"},
        {"text": "We always have the best conversations!", "style": "friendly"},
    ],

    "apologetic": [
        {"text": "I'm sorry, I didn't mean to upset you.", "style": "apologetic"},
        {"text": "I apologise — that wasn't cool of me.", "style": "apologetic"},
        {"text": "My bad, I should have handled that better.", "style": "apologetic"},
        {"text": "I'm truly sorry. Please forgive me.", "style": "apologetic"},
        {"text": "I know I messed up. I'm working on doing better.", "style": "apologetic"},
    ],

    "de-escalating": [
        {"text": "Can we talk about this calmly? I really want us to sort it out.", "style": "de-escalating"},
        {"text": "I don't want to fight. Let's figure this out together.", "style": "de-escalating"},
        {"text": "I hear you. Can we take a breath and talk it through?", "style": "empathetic"},
        {"text": "Let's not let this come between us.", "style": "de-escalating"},
        {"text": "I care about you too much to let this become a big thing.", "style": "empathetic"},
    ],

    "empathetic": [
        {"text": "I hear you, and I understand where you're coming from.", "style": "empathetic"},
        {"text": "That sounds really tough. I'm here for you.", "style": "supportive"},
        {"text": "I can see why that would bother you.", "style": "empathetic"},
        {"text": "Your feelings make complete sense to me.", "style": "empathetic"},
        {"text": "I'm sorry you're going through this. What do you need?", "style": "supportive"},
    ],

    "professional": [
        {"text": "Thanks for reaching out. Let me look into that for you.", "style": "professional"},
        {"text": "I'll follow up with you shortly on this.", "style": "professional"},
        {"text": "Noted. I'll get back to you as soon as possible.", "style": "formal"},
        {"text": "I appreciate you bringing this to my attention.", "style": "professional"},
        {"text": "Let me check on that and come back to you with an update.", "style": "professional"},
    ],

    "conflict": [
        {"text": "I'm sorry, I didn't mean to upset you.", "style": "apologetic"},
        {"text": "Can we talk about this and work it out?", "style": "de-escalating"},
        {"text": "I really value us and I don't want this to become bigger than it needs to be.", "style": "empathetic"},
    ],

    "reconciliation": [
        {"text": "I really appreciate your understanding.", "style": "grateful"},
        {"text": "I'm glad we could talk this through.", "style": "relieved"},
        {"text": "Let's move forward together — no more of this.", "style": "supportive"},
        {"text": "Thank you for giving me a chance to explain.", "style": "grateful"},
    ],
}

# Tone aliases so lookups are more forgiving
_TONE_ALIASES: Dict[str, str] = {
    "affectionate": "romantic",
    "charming": "flirty",
    "playful": "flirty",
    "casual": "platonic",
    "formal": "professional",
    "supportive": "empathetic",
    "relieved": "reconciliation",
    "grateful": "reconciliation",
}


class TemplateService:
    """
    Return pre-defined message suggestions for a given conversation tone.

    All methods are synchronous and make zero external calls.
    """

    def get_suggestions(
        self,
        tone: str,
        conflict: bool = False,
        count: int = 3,
        exclude_styles: Optional[List[str]] = None,
    ) -> List[Dict]:
        """
        Get `count` template suggestions for the given tone.

        Parameters
        ----------
        tone:
            Dominant conversation tone (e.g. 'romantic', 'neutral', 'conflict').
        conflict:
            When True, always include at least one de-escalating suggestion.
        count:
            Number of suggestions to return (max 5).
        exclude_styles:
            Style labels to exclude from results.

        Returns
        -------
        List of dicts: [{"text": str, "style": str, "confidence": float}, ...]
        """
        count = min(count, 5)
        exclude_styles = set(exclude_styles or [])

        resolved_tone = _TONE_ALIASES.get(tone, tone)
        bank = list(_TEMPLATES.get(resolved_tone, _TEMPLATES["neutral"]))

        if conflict:
            de_esc = _TEMPLATES.get("de-escalating", [])
            bank = de_esc[:1] + bank  # Prepend one de-escalating template

        # Filter excluded styles
        bank = [t for t in bank if t["style"] not in exclude_styles]

        # Shuffle for variety
        random.shuffle(bank)

        results = []
        for tmpl in bank[:count]:
            results.append({
                "text": tmpl["text"],
                "style": tmpl["style"],
                "confidence": 0.75,  # Fixed confidence for templates
            })

        return results

    def smart_reply(self, metadata: Dict) -> List[Dict]:
        """
        Choose templates based on message metadata from sanitizer.py.

        Parameters
        ----------
        metadata:
            Output of sanitizer.extract_message_metadata() — no raw text.

        Returns
        -------
        List of suggestion dicts.
        """
        has_conflict = metadata.get("has_conflict_signals", False)
        has_romantic = metadata.get("has_romantic_signals", False)
        has_question = metadata.get("has_question", False)
        sentiment = metadata.get("sentiment_label", "neutral")

        if has_conflict:
            tone = "conflict"
        elif has_romantic:
            tone = "romantic"
        elif sentiment == "negative":
            tone = "empathetic"
        elif has_question:
            tone = "neutral"
        else:
            tone = "friendly"

        return self.get_suggestions(tone=tone, conflict=has_conflict, count=3)

    def get_available_tones(self) -> List[str]:
        """Return the list of supported tone keys."""
        return list(_TEMPLATES.keys())


# ── Singleton ─────────────────────────────────────────────────────────────────

template_service = TemplateService()
