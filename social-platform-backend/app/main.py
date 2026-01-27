from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import time

from app.config import settings
from app.database import connect_to_mongo, close_mongo_connection
from app.routes import auth, posts, messages, ai, ml, users, content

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

# Create FastAPI app
app = FastAPI(
    title="AI-Augmented Social Media Platform",
    description="Production-grade backend for dual-feed social platform with AI assistance, ML recommendations, and intelligent content generation",
    version="2.0.0",
    lifespan=lifespan
)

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
app.include_router(content.router)  # NEW: Content generation endpoints

# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "name": "AI-Augmented Social Media Platform API",
        "version": "2.0.0",
        "status": "operational",
        "features": [
            "Dual-feed system (public + anonymous)",
            "AI-powered content styling and image generation",  # NEW
            "Intelligent post preview with multiple style options",  # NEW
            "Conversation intelligence with signal classification",
            "AI-powered chat assistance (opt-in)",
            "ML-driven content recommendation",
            "Privacy-preserving anonymous posting",
            "Caribbean dialect support (Patois)",
            "Robust security (JWT, rate limiting, brute-force protection)"
        ],
        "endpoints": {
            "auth": "/auth",
            "posts": "/posts",
            "feeds": "/feed",
            "messages": "/messages",
            "ai_assistance": "/ai",
            "ml_recommendations": "/ml",
            "content_generation": "/content"  # NEW
        },
        "documentation": "/docs"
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

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.ENVIRONMENT == "development"
    )