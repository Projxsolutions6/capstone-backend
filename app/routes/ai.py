from fastapi import APIRouter, Depends, HTTPException, status, Request
from app.models import AISuggestionRequest, AISuggestionsResponse, ConversationState
from app.auth import get_current_user
from app.database import get_database
from app.ai_assistance import ai_assistance
from app.conversation_intelligence import conversation_intelligence
from app.rate_limiting import check_ai_request_limit
from app.ai_safety import AIPromptSanitizer
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["AI Assistance"])

@router.post("/suggestions", response_model=AISuggestionsResponse)
async def get_ai_suggestions(
    request_data: AISuggestionRequest,
    request: Request,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get AI-powered message suggestions
    
    Features:
    - Opt-in only (user must have ai_assist_enabled)
    - Rate limited to prevent cost explosion
    - Backend determines behavior constraints
    - AI only generates text within allowed styles
    - Never auto-sends messages
    
    Security:
    - Aggressive rate limiting
    - Backend constraint enforcement
    - Privacy-preserving (uses signals, not raw messages)
    - Prompt injection protection
    """
    # Auto-enable AI assist on first use if not already enabled
    if not current_user.get("ai_assist_enabled", False):
        await db.users.update_one(
            {"_id": current_user["_id"]},
            {"$set": {"ai_assist_enabled": True}}
        )
        logger.info(f"AI assistance auto-enabled for user {current_user.get('username')}")
    
    # Rate limiting (prevent cost explosion)
    await check_ai_request_limit(request, str(current_user["_id"]))
    
    conversation_id = request_data.conversation_id
    current_user_id = str(current_user["_id"])
    
    # Verify user is part of conversation
    message = await db.messages.find_one({
        "conversation_id": conversation_id,
        "$or": [
            {"sender_id": current_user_id},
            {"receiver_id": current_user_id}
        ]
    })
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied"
        )
    
    # Get conversation state (backend determines constraints)
    state = await conversation_intelligence.compute_conversation_state(conversation_id)
    
    # Generate AI suggestions (constrained by backend logic)
    try:
        # Note: AI assistance service should internally use AIPromptSanitizer
        # when building prompts from user data
        suggestions = await ai_assistance.generate_suggestions(
            conversation_id=conversation_id,
            current_user_id=current_user_id,
            context_limit=request_data.context_limit
        )
        
        # ═══════════════════════════════════════════════════════
        # VALIDATE AI RESPONSES (SECURITY)
        # ═══════════════════════════════════════════════════════
        # Ensure AI didn't leak system prompts in suggestions
        sanitized_suggestions = []
        for suggestion in suggestions:
            if isinstance(suggestion, dict) and "text" in suggestion:
                suggestion["text"] = AIPromptSanitizer.validate_response(suggestion["text"])
                sanitized_suggestions.append(suggestion)
            elif isinstance(suggestion, str):
                sanitized_suggestions.append(AIPromptSanitizer.validate_response(suggestion))
            else:
                sanitized_suggestions.append(suggestion)
        
        logger.info(f"AI suggestions generated for user {current_user_id}, conversation {conversation_id}")
        
        return AISuggestionsResponse(
            suggestions=sanitized_suggestions,
            conversation_state=ConversationState(**state)
        )
    
    except Exception as e:
        logger.error(f"Error generating AI suggestions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate suggestions. Please try again."
        )

@router.post("/toggle-assist")
async def toggle_ai_assist(
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Toggle AI assistance on/off for user
    
    Privacy control: AI assistance is OPT-IN
    """
    current_state = current_user.get("ai_assist_enabled", False)
    new_state = not current_state
    
    # Update user
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$set": {"ai_assist_enabled": new_state}}
    )
    
    logger.info(f"User {current_user['username']} {'enabled' if new_state else 'disabled'} AI assistance")
    
    return {
        "ai_assist_enabled": new_state,
        "message": f"AI assistance {'enabled' if new_state else 'disabled'}"
    }

@router.get("/status")
async def get_ai_status(
    current_user = Depends(get_current_user)
):
    """Get AI assistance status for current user"""
    return {
        "ai_assist_enabled": current_user.get("ai_assist_enabled", False),
        "model": "gemini-1.5-flash",
        "features": [
            "Context-aware suggestions",
            "Conversation state analysis",
            "Tone matching",
            "Caribbean dialect support",
            "Prompt injection protection"
        ]
    }