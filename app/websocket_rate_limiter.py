# app/middleware/websocket_rate_limiter.py (Backend)

import time
import logging
from collections import defaultdict
from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

class WebSocketRateLimiter:
    """
    Rate limiter for WebSocket connections
    Prevents flooding and abuse
    """
    
    def __init__(
        self,
        messages_per_minute: int = 60,
        burst_allowance: int = 10,
        connection_limit_per_user: int = 5
    ):
        # Messages per minute per user
        self.messages_per_minute = messages_per_minute
        self.burst_allowance = burst_allowance
        
        # Max concurrent connections per user
        self.connection_limit_per_user = connection_limit_per_user
        
        # Track message timestamps: {user_id: [timestamps]}
        self.user_messages = defaultdict(list)
        
        # Track active connections: {user_id: count}
        self.active_connections = defaultdict(int)
    
    def check_connection_limit(self, user_id: str) -> bool:
        """
        Check if user can open another WebSocket connection
        Returns True if allowed, False if limit exceeded
        """
        current_count = self.active_connections[user_id]
        
        if current_count >= self.connection_limit_per_user:
            logger.warning(
                f"WebSocket connection limit exceeded for user {user_id}: "
                f"{current_count}/{self.connection_limit_per_user}"
            )
            return False
        
        return True
    
    def register_connection(self, user_id: str):
        """Register a new WebSocket connection"""
        self.active_connections[user_id] += 1
        logger.info(
            f"WebSocket connected: user {user_id} "
            f"({self.active_connections[user_id]} active)"
        )
    
    def unregister_connection(self, user_id: str):
        """Unregister a closed WebSocket connection"""
        if self.active_connections[user_id] > 0:
            self.active_connections[user_id] -= 1
        
        logger.info(
            f"WebSocket disconnected: user {user_id} "
            f"({self.active_connections[user_id]} remaining)"
        )
    
    def check_message_rate(self, user_id: str) -> bool:
        """
        Check if user can send another message
        Returns True if allowed, False if rate limited
        """
        now = time.time()
        
        # Clean up old timestamps (older than 1 minute)
        self.user_messages[user_id] = [
            ts for ts in self.user_messages[user_id]
            if now - ts < 60
        ]
        
        # Count messages in last minute
        message_count = len(self.user_messages[user_id])
        
        # Check rate limit
        if message_count >= self.messages_per_minute + self.burst_allowance:
            logger.warning(
                f"WebSocket rate limit exceeded for user {user_id}: "
                f"{message_count} messages in last minute"
            )
            return False
        
        # Record this message
        self.user_messages[user_id].append(now)
        return True
    
    def get_user_stats(self, user_id: str) -> dict:
        """Get current rate limiting stats for a user"""
        now = time.time()
        
        # Clean up old timestamps
        self.user_messages[user_id] = [
            ts for ts in self.user_messages[user_id]
            if now - ts < 60
        ]
        
        return {
            "user_id": user_id,
            "messages_last_minute": len(self.user_messages[user_id]),
            "active_connections": self.active_connections[user_id],
            "limit_per_minute": self.messages_per_minute,
            "connection_limit": self.connection_limit_per_user
        }


# Global instance
ws_rate_limiter = WebSocketRateLimiter(
    messages_per_minute=60,      # 60 messages per minute
    burst_allowance=10,          # Allow bursts up to 70 messages
    connection_limit_per_user=5  # Max 5 concurrent connections
)


# Usage in WebSocket endpoint (app/routes/messages.py)
"""
from app.middleware.websocket_rate_limiter import ws_rate_limiter

@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    current_user = Depends(get_current_user_ws)
):
    user_id = str(current_user["_id"])
    
    # Check connection limit
    if not ws_rate_limiter.check_connection_limit(user_id):
        await websocket.close(code=1008, reason="Too many connections")
        return
    
    # Accept connection and register
    await websocket.accept()
    ws_rate_limiter.register_connection(user_id)
    
    try:
        while True:
            # Receive message
            data = await websocket.receive_text()
            
            # Check message rate limit
            if not ws_rate_limiter.check_message_rate(user_id):
                await websocket.send_json({
                    "type": "error",
                    "message": "Rate limit exceeded. Please slow down."
                })
                continue
            
            # Process message normally...
            
    except WebSocketDisconnect:
        ws_rate_limiter.unregister_connection(user_id)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        ws_rate_limiter.unregister_connection(user_id)
"""