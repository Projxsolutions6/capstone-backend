from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from datetime import datetime
from app.models import MessageSend, MessageResponse, ConversationAnalysisRequest, ConversationState
from app.auth import get_current_user
from app.database import get_database
from app.conversation_intelligence import conversation_intelligence
from bson import ObjectId
import hashlib
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/messages", tags=["Messaging"])

def generate_conversation_id(user_id_1: str, user_id_2: str) -> str:
    """Generate consistent conversation ID from two user IDs"""
    # Sort to ensure consistency regardless of order
    ids = sorted([user_id_1, user_id_2])
    return hashlib.sha256(f"{ids[0]}:{ids[1]}".encode()).hexdigest()

@router.post("/send", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def send_message(
    message_data: MessageSend,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Send a message
    
    Conversation Intelligence Pipeline:
    1. Normalize message content
    2. Classify signals (romantic, conflict, etc.)
    3. Store signals (privacy-preserving - no raw text)
    4. Update conversation state
    """
    sender_id = str(current_user["_id"])
    receiver_id = message_data.receiver_id
    
    # Validate receiver exists
    if not ObjectId.is_valid(receiver_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid receiver ID"
        )
    
    receiver = await db.users.find_one({"_id": ObjectId(receiver_id)})
    if not receiver:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Receiver not found"
        )
    
    # Generate conversation ID
    conversation_id = generate_conversation_id(sender_id, receiver_id)
    
    # Create message document
    message_doc = {
        "conversation_id": conversation_id,
        "sender_id": sender_id,
        "receiver_id": receiver_id,
        "content": message_data.content,
        "timestamp": datetime.utcnow(),
        "read": False
    }
    
    # Insert message
    result = await db.messages.insert_one(message_doc)
    
    # CONVERSATION INTELLIGENCE PIPELINE
    # Process message for signals (privacy-preserving)
    signals = await conversation_intelligence.process_message(
        conversation_id=conversation_id,
        message=message_data.content
    )
    
    logger.info(f"Message sent from {sender_id} to {receiver_id}, signals detected: {[s.signal for s in signals]}")
    
    return MessageResponse(
        id=str(result.inserted_id),
        conversation_id=conversation_id,
        sender_id=sender_id,
        receiver_id=receiver_id,
        content=message_data.content,
        timestamp=message_doc["timestamp"],
        read=False
    )

@router.get("/thread/{other_user_id}", response_model=List[MessageResponse])
async def get_message_thread(
    other_user_id: str,
    limit: int = 50,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get message thread with another user"""
    # Validate user ID
    if not ObjectId.is_valid(other_user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID"
        )
    
    current_user_id = str(current_user["_id"])
    conversation_id = generate_conversation_id(current_user_id, other_user_id)
    
    # Get messages
    cursor = db.messages.find({
        "conversation_id": conversation_id
    }).sort("timestamp", -1).limit(limit)
    
    messages = await cursor.to_list(length=limit)
    
    # Mark as read (messages received by current user)
    await db.messages.update_many(
        {
            "conversation_id": conversation_id,
            "receiver_id": current_user_id,
            "read": False
        },
        {"$set": {"read": True}}
    )
    
    # Reverse to chronological order
    messages = list(reversed(messages))
    
    return [
        MessageResponse(
            id=str(msg["_id"]),
            conversation_id=msg["conversation_id"],
            sender_id=msg["sender_id"],
            receiver_id=msg["receiver_id"],
            content=msg["content"],
            timestamp=msg["timestamp"],
            read=msg.get("read", False)
        )
        for msg in messages
    ]

@router.get("/conversations")
async def get_conversations(
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get list of conversations for current user"""
    current_user_id = str(current_user["_id"])
    
    # Aggregate to get unique conversations with last message
    pipeline = [
        {
            "$match": {
                "$or": [
                    {"sender_id": current_user_id},
                    {"receiver_id": current_user_id}
                ]
            }
        },
        {
            "$sort": {"timestamp": -1}
        },
        {
            "$group": {
                "_id": "$conversation_id",
                "last_message": {"$first": "$$ROOT"},
                "unread_count": {
                    "$sum": {
                        "$cond": [
                            {
                                "$and": [
                                    {"$eq": ["$receiver_id", current_user_id]},
                                    {"$eq": ["$read", False]}
                                ]
                            },
                            1,
                            0
                        ]
                    }
                }
            }
        },
        {
            "$sort": {"last_message.timestamp": -1}
        }
    ]
    
    conversations = await db.messages.aggregate(pipeline).to_list(length=50)
    
    # Enrich with user data
    result = []
    for conv in conversations:
        last_msg = conv["last_message"]
        
        # Determine other user
        other_user_id = (
            last_msg["receiver_id"] if last_msg["sender_id"] == current_user_id
            else last_msg["sender_id"]
        )
        
        # Get other user info
        other_user = await db.users.find_one({"_id": ObjectId(other_user_id)})
        
        if other_user:
            result.append({
                "conversation_id": conv["_id"],
                "other_user": {
                    "id": str(other_user["_id"]),
                    "username": other_user["username"],
                    "full_name": other_user["full_name"],
                    "profile_picture": other_user.get("profile_picture")
                },
                "last_message": {
                    "content": last_msg["content"],
                    "timestamp": last_msg["timestamp"],
                    "sender_id": last_msg["sender_id"]
                },
                "unread_count": conv["unread_count"]
            })
    
    return result

@router.post("/conversation/analyze", response_model=ConversationState)
async def analyze_conversation(
    request_data: ConversationAnalysisRequest,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Analyze conversation state
    
    Backend computation of conversation state from stored signals.
    This is DETERMINISTIC logic, not AI-driven.
    """
    conversation_id = request_data.conversation_id
    
    # Verify user is part of conversation
    message = await db.messages.find_one({
        "conversation_id": conversation_id,
        "$or": [
            {"sender_id": str(current_user["_id"])},
            {"receiver_id": str(current_user["_id"])}
        ]
    })
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied"
        )
    
    # Compute conversation state (backend deterministic logic)
    state = await conversation_intelligence.compute_conversation_state(conversation_id)
    
    return ConversationState(**state)

@router.get("/conversation/state/{conversation_id}", response_model=ConversationState)
async def get_conversation_state(
    conversation_id: str,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get current conversation state"""
    # Verify user is part of conversation
    message = await db.messages.find_one({
        "conversation_id": conversation_id,
        "$or": [
            {"sender_id": str(current_user["_id"])},
            {"receiver_id": str(current_user["_id"])}
        ]
    })
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied"
        )
    
    # Get stored state
    state = await db.conversation_states.find_one({
        "conversation_id": conversation_id
    })
    
    if not state:
        # Compute if doesn't exist
        state = await conversation_intelligence.compute_conversation_state(conversation_id)
    
    return ConversationState(**state)
