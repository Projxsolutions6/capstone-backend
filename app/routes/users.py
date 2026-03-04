from fastapi import APIRouter, Depends, HTTPException, status, Request, Query, File, UploadFile, Header
from datetime import datetime
from typing import List, Optional
from app.models import (
    ModeSwitch, PublicUserProfile, UserUpdate, UserProfile,
    FollowAction, FollowResponse, SearchQuery, SearchResult, PostResponse
)
from app.auth import get_current_user
from app.database import get_database
from app.rate_limiting import check_general_rate_limit, get_client_ip
from bson import ObjectId
import logging
import os
import re
from app.cloudinary_utils import uploader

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
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get public user profile
    
    Hybrid Approach:
    - Counts cached in user document (instant retrieval)
    - Follow status checked separately
    - No counting queries needed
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
    
    # Check if current user follows this user
    current_user_id = str(current_user["_id"])
    is_following = await db.follows.find_one({
        "follower_id": current_user_id,
        "following_id": user_id
    }) is not None
    
    # Get cached counts from user document (instant, no counting queries)
    followers_count = user.get("followers_count", 0)
    following_count = user.get("following_count", 0)
    posts_count = user.get("posts_count", 0)
    
    return PublicUserProfile(
        id=str(user["_id"]),
        username=user["username"],
        full_name=user["full_name"],
        bio=user.get("bio"),
        profile_picture=user.get("profile_picture"),
        is_verified=user.get("is_verified", False),  # NEW
        followers_count=followers_count,
        following_count=following_count,
        posts_count=posts_count,
        is_following=is_following,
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
    
    # Get updated user with cached counts
    updated_user = await db.users.find_one({"_id": current_user["_id"]})
    
    return UserProfile(
        id=str(updated_user["_id"]),
        username=updated_user["username"],
        email=updated_user["email"],
        full_name=updated_user["full_name"],
        bio=updated_user.get("bio"),
        profile_picture=updated_user.get("profile_picture"),
        is_verified=updated_user.get("is_verified", False),  # NEW
        ai_assist_enabled=updated_user.get("ai_assist_enabled", False),
        active_mode=updated_user.get("active_mode", "public"),
        followers_count=updated_user.get("followers_count", 0),
        following_count=updated_user.get("following_count", 0),
        posts_count=updated_user.get("posts_count", 0),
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

# ==================== HYBRID APPROACH: Follow/Unfollow ====================

@router.post("/follow", response_model=FollowResponse)
async def follow_user(
    follow_data: FollowAction,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Follow a user
    
    Hybrid Approach:
    - Creates relationship in follows collection
    - Updates cached counts in BOTH user documents
    - Efficient: Single follow = 2 document updates + 1 insert
    """
    current_user_id = str(current_user["_id"])
    target_user_id = follow_data.target_user_id
    
    # Validate target user ID
    if not ObjectId.is_valid(target_user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID"
        )
    
    # Prevent self-follow
    if current_user_id == target_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot follow yourself"
        )
    
    # Check if target user exists
    target_user = await db.users.find_one({"_id": ObjectId(target_user_id)})
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Check if already following
    existing_follow = await db.follows.find_one({
        "follower_id": current_user_id,
        "following_id": target_user_id
    })
    
    if existing_follow:
        # Already following - return current cached counts
        action = "followed"
        followers_count = target_user.get("followers_count", 0)
        following_count = current_user.get("following_count", 0)
    else:
        # Create follow relationship
        follow_doc = {
            "follower_id": current_user_id,
            "following_id": target_user_id,
            "created_at": datetime.utcnow()
        }
        
        await db.follows.insert_one(follow_doc)
        
        # Update cached counts (HYBRID APPROACH)
        # Increment target user's followers_count
        result = await db.users.update_one(
            {"_id": ObjectId(target_user_id)},
            {
                "$inc": {"followers_count": 1},
                "$set": {"updated_at": datetime.utcnow()}
            }
        )
        
        # Increment current user's following_count
        await db.users.update_one(
            {"_id": ObjectId(current_user_id)},
            {
                "$inc": {"following_count": 1},
                "$set": {"updated_at": datetime.utcnow()}
            }
        )
        
        action = "followed"
        
        # Get updated counts
        followers_count = target_user.get("followers_count", 0) + 1
        following_count = current_user.get("following_count", 0) + 1
        
        logger.info(f"User {current_user['username']} followed {target_user['username']}")
    
    return FollowResponse(
        action=action,
        target_user_id=target_user_id,
        target_username=target_user["username"],
        followers_count=followers_count,
        following_count=following_count
    )

@router.post("/unfollow", response_model=FollowResponse)
async def unfollow_user(
    follow_data: FollowAction,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Unfollow a user
    
    Hybrid Approach:
    - Removes relationship from follows collection
    - Updates cached counts in BOTH user documents
    - Efficient: Single unfollow = 2 document updates + 1 delete
    """
    current_user_id = str(current_user["_id"])
    target_user_id = follow_data.target_user_id
    
    # Validate target user ID
    if not ObjectId.is_valid(target_user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID"
        )
    
    # Get target user
    target_user = await db.users.find_one({"_id": ObjectId(target_user_id)})
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Delete follow relationship
    result = await db.follows.delete_one({
        "follower_id": current_user_id,
        "following_id": target_user_id
    })
    
    if result.deleted_count > 0:
        # Update cached counts (HYBRID APPROACH)
        # Decrement target user's followers_count (prevent negative)
        await db.users.update_one(
            {"_id": ObjectId(target_user_id), "followers_count": {"$gt": 0}},
            {
                "$inc": {"followers_count": -1},
                "$set": {"updated_at": datetime.utcnow()}
            }
        )
        
        # Decrement current user's following_count (prevent negative)
        await db.users.update_one(
            {"_id": ObjectId(current_user_id), "following_count": {"$gt": 0}},
            {
                "$inc": {"following_count": -1},
                "$set": {"updated_at": datetime.utcnow()}
            }
        )
        
        logger.info(f"User {current_user['username']} unfollowed {target_user['username']}")
    
    # Get updated counts (with safeguard for negative values)
    updated_target = await db.users.find_one({"_id": ObjectId(target_user_id)})
    updated_current = await db.users.find_one({"_id": ObjectId(current_user_id)})
    
    followers_count = max(0, updated_target.get("followers_count", 0))
    following_count = max(0, updated_current.get("following_count", 0))
    
    return FollowResponse(
        action="unfollowed",
        target_user_id=target_user_id,
        target_username=target_user["username"],
        followers_count=followers_count,
        following_count=following_count
    )

@router.get("/followers/{user_id}", response_model=List[PublicUserProfile])
async def get_followers(
    user_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get list of users who follow this user"""
    if not ObjectId.is_valid(user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID"
        )
    
    # Get follower IDs
    cursor = db.follows.find({"following_id": user_id}).skip(offset).limit(limit)
    follows = await cursor.to_list(length=limit)
    
    follower_ids = [follow["follower_id"] for follow in follows]
    
    if not follower_ids:
        return []
    
    # Get follower user documents
    cursor = db.users.find({"_id": {"$in": [ObjectId(id) for id in follower_ids]}})
    followers = await cursor.to_list(length=limit)
    
    current_user_id = str(current_user["_id"])
    result = []
    
    for user in followers:
        user_id_str = str(user["_id"])
        
        # Check if current user follows this follower
        is_following = await db.follows.find_one({
            "follower_id": current_user_id,
            "following_id": user_id_str
        }) is not None
        
        # Use cached counts (HYBRID APPROACH - instant retrieval)
        followers_count = user.get("followers_count", 0)
        following_count = user.get("following_count", 0)
        posts_count = user.get("posts_count", 0)
        
        result.append(PublicUserProfile(
            id=user_id_str,
            username=user["username"],
            full_name=user["full_name"],
            bio=user.get("bio"),
            profile_picture=user.get("profile_picture"),
            is_verified=user.get("is_verified", False),  # NEW
            followers_count=followers_count,
            following_count=following_count,
            posts_count=posts_count,
            is_following=is_following,
            created_at=user["created_at"]
        ))
    
    return result

@router.get("/following/{user_id}", response_model=List[PublicUserProfile])
async def get_following(
    user_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get list of users that this user follows"""
    if not ObjectId.is_valid(user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID"
        )
    
    # Get following IDs
    cursor = db.follows.find({"follower_id": user_id}).skip(offset).limit(limit)
    follows = await cursor.to_list(length=limit)
    
    following_ids = [follow["following_id"] for follow in follows]
    
    if not following_ids:
        return []
    
    # Get following user documents
    cursor = db.users.find({"_id": {"$in": [ObjectId(id) for id in following_ids]}})
    following_users = await cursor.to_list(length=limit)
    
    current_user_id = str(current_user["_id"])
    result = []
    
    for user in following_users:
        user_id_str = str(user["_id"])
        
        # Check if current user follows this user
        is_following = await db.follows.find_one({
            "follower_id": current_user_id,
            "following_id": user_id_str
        }) is not None
        
        # Use cached counts (HYBRID APPROACH - instant retrieval)
        followers_count = user.get("followers_count", 0)
        following_count = user.get("following_count", 0)
        posts_count = user.get("posts_count", 0)
        
        result.append(PublicUserProfile(
            id=user_id_str,
            username=user["username"],
            full_name=user["full_name"],
            bio=user.get("bio"),
            profile_picture=user.get("profile_picture"),
            is_verified=user.get("is_verified", False),  # NEW
            followers_count=followers_count,
            following_count=following_count,
            posts_count=posts_count,
            is_following=is_following,
            created_at=user["created_at"]
        ))
    
    return result



# ==================== Image Upload Endpoints ====================

@router.post("/upload-profile-picture")
async def upload_profile_picture(
    file: UploadFile = File(...),
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Upload profile picture to Cloudinary
    
    - Validates image (max 5MB, jpg/png/gif/webp)
    - Automatically crops to 400x400 (face detection)
    - Deletes old profile picture if exists
    - Returns Cloudinary URL
    """
    user_id = str(current_user["_id"])
    old_profile_picture = current_user.get("profile_picture")
    
    # Upload to Cloudinary
    result = await uploader.upload_profile_picture(
        file=file,
        user_id=user_id,
        old_image_url=old_profile_picture
    )
    
    # Update user profile with new image URL
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {
            "$set": {
                "profile_picture": result["url"],
                "updated_at": datetime.utcnow()
            }
        }
    )
    
    logger.info(f"Profile picture updated for user {current_user['username']}")
    
    return {
        "message": "Profile picture uploaded successfully",
        "profile_picture": result["url"],
        "public_id": result["public_id"]
    }

@router.post("/upload-post-image")
async def upload_post_image(
    file: UploadFile = File(...),
    current_user = Depends(get_current_user)
):
    """
    Upload image for post
    
    - Validates image (max 10MB, jpg/png/gif/webp)
    - Optimizes for web (max width 1080px)
    - Returns Cloudinary URL for use in post creation
    """
    user_id = str(current_user["_id"])
    
    # Upload to Cloudinary
    result = await uploader.upload_post_image(
        file=file,
        user_id=user_id
    )
    
    logger.info(f"Post image uploaded by user {current_user['username']}")
    
    return {
        "message": "Image uploaded successfully",
        "image_url": result["url"],
        "public_id": result["public_id"]
    }

@router.delete("/delete-profile-picture")
async def delete_profile_picture(
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Delete current profile picture
    
    - Removes from Cloudinary
    - Sets profile_picture to null in database
    """
    user_id = str(current_user["_id"])
    profile_picture = current_user.get("profile_picture")
    
    if not profile_picture:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No profile picture to delete"
        )
    
    # Delete from Cloudinary
    deleted = await uploader.delete_image_from_url(profile_picture)
    
    # Update database
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {
            "$set": {
                "profile_picture": None,
                "updated_at": datetime.utcnow()
            }
        }
    )
    
    logger.info(f"Profile picture deleted for user {current_user['username']}")
    
    return {
        "message": "Profile picture deleted successfully",
        "deleted_from_cloudinary": deleted
    }

# ==================== Verified Badge (Admin-only) ====================

@router.patch("/{user_id}/verify")
async def set_user_verified(
    user_id: str,
    verified: bool = True,
    x_admin_secret: Optional[str] = Header(default=None, alias="X-Admin-Secret"),
    db=Depends(get_database),
):
    """
    Grant or revoke verified status for a user account.

    Requires the `X-Admin-Secret` header to match the `ADMIN_SECRET_KEY`
    environment variable. This endpoint is intentionally not protected by
    standard JWT auth so that admin scripts can call it without a user token.

    Query parameter `verified=false` revokes the badge.
    """
    # Authenticate admin via secret header
    admin_secret = os.environ.get("ADMIN_SECRET_KEY", "")
    if not admin_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verified badge management is not configured on this server",
        )

    if x_admin_secret != admin_secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid admin secret",
        )

    if not ObjectId.is_valid(user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID",
        )

    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    await db.users.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"is_verified": verified, "updated_at": datetime.utcnow()}},
    )

    action = "granted" if verified else "revoked"
    logger.info("Verified badge %s for user %s (%s)", action, user_id, user.get("username"))

    return {
        "message": f"Verified badge {action} for @{user.get('username')}",
        "user_id": user_id,
        "is_verified": verified,
    }


