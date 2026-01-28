from fastapi import WebSocket, WebSocketDisconnect
from typing import Dict, Set
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class ConnectionManager:
    """
    Manages WebSocket connections for real-time messaging
    
    Features:
    - One-to-one messaging
    - Multiple device support (user can be connected from multiple devices)
    - Message delivery confirmation
    - Typing indicators
    - Online status
    """
    
    def __init__(self):
        # user_id -> Set of WebSocket connections
        self.active_connections: Dict[str, Set[WebSocket]] = {}
        
        # Track online users
        self.online_users: Set[str] = set()
    
    async def connect(self, websocket: WebSocket, user_id: str):
        """Accept WebSocket connection and track user"""
        await websocket.accept()
        
        # Add connection to user's connection set
        if user_id not in self.active_connections:
            self.active_connections[user_id] = set()
        
        self.active_connections[user_id].add(websocket)
        self.online_users.add(user_id)
        
        logger.info(f"User {user_id} connected via WebSocket. Total connections: {len(self.active_connections[user_id])}")
        
        # Notify user's contacts that they're online
        await self.broadcast_online_status(user_id, online=True)
    
    def disconnect(self, websocket: WebSocket, user_id: str):
        """Remove WebSocket connection and update user status"""
        if user_id in self.active_connections:
            self.active_connections[user_id].discard(websocket)
            
            # If user has no more connections, mark as offline
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
                self.online_users.discard(user_id)
                
                logger.info(f"User {user_id} disconnected and marked offline")
            else:
                logger.info(f"User {user_id} disconnected from one device. Remaining connections: {len(self.active_connections[user_id])}")
    
    async def send_personal_message(self, message: dict, user_id: str):
        """
        Send message to all of a user's active connections
        
        Args:
            message: Message data as dict
            user_id: Target user ID
        """
        if user_id in self.active_connections:
            # Send to all user's devices
            disconnected = set()
            
            for connection in self.active_connections[user_id]:
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.error(f"Error sending message to {user_id}: {e}")
                    disconnected.add(connection)
            
            # Clean up failed connections
            for conn in disconnected:
                self.active_connections[user_id].discard(conn)
    
    async def broadcast_online_status(self, user_id: str, online: bool):
        """
        Notify all connected users about online status change
        
        In a production app, you'd only notify the user's contacts,
        but for simplicity, we broadcast to all
        """
        status_message = {
            "type": "user_status",
            "user_id": user_id,
            "online": online,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Send to all connected users
        for uid in list(self.active_connections.keys()):
            if uid != user_id:  # Don't send to self
                await self.send_personal_message(status_message, uid)
    
    async def send_typing_indicator(self, sender_id: str, receiver_id: str, is_typing: bool):
        """Send typing indicator to receiver"""
        typing_message = {
            "type": "typing_indicator",
            "sender_id": sender_id,
            "is_typing": is_typing,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.send_personal_message(typing_message, receiver_id)
    
    def is_user_online(self, user_id: str) -> bool:
        """Check if user is currently online"""
        return user_id in self.online_users
    
    def get_online_users(self) -> list:
        """Get list of all online users"""
        return list(self.online_users)

# Global connection manager instance
manager = ConnectionManager()