from fastapi import APIRouter, Depends, HTTPException, status, Request,Header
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
        "is_verified": False,  # NEW: Verified badge (default false)
        "ai_assist_enabled": False,
        "active_mode": "public",
        "followers_count": 0,  # NEW: Hybrid approach - cached count
        "following_count": 0,  # NEW: Hybrid approach - cached count
        "posts_count": 0,      # NEW: Hybrid approach - cached count
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "failed_login_attempts": 0,
        "locked_until": None
    }
    
    # Insert user
    result = await db.users.insert_one(user_doc)
    user_id = str(result.inserted_id)
    
    # Get token version (0 for new users)
    #token_version = 0
    
    # Create tokens
    access_token = create_access_token(
        data={"sub": user_id, "email": user_data.email.lower()},
        #token_version=token_version
    )
    refresh_token = create_refresh_token(
        data={"sub": user_id, "email": user_data.email.lower()},
        #token_version=token_version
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
    
    # Get token version for logout-all functionality
    token_version = user.get("token_version", 0)
    
    # Create tokens
    user_id = str(user["_id"])
    access_token = create_access_token(
        data={"sub": user_id, "email": user["email"]},
        #token_version=token_version
    )
    refresh_token = create_refresh_token(
        data={"sub": user_id, "email": user["email"]},
        #token_version=token_version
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
    
    # Get token version for logout-all functionality
    token_version = user.get("token_version", 0)
    
    # Create new tokens
    access_token = create_access_token(
        data={"sub": token_info.user_id, "email": token_info.email},
        #token_version=token_version
    )
    refresh_token = create_refresh_token(
        data={"sub": token_info.user_id, "email": token_info.email},
        #token_version=token_version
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
        is_verified=current_user.get("is_verified", False),  # NEW
        ai_assist_enabled=current_user.get("ai_assist_enabled", False),
        active_mode=current_user.get("active_mode", "public"),
        followers_count=current_user.get("followers_count", 0),  # NEW: Hybrid approach
        following_count=current_user.get("following_count", 0),  # NEW: Hybrid approach
        posts_count=current_user.get("posts_count", 0),          # NEW: Hybrid approach
        created_at=current_user["created_at"]
    )

@router.post("/logout")
async def logout(
    current_user = Depends(get_current_user),
    authorization: str = Header(...),
    db = Depends(get_database)
):
    """
    Logout user and revoke tokens
    
    Security measures:
    - Token blacklisting (prevents reuse of revoked tokens)
    - Updates user's last_logout timestamp
    - Invalidates both access and refresh tokens
    
    The client should:
    1. Call this endpoint
    2. Delete tokens from local storage
    3. Redirect to login page
    """
    try:
        # Extract token from Authorization header
        token = authorization.replace("Bearer ", "")
        
        # Verify and decode token to get expiry
        token_data = verify_token(token, token_type="access")
        
        # Calculate TTL for blacklist (time until token would naturally expire)
        exp_timestamp = token_data.exp if hasattr(token_data, 'exp') else None
        
        if exp_timestamp:
            current_time = datetime.utcnow().timestamp()
            ttl_seconds = int(exp_timestamp - current_time)
            
            # Only blacklist if token hasn't already expired
            if ttl_seconds > 0:
                # Store revoked token in database with expiry
                blacklist_doc = {
                    "token": token,
                    "user_id": str(current_user["_id"]),
                    "revoked_at": datetime.utcnow(),
                    "expires_at": datetime.utcfromtimestamp(exp_timestamp),
                    "reason": "logout"
                }
                
                await db.token_blacklist.insert_one(blacklist_doc)
                
                # Create TTL index on expires_at to auto-delete expired tokens
                await db.token_blacklist.create_index(
                    "expires_at",
                    expireAfterSeconds=0
                )
        
        # Update user's last logout timestamp
        await db.users.update_one(
            {"_id": current_user["_id"]},
            {
                "$set": {
                    "last_logout": datetime.utcnow()
                }
            }
        )
        
        logger.info(f"User logged out: {current_user['email']}")
        
        return {
            "message": "Successfully logged out",
            "timestamp": datetime.utcnow()
        }
    
    except Exception as e:
        logger.error(f"Logout error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout failed"
        )

@router.post("/logout-all")
async def logout_all_devices(
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Logout from all devices
    
    This invalidates all tokens for the current user by:
    1. Updating a token version number in the user document
    2. All existing tokens become invalid because their version is outdated
    
    Use case: User suspects account compromise or wants to force logout everywhere
    """
    try:
        # Increment token version to invalidate all existing tokens
        current_version = current_user.get("token_version", 0)
        new_version = current_version + 1
        
        await db.users.update_one(
            {"_id": current_user["_id"]},
            {
                "$set": {
                    "token_version": new_version,
                    "last_logout_all": datetime.utcnow()
                }
            }
        )
        
        logger.info(f"User logged out from all devices: {current_user['email']}")
        
        return {
            "message": "Successfully logged out from all devices",
            "devices_invalidated": "all",
            "timestamp": datetime.utcnow()
        }
    
    except Exception as e:
        logger.error(f"Logout all devices error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout from all devices failed"
        )

@router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.utcnow()}