from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import time
import ssl
import uvicorn
from app.config import settings
from app.database import connect_to_mongo, close_mongo_connection
from app.routes import auth, posts, messages, ai, ml, users
from app.waf import WAFMiddleware
from app.size_limiter import RequestSizeLimiter
from app.secure_logging import SecureLoggingMiddleware

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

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


import os
from app.mtls_middleware import MTLSMiddleware


# Create FastAPI app
app = FastAPI(
    title="AI-Augmented Social Media Platform",
    description="Production-grade backend for dual-feed social platform with AI assistance, ML recommendations, real-time messaging, and secure session management",
    version="2.1.0",
    lifespan=lifespan
)

app.add_middleware(SecureLoggingMiddleware)  # Add first (logs everything)
#app.add_middleware(WAFMiddleware)            # Check for attacks
app.add_middleware(RequestSizeLimiter)       # Limit request size


# Add mTLS middleware for gateway port only (port 8001)
# The middleware checks for ENABLE_MTLS environment variable
#enable_mtls = os.getenv("ENABLE_MTLS", "false").lower() == "true"
#if enable_mtls:
#    logger.info("🔒 mTLS middleware ENABLED - Client certificates required")
#    app.add_middleware(
#        MTLSMiddleware,
#        ca_cert_path="certs/ca.crt",
#        enabled=True
#    )
#else:
#    logger.info("🔓 mTLS middleware DISABLED - No client certificates required")

# CORS Configuration (Security: Explicit origins only)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"]
)

# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests with timing"""
    start_time = time.time()
    
    # Log request
    logger.info(f"Request: {request.method} {request.url.path}")
    
    # Process request
    response = await call_next(request)
    
    # Log response time
    process_time = time.time() - start_time
    logger.info(f"Completed in {process_time:.3f}s - Status: {response.status_code}")
    
    # Add timing header
    response.headers["X-Process-Time"] = str(process_time)
    
    return response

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

# Include routers
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(posts.router)
app.include_router(messages.router)
app.include_router(ai.router)
app.include_router(ml.router)

# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with comprehensive API information"""
    return {
        "name": "AI-Augmented Social Media Platform API",
        "version": "2.1.0",
        "status": "operational",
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
            "Robust security (JWT, rate limiting, brute-force protection, token blacklisting)"
        ],
        "endpoints": {
            "auth": {
                "base": "/auth",
                "available": [
                    "POST /auth/register - Register new user",
                    "POST /auth/login - Login user",
                    "POST /auth/logout - Logout current device (NEW)",
                    "POST /auth/logout-all - Logout all devices (NEW)",
                    "POST /auth/refresh - Refresh access token",
                    "GET /auth/me - Get current user profile"
                ]
            },
            "users": {
                "base": "/users",
                "available": [
                    "POST /users/set-mode - Switch between public/anonymous mode",
                    "GET /users/mode - Get current active mode",
                    "GET /users/profile/{user_id} - View public profile",
                    "PUT /users/profile - Update own profile"
                ]
            },
            "posts": {
                "base": "/posts",
                "available": [
                    "POST /posts - Create new post",
                    "GET /posts/{post_id} - Get post by ID",
                    "POST /posts/{post_id}/like - Like/unlike post",
                    "POST /posts/{post_id}/comments - Add comment",
                    "GET /posts/user/{user_id} - Get user's posts"
                ]
            },
            "feeds": {
                "base": "/feed",
                "available": [
                    "GET /feed/public - Public feed",
                    "GET /feed/anonymous - Anonymous feed",
                    "GET /feed/unified - Mode-aware unified feed"
                ]
            },
            "messages": {
                "base": "/messages",
                "available": [
                    "POST /messages/send - Send message",
                    "GET /messages/thread/{user_id} - Get message thread",
                    "GET /messages/conversations - List all conversations",
                    "WS /messages/ws - WebSocket connection for real-time messaging",
                    "GET /messages/online-users - Get currently online users"
                ]
            },
            "ai_assistance": {
                "base": "/ai",
                "available": [
                    "POST /ai/assist - Get AI chat assistance",
                    "POST /ai/analyze-sentiment - Analyze message sentiment"
                ]
            },
            "ml_recommendations": {
                "base": "/ml",
                "available": [
                    "GET /ml/recommendations - Get personalized post recommendations",
                    "POST /ml/track-interaction - Track user interaction for learning"
                ]
            }
        },
        "websocket": {
            "url": "wss://api.veilapp.site/messages/ws?token=<access_token>",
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
                "IP-independent authentication"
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
            "Mode-aware unified feed"
        ]
    }

# Health check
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
