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
    AI Chat Assistance using Google Gemini
    AI is constrained to generation only - backend determines behavior
    """
    
    def __init__(self):
        self.db = None
        self.model = None
        self._initialize_gemini()
    
    def _initialize_gemini(self):
        """Initialize Gemini API"""
        try:
            genai.configure(api_key=settings.GEMINI_API_KEY)
            self.model = genai.GenerativeModel('gemini-pro')
            logger.info("Gemini API initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Gemini: {e}")
            self.model = None
    
    async def _get_db(self):
        """Lazy database initialization"""
        if self.db is None:
            from app.database import get_database
            self.db = get_database()
        return self.db
    
    async def get_conversation_messages(
        self,
        conversation_id: str,
        limit: int = 5
    ) -> List[Dict]:
        """Get recent messages from conversation"""
        db = await self._get_db()
        
        cursor = db.messages.find({
            "conversation_id": conversation_id
        }).sort("timestamp", -1).limit(limit)
        
        messages = await cursor.to_list(length=limit)
        return list(reversed(messages))  # Chronological order
    
    async def get_conversation_state(self, conversation_id: str) -> Dict:
        """Get current conversation state"""
        db = await self._get_db()
        
        state = await db.conversation_states.find_one({
            "conversation_id": conversation_id
        })
        
        return state
    
    def build_prompt(
        self,
        messages: List[Dict],
        state: Dict,
        current_user_id: str
    ) -> str:
        """
        Build prompt for Gemini with constraints from backend
        AI generates text - backend enforces behavior
        """
        # Extract allowed styles from conversation state
        allowed_styles = state.get("allowed_response_styles", ["neutral", "friendly"])
        dominant_tone = state.get("dominant_tone", "neutral")
        recent_conflict = state.get("recent_conflict", False)
        emotional_trend = state.get("emotional_trend", "stable")
        
        # Build context from messages
        context_messages = []
        for msg in messages:
            role = "You" if msg["sender_id"] == current_user_id else "Other person"
            context_messages.append(f"{role}: {msg['content']}")
        
        context_str = "\n".join(context_messages[-5:])  # Last 5 messages
        
        # Build constraint instructions
        conflict_instruction = ""
        if recent_conflict:
            conflict_instruction = """
CRITICAL CONSTRAINT: Recent conflict detected. Responses MUST be:
- Apologetic or de-escalating in tone
- Empathetic and understanding
- Focused on resolution and clarification
- Avoid defensiveness or escalation
"""
        
        prompt = f"""You are assisting a user in crafting a message response. Your role is ONLY to generate text suggestions - you do NOT control the behavior or decision-making.

CONVERSATION CONTEXT:
{context_str}

CONVERSATION STATE:
- Dominant Tone: {dominant_tone}
- Emotional Trend: {emotional_trend}
- Recent Conflict: {recent_conflict}

{conflict_instruction}

ALLOWED RESPONSE STYLES (you MUST use ONLY these):
{', '.join(allowed_styles)}

TASK:
Generate 3 different message suggestions that:
1. Match ONE of the allowed response styles
2. Are contextually appropriate
3. Are natural and conversational
4. Are between 10-50 words each
5. Consider Caribbean/Jamaican conversational norms (casual, warm, direct)

FORMAT YOUR RESPONSE EXACTLY AS:
[STYLE: style_name]
Suggestion text here

[STYLE: style_name]
Suggestion text here

[STYLE: style_name]
Suggestion text here

Do not include any other text, explanations, or commentary.
"""
        
        return prompt
    
    async def generate_suggestions(
        self,
        conversation_id: str,
        current_user_id: str,
        context_limit: int = 5
    ) -> List[AISuggestion]:
        """
        Generate AI suggestions constrained by backend logic
        """
        # Check if model is initialized
        if not self.model:
            logger.warning("Gemini not initialized, returning fallback suggestions")
            return await self._fallback_suggestions()
        
        try:
            # Get conversation data
            messages = await self.get_conversation_messages(conversation_id, context_limit)
            state = await self.get_conversation_state(conversation_id)
            
            if not state:
                logger.warning(f"No state found for conversation {conversation_id}")
                return await self._fallback_suggestions()
            
            # Build prompt with backend constraints
            prompt = self.build_prompt(messages, state, current_user_id)
            
            # Call Gemini
            response = self.model.generate_content(prompt)
            
            # Parse response
            suggestions = self._parse_gemini_response(response.text, state)
            
            return suggestions
        
        except Exception as e:
            logger.error(f"Error generating AI suggestions: {e}")
            return await self._fallback_suggestions()
    
    async def _parse_gemini_response(self, response_text: str, state: Dict) -> List[AISuggestion]:
        """Parse Gemini response into structured suggestions"""
        suggestions = []
        allowed_styles = state.get("allowed_response_styles", ["neutral"])
        
        # Split by [STYLE: markers
        parts = response_text.split("[STYLE:")
        
        for part in parts[1:]:  # Skip first empty part
            if "]" not in part:
                continue
            
            style, text = part.split("]", 1)
            style = style.strip().lower()
            text = text.strip()
            
            # Validate style is allowed
            if style not in allowed_styles:
                # Map to closest allowed style
                style = allowed_styles[0]
            
            # Calculate confidence (simple heuristic)
            confidence = 0.8 if len(text.split()) > 5 else 0.6
            
            suggestions.append(AISuggestion(
                suggestion=text,
                tone=style,
                confidence=confidence
            ))
        
        # Ensure we have at least one suggestion
        if not suggestions:
            suggestions = await self._fallback_suggestions()
        
        return suggestions[:3]  # Maximum 3 suggestions
    
    async def _fallback_suggestions(self) -> List[AISuggestion]:
        """Fallback suggestions when AI is unavailable"""
        return [
            AISuggestion(
                suggestion="Thanks for your message. Let me get back to you on that.",
                tone="neutral",
                confidence=0.5
            ),
            AISuggestion(
                suggestion="I appreciate you reaching out. Can we talk more about this?",
                tone="friendly",
                confidence=0.5
            ),
            AISuggestion(
                suggestion="Got it, I understand what you're saying.",
                tone="neutral",
                confidence=0.5
            )
        ]

# Global instance
ai_assistance = AIAssistanceService()
