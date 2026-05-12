from fastapi import APIRouter, Depends, HTTPException, status, WebSocket, WebSocketDisconnect, Query
from typing import List
from datetime import datetime
from app.models import MessageSend, MessageResponse, ConversationAnalysisRequest, ConversationState
from app.auth import get_current_user, verify_token
from app.database import get_database
from app.conversation_intelligence import conversation_intelligence
from app.websocket_manager import manager
from bson import ObjectId
import hashlib
import logging
import json
from app.websocket_rate_limiter import ws_rate_limiter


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
    Send a message. Supports plain text, shared posts, or both.

    Conversation Intelligence Pipeline (text messages only):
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

    # Validate and fetch shared post if provided
    post_dict = None
    if message_data.post_id:
        if not ObjectId.is_valid(message_data.post_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid post_id"
            )
        post_doc = await db.posts.find_one({"_id": ObjectId(message_data.post_id)})
        if not post_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Shared post not found"
            )
        post_dict = {
            "id": str(post_doc["_id"]),
            "content": post_doc.get("content", ""),
            "media_urls": post_doc.get("media_urls", []),
            "is_anonymous": post_doc.get("is_anonymous", False),
            "likes_count": post_doc.get("likes_count", 0),
            "comments_count": post_doc.get("comments_count", 0),
            "created_at": post_doc["created_at"].isoformat(),
        }

    # Generate conversation ID
    conversation_id = generate_conversation_id(sender_id, receiver_id)

    # Create message document
    now = datetime.utcnow()
    message_doc = {
        "conversation_id": conversation_id,
        "sender_id": sender_id,
        "receiver_id": receiver_id,
        "content": message_data.content,
        "post_id": message_data.post_id,
        "timestamp": now,
        "read": False,
    }

    result = await db.messages.insert_one(message_doc)

    # Conversation intelligence pipeline — text messages only
    signals = []
    if message_data.content:
        signals = await conversation_intelligence.process_message(
            conversation_id=conversation_id,
            message=message_data.content
        )

    logger.info(
        "Message sent from %s to %s (post_id=%s, signals=%s)",
        sender_id, receiver_id, message_data.post_id,
        [s.signal for s in signals]
    )

    ws_payload = {
        "id": str(result.inserted_id),
        "conversation_id": conversation_id,
        "sender_id": sender_id,
        "receiver_id": receiver_id,
        "content": message_data.content,
        "type": "post_share" if message_data.post_id else "message",
        "post_id": message_data.post_id,
        "post": post_dict,
        "timestamp": now.isoformat(),
        "read": False,
    }

    # Real-time delivery via WebSocket
    if manager.is_user_online(receiver_id):
        await manager.send_personal_message(
            message={"type": "new_message", "data": ws_payload},
            user_id=receiver_id
        )
        logger.info("Message delivered to %s via WebSocket", receiver_id)

    return MessageResponse(
        id=str(result.inserted_id),
        conversation_id=conversation_id,
        sender_id=sender_id,
        receiver_id=receiver_id,
        content=message_data.content,
        post_id=message_data.post_id,
        post=post_dict,
        timestamp=now,
        read=False,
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

    # Batch-fetch profile pictures for both participants
    participant_ids = [ObjectId(current_user_id), ObjectId(other_user_id)]
    user_docs = await db.users.find(
        {"_id": {"$in": participant_ids}},
        {"_id": 1, "profile_picture": 1}
    ).to_list(length=2)
    profile_pic_map = {str(u["_id"]): u.get("profile_picture") for u in user_docs}

    # Batch-fetch any shared posts referenced in this thread
    post_ids = list({
        msg["post_id"] for msg in messages
        if msg.get("post_id") and ObjectId.is_valid(msg["post_id"])
    })
    post_map: dict = {}
    if post_ids:
        cursor = db.posts.find({"_id": {"$in": [ObjectId(pid) for pid in post_ids]}})
        post_docs = await cursor.to_list(length=len(post_ids))
        for p in post_docs:
            post_map[str(p["_id"])] = {
                "id": str(p["_id"]),
                "content": p.get("content", ""),
                "media_urls": p.get("media_urls", []),
                "is_anonymous": p.get("is_anonymous", False),
                "likes_count": p.get("likes_count", 0),
                "comments_count": p.get("comments_count", 0),
                "created_at": p["created_at"].isoformat(),
            }

    return [
        MessageResponse(
            id=str(msg["_id"]),
            conversation_id=msg["conversation_id"],
            sender_id=msg["sender_id"],
            receiver_id=msg["receiver_id"],
            content=msg.get("content"),
            type=(
                "story_reply" if msg.get("story_id")
                else "post_share" if msg.get("post_id")
                else "message"
            ),
            post_id=msg.get("post_id"),
            post=post_map.get(msg["post_id"]) if msg.get("post_id") else None,
            story_id=msg.get("story_id"),
            story_reply_id=msg.get("story_reply_id"),
            sender_profile_picture=profile_pic_map.get(msg["sender_id"]),
            timestamp=msg["timestamp"],
            read=msg.get("read", False),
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
                    "content": last_msg.get("content"),
                    "timestamp": last_msg["timestamp"],
                    "sender_id": last_msg["sender_id"],
                    "story_id": last_msg.get("story_id"),
                    "post_id": last_msg.get("post_id"),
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


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(..., description="JWT access token for authentication")
):
    """
    WebSocket endpoint for real-time messaging with security protections
    
    Connection URL: wss://api.veilapp.site/messages/ws?token=<access_token>
    
    Security Features:
    - Connection limit: 5 concurrent connections per user
    - Message rate limit: 60 messages/minute (burst: 70)
    - JWT authentication required
    - Account lock check
    
    Message Types:
    
    1. Client -> Server:
       {"type": "typing", "receiver_id": "user_id", "is_typing": true}
       {"type": "ping"}
       {"type": "mark_read", "conversation_id": "..."}
    
    2. Server -> Client:
       {"type": "connected", "user_id": "...", "message": "..."}
       {"type": "new_message", "data": {...}}
       {"type": "typing_indicator", "sender_id": "user_id", "is_typing": true}
       {"type": "user_status", "user_id": "user_id", "online": true}
       {"type": "pong"}
       {"type": "error", "message": "Rate limit exceeded"}
       {"type": "read_confirmed", "conversation_id": "..."}
    """
    user_id = None
    
    # ═══════════════════════════════════════════════════════
    # AUTHENTICATION (SECURITY)
    # ═══════════════════════════════════════════════════════
    try:
        from jose import jwt
        from app.config import settings
        from bson import ObjectId
        from datetime import datetime
        
        # Decode token without blacklist check (WebSocket needs this)
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        
        # Verify token type
        if payload.get("type") != "access":
            raise Exception("Invalid token type")
        
        user_id = payload.get("sub")
        
        if not user_id:
            raise Exception("Invalid token payload")
        
        # Verify user exists in database
        db = get_database()
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        
        if not user:
            raise Exception("User not found")
        
        # Check if account is locked
        if user.get("locked_until") and user["locked_until"] > datetime.utcnow():
            raise Exception("Account locked")
        
        logger.info(f"WebSocket authentication successful for user {user_id}")
        
    except Exception as e:
        logger.error(f"WebSocket authentication failed: {e}")
        await websocket.close(code=1008, reason="Authentication failed")
        return
    
    # ═══════════════════════════════════════════════════════
    # CHECK CONNECTION LIMIT (SECURITY)
    # ═══════════════════════════════════════════════════════
    if not ws_rate_limiter.check_connection_limit(user_id):
        await websocket.close(code=1008, reason="Too many connections")
        logger.warning(f"User {user_id} rejected: connection limit exceeded")
        return
    
    # Accept connection
    await websocket.accept()
    
    # ═══════════════════════════════════════════════════════
    # REGISTER CONNECTION (SECURITY)
    # ═══════════════════════════════════════════════════════
    ws_rate_limiter.register_connection(user_id)
    
    # Connect to manager
    await manager.connect(websocket, user_id)
    
    try:
        # Send connection confirmation
        await websocket.send_json({
            "type": "connected",
            "user_id": user_id,
            "message": "WebSocket connection established",
            "timestamp": datetime.utcnow().isoformat()
        })
        
        # Main message loop
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            
            # ═══════════════════════════════════════════════════════
            # CHECK MESSAGE RATE LIMIT (SECURITY)
            # ═══════════════════════════════════════════════════════
            if not ws_rate_limiter.check_message_rate(user_id):
                await websocket.send_json({
                    "type": "error",
                    "message": "Rate limit exceeded. Please slow down.",
                    "timestamp": datetime.utcnow().isoformat()
                })
                continue  # Skip processing this message
            
            try:
                message = json.loads(data)
                message_type = message.get("type")
                
                # Handle typing indicator
                if message_type == "typing":
                    receiver_id = message.get("receiver_id")
                    is_typing = message.get("is_typing", True)
                    
                    if receiver_id:
                        await manager.send_typing_indicator(
                            sender_id=user_id,
                            receiver_id=receiver_id,
                            is_typing=is_typing
                        )
                
                # Handle ping/pong for connection health check
                elif message_type == "ping":
                    await websocket.send_json({
                        "type": "pong",
                        "timestamp": datetime.utcnow().isoformat()
                    })
                
                # Handle mark as read
                elif message_type == "mark_read":
                    conversation_id = message.get("conversation_id")
                    if conversation_id:
                        db = get_database()
                        await db.messages.update_many(
                            {
                                "conversation_id": conversation_id,
                                "receiver_id": user_id,
                                "read": False
                            },
                            {"$set": {"read": True}}
                        )
                        
                        # Confirm to sender
                        await websocket.send_json({
                            "type": "read_confirmed",
                            "conversation_id": conversation_id,
                            "timestamp": datetime.utcnow().isoformat()
                        })
                
                else:
                    logger.warning(f"Unknown message type: {message_type}")
            
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON from user {user_id}: {data}")
            except Exception as e:
                logger.error(f"Error processing WebSocket message: {e}")
    
    except WebSocketDisconnect:
        logger.info(f"User {user_id} disconnected from WebSocket")
    except Exception as e:
        logger.error(f"WebSocket error for user {user_id}: {e}")
    finally:
        # ═══════════════════════════════════════════════════════
        # CLEANUP ON DISCONNECT (SECURITY)
        # ═══════════════════════════════════════════════════════
        if user_id:
            # Unregister from rate limiter
            ws_rate_limiter.unregister_connection(user_id)
            
            # Disconnect from manager
            manager.disconnect(websocket, user_id)
            
            # Notify contacts that user went offline (if no other connections)
            if not manager.is_user_online(user_id):
                await manager.broadcast_online_status(user_id, online=False)

@router.get("/online-users")
async def get_online_users(
    current_user = Depends(get_current_user)
):
    """Get list of currently online users"""
    return {
        "online_users": manager.get_online_users(),
        "count": len(manager.get_online_users())
    }