# ==================== Search (uses cached counts) ====================

@router.get("/search", response_model=SearchResult)
async def search(
    query: str = Query(..., min_length=1, max_length=100),
    type: str = Query(default="all", regex="^(users|posts|all)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Search for users and posts
    
    Hybrid Approach:
    - User results include cached counts (instant)
    - No counting queries needed
    """
    current_user_id = str(current_user["_id"])
    
    # Create case-insensitive regex pattern
    search_pattern = re.compile(re.escape(query), re.IGNORECASE)
    
    users_result = []
    posts_result = []
    total_users = 0
    total_posts = 0
    
    # Search users
    if type in ["users", "all"]:
        user_filter = {
            "$or": [
                {"username": {"$regex": search_pattern}},
                {"full_name": {"$regex": search_pattern}}
            ]
        }
        
        # Get total count
        total_users = await db.users.count_documents(user_filter)
        
        # Get paginated users
        cursor = db.users.find(user_filter).skip(offset).limit(limit)
        users = await cursor.to_list(length=limit)
        
        for user in users:
            user_id_str = str(user["_id"])
            
            # Check if current user follows this user
            is_following = await db.follows.find_one({
                "follower_id": current_user_id,
                "following_id": user_id_str
            }) is not None
            
            # Use cached counts (HYBRID APPROACH - instant retrieval)
            followers_count = user.get("followers_count", 0)
            following_count = user.get("following_count", 0)
            posts_count = user.get("posts_count", 0)
            
            users_result.append(PublicUserProfile(
                id=user_id_str,
                username=user["username"],
                full_name=user["full_name"],
                bio=user.get("bio"),
                profile_picture=user.get("profile_picture"),
            is_verified=user.get("is_verified", False),  # NEW
            followers_count=followers_count,
                following_count=following_count,
                posts_count=posts_count,
                is_following=is_following,
                created_at=user["created_at"]
            ))
    
    # Search posts
    if type in ["posts", "all"]:
        post_filter = {
            "content": {"$regex": search_pattern},
            "is_anonymous": False  # Only search public posts
        }
        
        # Get total count
        total_posts = await db.posts.count_documents(post_filter)
        
        # Get paginated posts
        cursor = db.posts.find(post_filter).sort("created_at", -1).skip(offset).limit(limit)
        posts = await cursor.to_list(length=limit)
        
        for post in posts:
            posts_result.append(PostResponse(
                id=str(post["_id"]),
                user_id=post.get("user_id"),
                username=post.get("username"),
                content=post["content"],
                media_urls=post.get("media_urls", []),
                is_anonymous=False,
                likes_count=post.get("likes_count", 0),
                comments_count=post.get("comments_count", 0),
                created_at=post["created_at"]
            ))
    
    return SearchResult(
        users=users_result,
        posts=posts_result,
        total_users=total_users,
        total_posts=total_posts
    )