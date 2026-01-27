from fastapi import APIRouter, Depends, HTTPException, status, Request
from datetime import datetime, timedelta
from app.models import UserRegister, UserLogin, Token, RefreshTokenRequest, UserProfile
from app.auth import (
    get_password_hash,
    verify_password,
    create_access_token,
    create_refresh_token,
    verify_token,
    get_current_user
)
from app.database import get_database
from app.rate_limiting import check_login_rate_limit, check_general_rate_limit, get_client_ip
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserRegister,
    request: Request,
    db = Depends(get_database)
):
    """
    Register a new user
    
    Security measures:
    - Password hashing with bcrypt
    - Unique email and username validation
    - Rate limiting
    """
    # Rate limiting
    client_ip = await get_client_ip(request)
    await check_general_rate_limit(request, client_ip)
    
    # Check if email exists
    existing_email = await db.users.find_one({"email": user_data.email.lower()})
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Check if username exists
    existing_username = await db.users.find_one({"username": user_data.username.lower()})
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already taken"
        )
    
    # Hash password
    hashed_password = get_password_hash(user_data.password)
    
    # Create user document
    user_doc = {
        "username": user_data.username.lower(),
        "email": user_data.email.lower(),
        "password_hash": hashed_password,
        "full_name": user_data.full_name,
        "bio": None,
        "profile_picture": None,
        "ai_assist_enabled": False,
        "active_mode": "public",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "failed_login_attempts": 0,
        "locked_until": None
    }
    
    # Insert user
    result = await db.users.insert_one(user_doc)
    user_id = str(result.inserted_id)
    
    # Create tokens
    access_token = create_access_token(
        data={"sub": user_id, "email": user_data.email.lower()}
    )
    refresh_token = create_refresh_token(
        data={"sub": user_id, "email": user_data.email.lower()}
    )
    
    logger.info(f"New user registered: {user_data.email}")
    
    return Token(
        access_token=access_token,
        refresh_token=refresh_token
    )

@router.post("/login", response_model=Token)
async def login(
    credentials: UserLogin,
    request: Request,
    db = Depends(get_database)
):
    """
    Login user
    
    Security measures:
    - Rate limiting per email
    - Brute force protection
    - Account lockout after failed attempts
    - Exponential backoff
    """
    # Rate limiting
    await check_login_rate_limit(request, credentials.email.lower())
    
    # Find user
    user = await db.users.find_one({"email": credentials.email.lower()})
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials"
        )
    
    # Check if account is locked
    if user.get("locked_until") and user["locked_until"] > datetime.utcnow():
        time_remaining = (user["locked_until"] - datetime.utcnow()).total_seconds()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account locked. Try again in {int(time_remaining)} seconds"
        )
    
    # Verify password
    if not verify_password(credentials.password, user["password_hash"]):
        # Increment failed attempts
        failed_attempts = user.get("failed_login_attempts", 0) + 1
        
        # Calculate lockout time (exponential backoff)
        lockout_minutes = min(2 ** failed_attempts, 60)  # Max 60 minutes
        locked_until = datetime.utcnow() + timedelta(minutes=lockout_minutes)
        
        # Update user
        await db.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "failed_login_attempts": failed_attempts,
                    "locked_until": locked_until if failed_attempts >= 3 else None
                }
            }
        )
        
        if failed_attempts >= 3:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Too many failed attempts. Account locked for {lockout_minutes} minutes"
            )
        
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials"
        )
    
    # Reset failed attempts on successful login
    await db.users.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "failed_login_attempts": 0,
                "locked_until": None,
                "last_login": datetime.utcnow()
            }
        }
    )
    
    # Create tokens
    user_id = str(user["_id"])
    access_token = create_access_token(
        data={"sub": user_id, "email": user["email"]}
    )
    refresh_token = create_refresh_token(
        data={"sub": user_id, "email": user["email"]}
    )
    
    logger.info(f"User logged in: {user['email']}")
    
    return Token(
        access_token=access_token,
        refresh_token=refresh_token
    )

@router.post("/refresh", response_model=Token)
async def refresh_token(
    token_data: RefreshTokenRequest,
    db = Depends(get_database)
):
    """
    Refresh access token using refresh token
    
    Security: Validates refresh token type and expiry
    """
    # Verify refresh token
    token_info = verify_token(token_data.refresh_token, token_type="refresh")
    
    # Verify user still exists
    user = await db.users.find_one({"_id": ObjectId(token_info.user_id)})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )
    
    # Create new tokens
    access_token = create_access_token(
        data={"sub": token_info.user_id, "email": token_info.email}
    )
    refresh_token = create_refresh_token(
        data={"sub": token_info.user_id, "email": token_info.email}
    )
    
    return Token(
        access_token=access_token,
        refresh_token=refresh_token
    )

@router.get("/me", response_model=UserProfile)
async def get_current_user_profile(
    current_user = Depends(get_current_user)
):
    """Get current user profile"""
    return UserProfile(
        id=str(current_user["_id"]),
        username=current_user["username"],
        email=current_user["email"],
        full_name=current_user["full_name"],
        bio=current_user.get("bio"),
        profile_picture=current_user.get("profile_picture"),
        ai_assist_enabled=current_user.get("ai_assist_enabled", False),
        active_mode=current_user.get("active_mode", "public"),
        created_at=current_user["created_at"]
    )

@router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.utcnow()}
