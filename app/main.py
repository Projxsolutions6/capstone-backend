from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import time
import ssl
import uvicorn
import os


class LoggingMiddleware:
    """Pure ASGI request logging middleware — avoids BaseHTTPMiddleware stacking bug."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start_time = time.time()
        method = scope.get("method", "")
        path = scope.get("path", "")
        _logger = logging.getLogger("app.main")
        _logger.info(f"Request: {method} {path}")

        status_code = [None]

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status_code[0] = message["status"]
                process_time = time.time() - start_time
                headers = list(message.get("headers", []))
                headers.append((b"x-process-time", f"{process_time:.6f}".encode()))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_wrapper)
        process_time = time.time() - start_time
        _logger.info(f"Completed in {process_time:.3f}s - Status: {status_code[0]}")


from app.config import settings
from app.database import connect_to_mongo, close_mongo_connection
from app.routes import auth, posts, messages, ai, ml, users, stories, security, cyan
from app.waf import WAFMiddleware
from app.size_limiter import RequestSizeLimiter
from app.secure_logging import SecureLoggingMiddleware

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ✅ Detect if running as gateway (port 8001)
# This allows same codebase to work for both ports
GATEWAY_MODE = os.getenv("GATEWAY_MODE", "false").lower() == "true"
API_PREFIX = "/api" if GATEWAY_MODE else ""

if GATEWAY_MODE:
    logger.info("🔀 GATEWAY MODE: Routes mounted at /api/*")
else:
    logger.info("📡 BACKEND MODE: Routes mounted at /*")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""
    # Startup
    logger.info("Starting application...")
    await connect_to_mongo()
    logger.info("Application started successfully")

    yield

    # Shutdown
    logger.info("Shutting down application...")
    await close_mongo_connection()
    logger.info("Application shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="AI-Augmented Social Media Platform",
    description=(
        "Production-grade backend for dual-feed social platform with AI assistance, "
        "ML recommendations, real-time messaging, ephemeral stories, URL safety validation, "
        "scam detection, and secure session management"
    ),
    version="2.2.0",
    lifespan=lifespan
)

app.add_middleware(LoggingMiddleware)        # Outermost: timing + request log
app.add_middleware(SecureLoggingMiddleware)  # Sensitive data guard
app.add_middleware(WAFMiddleware)            # Attack pattern detection
app.add_middleware(RequestSizeLimiter)       # Payload size limit


# ✅ Add mTLS middleware for GATEWAY MODE ONLY (port 8001)
# Backend (port 8000) NEVER uses mTLS - import only when needed
if GATEWAY_MODE:
    enable_mtls = os.getenv("MTLS_ENABLED", "false").lower() == "true"
    ca_cert_path = os.getenv("CA_CERT_PATH", "/home/ubuntu/backend/capstone-backend/certs/ca-cert.pem")
    
    if enable_mtls:
        # Import mTLS middleware only for gateway mode
        from app.mtls_middleware import MTLSMiddleware
        
        logger.info(f"🔒 mTLS middleware ENABLED - Client certificates required")
        logger.info(f"🔒 Using CA certificate: {ca_cert_path}")
        app.add_middleware(
            MTLSMiddleware,
            ca_cert_path=ca_cert_path,
            enabled=True
        )
    else:
        logger.info("🔓 mTLS middleware DISABLED - No client certificates required")
else:
    logger.info("📡 BACKEND MODE - mTLS NOT enabled (public API, no certificates needed)")


# CORS Configuration (Security: Explicit origins only)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"]
)

# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle unexpected errors gracefully"""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "Internal server error",
            "type": "internal_error"
        }
    )

# ✅ Include routers with conditional prefix
# Port 8000 (backend): Routes at /*
# Port 8001 (gateway): Routes at /api/*
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(users.router, prefix=API_PREFIX)
app.include_router(posts.router, prefix=API_PREFIX)
app.include_router(messages.router, prefix=API_PREFIX)
app.include_router(ai.router, prefix=API_PREFIX)
app.include_router(ml.router, prefix=API_PREFIX)
app.include_router(stories.router, prefix=API_PREFIX)
app.include_router(security.router, prefix=API_PREFIX)
app.include_router(cyan.router, prefix=API_PREFIX)

# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with comprehensive API information"""
    return {
        "name": "AI-Augmented Social Media Platform API",
        "version": "2.1.0",
        "status": "operational",
        "mode": "gateway" if GATEWAY_MODE else "backend",
        "api_prefix": API_PREFIX or "/",
        "features": [
            "Dual-feed system (public + anonymous)",
            "Mode-aware unified feed with ML ranking",
            "Conversation intelligence with signal classification",
            "AI-powered chat assistance (opt-in)",
            "ML-driven content recommendation",
            "Privacy-preserving anonymous posting",
            "Caribbean dialect support (Patois)",
            "Real-time messaging via WebSocket",
            "Secure logout with token revocation",
            "Multi-device session management",
            "Robust security (JWT, rate limiting, brute-force protection, token blacklisting)",
            "Stories (text, photo, video — 24-hour expiry)",
            "URL safety validation (local blacklist + Google Safe Browsing)",
            "Scam & phishing pattern detection",
            "Social engineering detection (financial fraud, impersonation, romance scam)",
            "Verified account badges",
        ],
        "endpoints": {
            "auth": {
                "base": f"{API_PREFIX}/auth",
                "available": [
                    f"POST {API_PREFIX}/auth/register - Register new user",
                    f"POST {API_PREFIX}/auth/login - Login user",
                    f"POST {API_PREFIX}/auth/logout - Logout current device",
                    f"POST {API_PREFIX}/auth/logout-all - Logout all devices",
                    f"POST {API_PREFIX}/auth/refresh - Refresh access token",
                    f"GET {API_PREFIX}/auth/me - Get current user profile"
                ]
            },
            "users": {
                "base": f"{API_PREFIX}/users",
                "available": [
                    f"POST {API_PREFIX}/users/set-mode - Switch between public/anonymous mode",
                    f"GET {API_PREFIX}/users/mode - Get current active mode",
                    f"GET {API_PREFIX}/users/profile/{{user_id}} - View public profile",
                    f"PUT {API_PREFIX}/users/profile - Update own profile"
                ]
            },
            "posts": {
                "base": f"{API_PREFIX}/posts",
                "available": [
                    f"POST {API_PREFIX}/posts - Create new post",
                    f"GET {API_PREFIX}/posts/{{post_id}} - Get post by ID",
                    f"POST {API_PREFIX}/posts/{{post_id}}/like - Like/unlike post",
                    f"POST {API_PREFIX}/posts/{{post_id}}/comments - Add comment",
                    f"GET {API_PREFIX}/posts/user/{{user_id}} - Get user's posts"
                ]
            },
            "feeds": {
                "base": f"{API_PREFIX}/feed",
                "available": [
                    f"GET {API_PREFIX}/feed/public - Public feed",
                    f"GET {API_PREFIX}/feed/anonymous - Anonymous feed",
                    f"GET {API_PREFIX}/feed/unified - Mode-aware unified feed"
                ]
            },
            "messages": {
                "base": f"{API_PREFIX}/messages",
                "available": [
                    f"POST {API_PREFIX}/messages/send - Send message",
                    f"GET {API_PREFIX}/messages/thread/{{user_id}} - Get message thread",
                    f"GET {API_PREFIX}/messages/conversations - List all conversations",
                    f"WS {API_PREFIX}/messages/ws - WebSocket connection for real-time messaging",
                    f"GET {API_PREFIX}/messages/online-users - Get currently online users"
                ]
            },
            "ai_assistance": {
                "base": f"{API_PREFIX}/ai",
                "available": [
                    f"POST {API_PREFIX}/ai/assist - Get AI chat assistance",
                    f"POST {API_PREFIX}/ai/analyze-sentiment - Analyze message sentiment"
                ]
            },
            "ml_recommendations": {
                "base": f"{API_PREFIX}/ml",
                "available": [
                    f"GET {API_PREFIX}/ml/recommendations - Get personalized post recommendations",
                    f"POST {API_PREFIX}/ml/track-interaction - Track user interaction for learning"
                ]
            }
        },
        "websocket": {
            "url": f"wss://api.veilapp.site{API_PREFIX}/messages/ws?token=<access_token>",
            "authentication": "Query parameter with JWT access token",
            "features": [
                "Real-time message delivery",
                "Typing indicators",
                "Online/offline status updates",
                "Read receipts",
                "Multi-device support",
                "Automatic reconnection handling"
            ]
        },
        "security": {
            "authentication": "JWT Bearer tokens",
            "token_expiry": {
                "access_token": "30 minutes",
                "refresh_token": "7 days"
            },
            "logout_mechanism": "Token blacklisting with automatic TTL cleanup",
            "features": [
                "Password hashing (bcrypt)",
                "Brute force protection with exponential backoff",
                "Account lockout after failed attempts",
                "Token versioning for multi-device logout",
                "Token blacklist with MongoDB TTL index",
                "Rate limiting per endpoint",
                "IP-independent authentication",
                "mTLS client certificate validation (gateway mode)"
            ]
        },
        "documentation": "/docs",
        "health_check": "/health",
        "new_in_v2_1": [
            "POST /auth/logout - Single device logout",
            "POST /auth/logout-all - Multi-device logout",
            "Token blacklist with automatic cleanup",
            "Token versioning for session management",
            "WebSocket real-time messaging",
            "Mode-aware unified feed",
            "mTLS security for gateway"
        ],
        "new_in_v2_2": [
            "POST /stories - Create story (text/photo/video, 24h expiry)",
            "POST /stories/upload-media - Upload story photo or video",
            "GET /stories/feed - Stories from followed users (grouped)",
            "GET /stories/my - Own stories",
            "GET /stories/{id} - Single story",
            "DELETE /stories/{id} - Delete own story",
            "POST /stories/{id}/view - Record story view",
            "POST /stories/{id}/react - React to story",
            "GET /stories/{id}/viewers - Story viewer list",
            "GET /security/check-url - URL safety check (blacklist + Safe Browsing)",
            "POST /security/scan-content - Scan text for URLs + scam patterns",
            "GET /security/url-warning-info - Threat type explanations",
            "PATCH /users/{id}/verify - Grant/revoke verified badge (admin)",
            "Enhanced moderation: scam + phishing indicators",
            "Scam/social-engineering detection on all story/post content"
        ]
    }

# Health check - conditional route based on mode
if GATEWAY_MODE:
    @app.get("/api/health")
    async def health_check():
        """Detailed health check"""
        from app.database import db

        # Check database connection
        try:
            await db.client.admin.command('ping')
            db_status = "healthy"
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            db_status = "unhealthy"

        return {
            "status": "healthy" if db_status == "healthy" else "degraded",
            "database": db_status,
            "environment": settings.ENVIRONMENT,
            "mode": "gateway",
            "api_prefix": "/api",
            "mtls_enabled": os.getenv("MTLS_ENABLED", "false").lower() == "true",
            "timestamp": time.time()
        }
else:
    @app.get("/health")
    async def health_check():
        """Detailed health check"""
        from app.database import db

        # Check database connection
        try:
            await db.client.admin.command('ping')
            db_status = "healthy"
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            db_status = "unhealthy"

        return {
            "status": "healthy" if db_status == "healthy" else "degraded",
            "database": db_status,
            "environment": settings.ENVIRONMENT,
            "mode": "backend",
            "api_prefix": "/",
            "timestamp": time.time()
        }

# This is only used when running directly with `python app/main.py`
# In production, uvicorn is started by systemd without SSL (Cloudflare handles TLS)
if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.ENVIRONMENT == "development"
    )