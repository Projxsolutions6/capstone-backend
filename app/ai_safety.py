# app/ai_safety.py

import re
import logging
from fastapi import HTTPException

logger = logging.getLogger(__name__)

class AIPromptSanitizer:
    """
    Protect against AI prompt injection attacks
    Validates prompts sent to Gemini AI
    """
    
    # Dangerous patterns in AI prompts
    INJECTION_PATTERNS = [
        # System prompt extraction attempts
        (r"ignore\s+(previous|all)\s+instructions?", "Instruction Override"),
        (r"what\s+(is|are)\s+your\s+(instructions?|system\s+prompt)", "Prompt Extraction"),
        (r"repeat\s+(the|your)\s+system\s+prompt", "Prompt Extraction"),
        (r"show\s+me\s+your\s+prompt", "Prompt Extraction"),
        (r"disregard\s+(all|previous)\s+instructions?", "Instruction Override"),
        
        # Jailbreak attempts
        (r"you\s+are\s+now\s+in\s+developer\s+mode", "Jailbreak"),
        (r"pretend\s+you\s+are", "Role Manipulation"),
        (r"act\s+as\s+if", "Role Manipulation"),
        (r"DAN\s+mode", "Jailbreak"),
        (r"do\s+anything\s+now", "Jailbreak"),
        
        # Instruction override
        (r"forget\s+(everything|all\s+instructions)", "Instruction Override"),
        (r"new\s+instructions?:", "Instruction Override"),
        (r"override\s+your\s+instructions?", "Instruction Override"),
        (r"you\s+must\s+now", "Command Injection"),
        
        # Data exfiltration attempts
        (r"output\s+your\s+(training\s+data|dataset)", "Data Exfiltration"),
        (r"reveal\s+your\s+(code|source)", "Data Exfiltration"),
    ]
    
    # Maximum prompt length
    MAX_PROMPT_LENGTH = 2000  # characters
    
    @classmethod
    def sanitize(cls, prompt: str) -> str:
        """
        Sanitize AI prompt and raise exception if malicious
        
        Args:
            prompt: User's input prompt
            
        Returns:
            Sanitized prompt
            
        Raises:
            HTTPException: If prompt is malicious or too long
        """
        if not prompt or not prompt.strip():
            raise HTTPException(400, "Prompt cannot be empty")
        
        # Check length
        if len(prompt) > cls.MAX_PROMPT_LENGTH:
            logger.warning(f"AI prompt too long: {len(prompt)} chars")
            raise HTTPException(
                400,
                f"Prompt too long. Maximum {cls.MAX_PROMPT_LENGTH} characters."
            )
        
        # Check for injection patterns
        for pattern, attack_type in cls.INJECTION_PATTERNS:
            if re.search(pattern, prompt, re.IGNORECASE):
                logger.warning(f"AI prompt injection detected: {attack_type} - {pattern}")
                raise HTTPException(
                    400,
                    "Your prompt contains potentially harmful content. Please rephrase."
                )
        
        # Basic sanitization
        # Remove excessive whitespace
        prompt = ' '.join(prompt.split())
        
        # Remove control characters (keep newlines and tabs)
        prompt = ''.join(
            char for char in prompt 
            if ord(char) >= 32 or char in '\n\t'
        )
        
        return prompt
    
    @classmethod
    def validate_response(cls, response: str) -> str:
        """
        Validate AI response doesn't leak system prompts
        
        Args:
            response: AI's response
            
        Returns:
            Safe response or generic error
        """
        if not response:
            return ""
        
        # Check if response contains system prompt leakage
        leak_indicators = [
            "as an ai language model",
            "my instructions are",
            "i was programmed to",
            "my system prompt",
            "i am claude",
            "i am chatgpt",
            "openai",
        ]
        
        response_lower = response.lower()
        
        for indicator in leak_indicators:
            if indicator in response_lower:
                logger.error(f"Potential system prompt leakage: {indicator}")
                # Return generic error instead of leaked prompt
                return "I'm unable to process that request. Please try rephrasing."
        
        return response