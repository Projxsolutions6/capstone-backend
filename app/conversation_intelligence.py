from datetime import datetime, timedelta
from typing import List, Dict, Optional
import re
from app.models import ConversationSignal
from app.database import get_database

class ConversationIntelligence:
    """
    Message intelligence pipeline for conversation analysis
    Implements Caribbean dialect awareness and signal classification
    """
    
    # Caribbean Patois / Slang mappings
    SLANG_MAPPINGS = {
        # Common Jamaican Patois
        "ntn": "nothing",
        "nutn": "nothing",
        "wah": "what",
        "wa": "what",
        "yuh": "you",
        "yu": "you",
        "mi": "me",
        "dem": "them",
        "deh": "there",
        "yah": "here",
        "seh": "say",
        "nuh": "don't",
        "cya": "can't",
        "cyah": "can't",
        "dunno": "don't know",
        "wanna": "want to",
        "gonna": "going to",
        "gotta": "got to",
        "kinda": "kind of",
        "sorta": "sort of",
        "yall": "you all",
        "yall": "you all",
        "imma": "I am going to",
        "lemme": "let me",
        "gimme": "give me",
        "woulda": "would have",
        "coulda": "could have",
        "shoulda": "should have",
        # Common abbreviations
        "u": "you",
        "ur": "your",
        "r": "are",
        "b": "be",
        "c": "see",
        "n": "and",
        "w": "with",
        "tmr": "tomorrow",
        "rn": "right now",
        "tbh": "to be honest",
        "idk": "I don't know",
        "imo": "in my opinion",
        "lol": "laughing",
        "lmao": "laughing",
        "omg": "oh my god",
        "wtf": "what the",
        "brb": "be right back",
        "gtg": "got to go",
        "ttyl": "talk to you later",
    }
    
    # Signal classification patterns
    ROMANTIC_PATTERNS = [
        r'\b(love|adore|miss|heart|beautiful|gorgeous|handsome|cute)\b',
        r'\b(babe|baby|honey|sweetheart|darling)\b',
        r'❤️|💕|💖|😍|🥰|💋',
    ]
    
    FLIRTY_PATTERNS = [
        r'\b(flirt|tease|wink|smile|blush)\b',
        r'\b(hot|sexy|attractive)\b',
        r'😏|😘|😉|🥵',
        r'\b(thinking about you|can\'t stop thinking)\b',
    ]
    
    CONFLICT_PATTERNS = [
        r'\b(angry|mad|upset|annoyed|frustrated|pissed)\b',
        r'\b(argue|fight|disagree|problem|issue)\b',
        r'\b(why would you|how could you|can\'t believe)\b',
        r'\b(stop|don\'t|never|always)\s+(doing|saying)',
        r'😠|😡|🤬|💢',
        r'!!+',  # Multiple exclamation marks
    ]
    
    RECONCILIATION_PATTERNS = [
        r'\b(sorry|apologize|apology|forgive|my bad)\b',
        r'\b(didn\'t mean|understand|make it up)\b',
        r'\b(talk about it|work it out|resolve)\b',
        r'🙏|😔|😢',
    ]
    
    PROFESSIONAL_PATTERNS = [
        r'\b(meeting|project|deadline|report|presentation)\b',
        r'\b(client|customer|team|manager|colleague)\b',
        r'\b(regards|sincerely|best|thanks)\b',
        r'\b(schedule|appointment|calendar)\b',
    ]
    
    PLATONIC_PATTERNS = [
        r'\b(friend|buddy|pal|bro|mate)\b',
        r'\b(hang out|chill|catch up)\b',
        r'\b(how are you|what\'s up|sup)\b',
    ]
    
    def __init__(self):
        self.db = None
    
    async def _get_db(self):
        """Lazy database initialization"""
        if self.db is None:
            from app.database import get_database
            self.db = get_database()
        return self.db
    
    def normalize_message(self, message: str) -> str:
        """
        Normalize message: expand slang, convert to lowercase
        """
        # Convert to lowercase
        normalized = message.lower()
        
        # Expand slang and shorthand
        words = normalized.split()
        expanded_words = [
            self.SLANG_MAPPINGS.get(word, word) for word in words
        ]
        
        return " ".join(expanded_words)
    
    def classify_signal(self, message: str) -> List[ConversationSignal]:
        """
        Classify message signals with confidence scores
        Returns list of detected signals
        """
        normalized = self.normalize_message(message)
        signals = []
        
        # Check each signal type
        signal_checks = [
            ("romantic", self.ROMANTIC_PATTERNS),
            ("flirty", self.FLIRTY_PATTERNS),
            ("conflict", self.CONFLICT_PATTERNS),
            ("reconciliation", self.RECONCILIATION_PATTERNS),
            ("professional", self.PROFESSIONAL_PATTERNS),
            ("platonic", self.PLATONIC_PATTERNS),
        ]
        
        for signal_type, patterns in signal_checks:
            matches = 0
            for pattern in patterns:
                if re.search(pattern, normalized, re.IGNORECASE):
                    matches += 1
            
            if matches > 0:
                # Calculate confidence (simple approach: matches / total patterns)
                confidence = min(matches / len(patterns), 1.0)
                # Boost confidence if multiple patterns match
                confidence = min(confidence * 1.5, 1.0)
                
                signals.append(ConversationSignal(
                    signal=signal_type,
                    confidence=round(confidence, 2),
                    timestamp=datetime.utcnow()
                ))
        
        # If no signals detected, assume platonic with low confidence
        if not signals:
            signals.append(ConversationSignal(
                signal="platonic",
                confidence=0.3,
                timestamp=datetime.utcnow()
            ))
        
        return signals
    
    async def store_signals(self, conversation_id: str, signals: List[ConversationSignal]):
        """
        Store conversation signals (privacy-preserving - no raw messages)
        """
        db = await self._get_db()
        
        for signal in signals:
            await db.conversation_signals.insert_one({
                "conversation_id": conversation_id,
                "signal": signal.signal,
                "confidence": signal.confidence,
                "timestamp": signal.timestamp
            })
    
    async def get_recent_signals(
        self,
        conversation_id: str,
        window_hours: int = 24,
        limit: int = 20
    ) -> List[Dict]:
        """
        Get recent conversation signals within time window
        """
        db = await self._get_db()
        
        cutoff_time = datetime.utcnow() - timedelta(hours=window_hours)
        
        cursor = db.conversation_signals.find({
            "conversation_id": conversation_id,
            "timestamp": {"$gte": cutoff_time}
        }).sort("timestamp", -1).limit(limit)
        
        signals = await cursor.to_list(length=limit)
        return signals
    
    async def compute_conversation_state(self, conversation_id: str) -> Dict:
        """
        Compute conversation state from stored signals
        Deterministic backend logic - NOT AI-driven
        """
        signals = await self.get_recent_signals(conversation_id)
        
        if not signals:
            # Default state for new conversation
            return {
                "conversation_id": conversation_id,
                "dominant_tone": "neutral",
                "emotional_trend": "stable",
                "recent_conflict": False,
                "user_role": "balanced",
                "allowed_response_styles": ["neutral", "friendly", "playful"],
                "last_updated": datetime.utcnow()
            }
        
        # Analyze signals
        signal_counts = {}
        high_confidence_signals = []
        
        for sig in signals:
            signal_type = sig["signal"]
            confidence = sig["confidence"]
            
            signal_counts[signal_type] = signal_counts.get(signal_type, 0) + 1
            
            if confidence > 0.7:
                high_confidence_signals.append(sig)
        
        # Determine dominant tone
        dominant_tone = max(signal_counts, key=signal_counts.get) if signal_counts else "neutral"
        
        # Check for recent conflict
        recent_conflict = any(
            sig["signal"] == "conflict" and sig["confidence"] > 0.7
            for sig in signals[:5]  # Last 5 signals
        )
        
        # Determine emotional trend
        if len(signals) >= 5:
            recent_avg_confidence = sum(s["confidence"] for s in signals[:5]) / 5
            older_avg_confidence = sum(s["confidence"] for s in signals[5:10]) / max(len(signals[5:10]), 1)
            
            if recent_avg_confidence > older_avg_confidence + 0.2:
                emotional_trend = "escalating"
            elif recent_avg_confidence < older_avg_confidence - 0.2:
                emotional_trend = "de-escalating"
            else:
                emotional_trend = "stable"
        else:
            emotional_trend = "stable"
        
        # Determine allowed response styles (DETERMINISTIC CONSTRAINTS)
        if recent_conflict and any(s["confidence"] > 0.7 for s in signals[:5] if s["signal"] == "conflict"):
            allowed_styles = ["apologetic", "de-escalating", "clarifying", "empathetic"]
        elif dominant_tone == "romantic":
            allowed_styles = ["romantic", "affectionate", "playful", "supportive"]
        elif dominant_tone == "flirty":
            allowed_styles = ["flirty", "playful", "teasing", "charming"]
        elif dominant_tone == "professional":
            allowed_styles = ["professional", "formal", "respectful", "concise"]
        else:
            allowed_styles = ["playful", "neutral", "friendly", "supportive"]
        
        # Determine user role (simplified)
        user_role = "balanced"  # Would need message sender info for accurate determination
        
        state = {
            "conversation_id": conversation_id,
            "dominant_tone": dominant_tone,
            "emotional_trend": emotional_trend,
            "recent_conflict": recent_conflict,
            "user_role": user_role,
            "allowed_response_styles": allowed_styles,
            "last_updated": datetime.utcnow()
        }
        
        # Store/update state
        db = await self._get_db()
        await db.conversation_states.update_one(
            {"conversation_id": conversation_id},
            {"$set": state},
            upsert=True
        )
        
        return state
    
    async def process_message(self, conversation_id: str, message: str) -> List[ConversationSignal]:
        """
        Complete pipeline: normalize, classify, store signals
        """
        # Classify signals
        signals = self.classify_signal(message)
        
        # Store signals (privacy-preserving)
        await self.store_signals(conversation_id, signals)
        
        # Update conversation state
        await self.compute_conversation_state(conversation_id)
        
        return signals

# Global instance
conversation_intelligence = ConversationIntelligence()
