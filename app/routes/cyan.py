from fastapi import APIRouter, Depends, HTTPException, status, Request
from app.models import CyanChatRequest, CyanChatResponse, CyanHistoryResponse, CyanTurn
from app.auth import get_current_user
from app.database import get_database
from app.services.cyan_service import cyan_service
from app.rate_limiting import check_ai_request_limit
import hashlib
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/cyan", tags=["Cyan AI Companion"])


def _conversation_id(user_id: str) -> str:
    """Each user gets their own private Cyan conversation."""
    return hashlib.sha256(f"cyan:{user_id}".encode()).hexdigest()


@router.post("/chat", response_model=CyanChatResponse, status_code=status.HTTP_200_OK)
async def cyan_chat(
    body: CyanChatRequest,
    request: Request,
    current_user=Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Send a message to Cyan, Veil's mood-sensitive AI companion.

    Cyan adapts her tone to the user's detected emotional state:
      sad / lonely    → empathy-first, never rushing to fix
      anxious         → grounding, calm, clear
      angry           → validating, measured
      tired           → permission to rest
      happy / hopeful → matching energy, celebratory
      confused        → patient, clear, non-judgmental
      neutral         → natural, curious, present

    Rate-limited alongside other AI endpoints.
    """
    user_id = str(current_user["_id"])

    # Shared AI rate limit
    await check_ai_request_limit(request, user_id)

    conversation_id = _conversation_id(user_id)

    # Fetch existing history
    doc = await db.cyan_conversations.find_one({"conversation_id": conversation_id})
    history = doc["turns"] if doc else []

    # Generate reply
    reply, mood = await cyan_service.chat(
        user_message=body.message,
        history=history,
        db=db,
        user_id=user_id,
        conversation_id=conversation_id,
    )

    logger.info("Cyan replied to user %s | mood=%s", user_id, mood)

    return CyanChatResponse(
        reply=reply,
        mood_detected=mood,
        conversation_id=conversation_id,
    )


@router.get("/history", response_model=CyanHistoryResponse)
async def get_cyan_history(
    limit: int = 20,
    current_user=Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Retrieve the current user's conversation history with Cyan.
    Returns the most recent `limit` turns (default 20).
    """
    user_id = str(current_user["_id"])
    conversation_id = _conversation_id(user_id)

    doc = await db.cyan_conversations.find_one({"conversation_id": conversation_id})
    if not doc:
        return CyanHistoryResponse(conversation_id=conversation_id, turns=[])

    turns = doc.get("turns", [])[-limit:]

    return CyanHistoryResponse(
        conversation_id=conversation_id,
        turns=[
            CyanTurn(
                role=t["role"],
                content=t["content"],
                mood=t.get("mood"),
                timestamp=t["timestamp"],
            )
            for t in turns
        ],
    )


@router.delete("/history", status_code=status.HTTP_200_OK)
async def clear_cyan_history(
    current_user=Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Clear the current user's conversation history with Cyan.
    Useful for a fresh start.
    """
    user_id = str(current_user["_id"])
    conversation_id = _conversation_id(user_id)

    await db.cyan_conversations.delete_one({"conversation_id": conversation_id})
    logger.info("Cyan history cleared for user %s", user_id)

    return {"message": "Conversation history cleared.", "conversation_id": conversation_id}
