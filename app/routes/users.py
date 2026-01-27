from fastapi import APIRouter, Depends, HTTPException, status, Request
from datetime import datetime
from app.models import ModeSwitch, PublicUserProfile, UserUpdate, UserProfile
from app.auth import get_current_user
from app.database import get_database
from app.rate_limiting import check_general_rate_limit, get_client_ip
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["Users"])

@router.post("/set-mode")
async def set_mode(
    mode_data: ModeSwitch,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Switch user's active mode between public and anonymous
    
    Critical for frontend mode switching UX:
    - Updates user's active_mode preference
    - Frontend uses this to determine default behavior
    - Affects feed recommendations and UI state
    """
    user_id = str(current_user["_id"])
    new_mode = mode_data.mode
    
    # Update user mode
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {
            "$set": {
                "active_mode": new_mode,
                "mode_updated_at": datetime.utcnow()
            }
        }
    )
    
    logger.info(f"User {current_user['username']} switched to {new_mode} mode")
    
    return {
        "active_mode": new_mode,
        "message": f"Mode switched to {new_mode}",
        "timestamp": datetime.utcnow()
    }

@router.get("/profile/{user_id}", response_model=PublicUserProfile)
async def get_user_profile(
    user_id: str,
    db = Depends(get_database)
):
    """
    Get public user profile
    
    Security:
    - Only returns public information
    - No email, no private settings
    - Safe for any user to view
    """
    # Validate ObjectId
    if not ObjectId.is_valid(user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID"
        )
    
    # Get user
    user = await db.users.find_one({"_id": ObjectId(user_id)})
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return PublicUserProfile(
        id=str(user["_id"]),
        username=user["username"],
        full_name=user["full_name"],
        bio=user.get("bio"),
        profile_picture=user.get("profile_picture"),
        created_at=user["created_at"]
    )

@router.put("/profile", response_model=UserProfile)
async def update_profile(
    profile_data: UserUpdate,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Update current user's profile
    
    Allowed updates:
    - full_name
    - bio
    - profile_picture (Cloudinary URL)
    - ai_assist_enabled
    """
    # Build update document
    update_fields = {}
    
    if profile_data.full_name is not None:
        update_fields["full_name"] = profile_data.full_name
    
    if profile_data.bio is not None:
        update_fields["bio"] = profile_data.bio
    
    if profile_data.profile_picture is not None:
        update_fields["profile_picture"] = profile_data.profile_picture
    
    if profile_data.ai_assist_enabled is not None:
        update_fields["ai_assist_enabled"] = profile_data.ai_assist_enabled
    
    if not update_fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update"
        )
    
    update_fields["updated_at"] = datetime.utcnow()
    
    # Update user
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$set": update_fields}
    )
    
    # Get updated user
    updated_user = await db.users.find_one({"_id": current_user["_id"]})
    
    return UserProfile(
        id=str(updated_user["_id"]),
        username=updated_user["username"],
        email=updated_user["email"],
        full_name=updated_user["full_name"],
        bio=updated_user.get("bio"),
        profile_picture=updated_user.get("profile_picture"),
        ai_assist_enabled=updated_user.get("ai_assist_enabled", False),
        active_mode=updated_user.get("active_mode", "public"),
        created_at=updated_user["created_at"]
    )

@router.get("/mode")
async def get_current_mode(
    current_user = Depends(get_current_user)
):
    """
    Get user's current active mode
    
    Quick endpoint for frontend to check mode without full profile fetch
    """
    return {
        "active_mode": current_user.get("active_mode", "public"),
        "user_id": str(current_user["_id"])
    }
