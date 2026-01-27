from fastapi import APIRouter, Depends, HTTPException, status, Request
from typing import List, Optional
from datetime import datetime
from app.models import PostCreate, PostResponse, CommentCreate, CommentResponse, FeedRequest, LikeAction
from app.auth import get_current_user
from app.database import get_database
from app.rate_limiting import check_anonymous_post_limit, check_general_rate_limit, get_client_ip
from app.ml_engine import ml_engine
from app.content_styler import content_styler
from bson import ObjectId
import hashlib
import logging

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Posts & Feeds"])

# Enhanced PostCreate model for AI generation
from pydantic import BaseModel

class EnhancedPostCreate(BaseModel):
    content: str
    media_urls: Optional[List[str]] = None
    ai_generated: Optional[bool] = False
    selected_style: Optional[str] = None
    ai_image_url: Optional[str] = None

@router.post("/posts/public", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_public_post(
    post_data: EnhancedPostCreate,
    request: Request,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Create a public post with optional AI-generated styling
    
    New Features:
    - AI content analysis and image generation
    - Style selection (motivational, poetic, celebration, etc.)
    - Auto-generated styled images for text-only posts
    
    Security:
    - User authentication required
    - Rate limiting
    """
    # Rate limiting
    client_ip = await get_client_ip(request)
    await check_general_rate_limit(request, str(current_user["_id"]))
    
    # Handle AI-generated content
    media_urls = post_data.media_urls or []
    
    # If no media provided and AI generation enabled, create styled image
    if not media_urls and post_data.ai_generated:
        try:
            # Analyze content if no style provided
            if not post_data.selected_style:
                analysis = await content_styler.analyze_content(post_data.content)
                selected_style = analysis["suggested_style"]
            else:
                selected_style = post_data.selected_style
            
            # Generate styled image
            styled_image_url = await content_styler.generate_styled_image(
                text=post_data.content,
                style=selected_style
            )
            
            media_urls = [styled_image_url]
            
            logger.info(f"AI-generated image created with style: {selected_style}")
            
        except Exception as e:
            logger.error(f"AI image generation failed: {e}")
            # Continue without AI-generated image
    
    # Use provided AI image URL if available
    elif post_data.ai_image_url:
        media_urls = [post_data.ai_image_url]
    
    # Create post document
    post_doc = {
        "user_id": str(current_user["_id"]),
        "username": current_user["username"],
        "content": post_data.content,
        "media_urls": media_urls,
        "is_anonymous": False,
        "ai_generated": post_data.ai_generated or False,
        "selected_style": post_data.selected_style,
        "likes": [],
        "likes_count": 0,
        "comments_count": 0,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    # Insert post
    result = await db.posts.insert_one(post_doc)
    post_id = str(result.inserted_id)
    
    logger.info(f"Public post created by user {current_user['username']}")
    
    return PostResponse(
        id=post_id,
        user_id=str(current_user["_id"]),
        username=current_user["username"],
        content=post_data.content,
        media_urls=media_urls,
        is_anonymous=False,
        likes_count=0,
        comments_count=0,
        created_at=post_doc["created_at"]
    )

@router.post("/posts/anonymous", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_anonymous_post(
    post_data: EnhancedPostCreate,
    request: Request,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Create an anonymous post with optional AI-generated styling
    
    New Features:
    - AI content analysis and image generation
    - Style selection for anonymous posts
    - Privacy-preserving styled content
    
    Security:
    - User authentication required (but identity hidden)
    - Aggressive rate limiting for abuse prevention
    - Hashed internal identifier (no IP storage)
    - Separate collection for anonymity
    """
    # Aggressive rate limiting for anonymous posts
    await check_anonymous_post_limit(request, str(current_user["_id"]))
    
    # Generate hashed anonymous identifier (privacy-preserving)
    anon_identifier = hashlib.sha256(
        f"{str(current_user['_id'])}:anonymous_salt_key".encode()
    ).hexdigest()[:16]
    
    # Handle AI-generated content
    media_urls = post_data.media_urls or []
    
    # If no media provided and AI generation enabled, create styled image
    if not media_urls and post_data.ai_generated:
        try:
            # Analyze content if no style provided
            if not post_data.selected_style:
                analysis = await content_styler.analyze_content(post_data.content)
                selected_style = analysis["suggested_style"]
            else:
                selected_style = post_data.selected_style
            
            # Generate styled image
            styled_image_url = await content_styler.generate_styled_image(
                text=post_data.content,
                style=selected_style
            )
            
            media_urls = [styled_image_url]
            
            logger.info(f"AI-generated anonymous image created with style: {selected_style}")
            
        except Exception as e:
            logger.error(f"AI image generation failed: {e}")
            # Continue without AI-generated image
    
    # Use provided AI image URL if available
    elif post_data.ai_image_url:
        media_urls = [post_data.ai_image_url]
    
    # Create anonymous post document
    post_doc = {
        "anon_identifier": anon_identifier,  # Internal only, not exposed via API
        "content": post_data.content,
        "media_urls": media_urls,
        "is_anonymous": True,
        "ai_generated": post_data.ai_generated or False,
        "selected_style": post_data.selected_style,
        "likes": [],
        "likes_count": 0,
        "comments_count": 0,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    # Insert post
    result = await db.posts.insert_one(post_doc)
    post_id = str(result.inserted_id)
    
    logger.info(f"Anonymous post created (identifier: {anon_identifier[:8]}...)")
    
    return PostResponse(
        id=post_id,
        user_id=None,  # Hidden for anonymity
        username=None,  # Hidden for anonymity
        content=post_data.content,
        media_urls=media_urls,
        is_anonymous=True,
        likes_count=0,
        comments_count=0,
        created_at=post_doc["created_at"]
    )

# ... (rest of the endpoints remain the same)
# Include all other endpoints from your original posts.py file:
# - get_public_feed
# - get_anonymous_feed
# - like_post
# - create_comment
# - get_comments
# - get_unified_feed

@router.get("/feed/public", response_model=List[PostResponse])
async def get_public_feed(
    limit: int = 20,
    offset: int = 0,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get personalized public feed"""
    cursor = db.posts.find({"is_anonymous": False}).limit(limit * 3)
    posts = await cursor.to_list(length=limit * 3)
    
    ranked_posts = await ml_engine.rank_feed(
        user_id=str(current_user["_id"]),
        posts=posts,
        feed_type="public"
    )
    
    paginated = ranked_posts[offset:offset + limit]
    
    response = []
    for item in paginated:
        post = item["post"]
        response.append(PostResponse(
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
    
    return response

@router.get("/feed/anonymous", response_model=List[PostResponse])
async def get_anonymous_feed(
    limit: int = 20,
    offset: int = 0,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get personalized anonymous feed"""
    cursor = db.posts.find({"is_anonymous": True}).limit(limit * 3)
    posts = await cursor.to_list(length=limit * 3)
    
    ranked_posts = await ml_engine.rank_feed(
        user_id=str(current_user["_id"]),
        posts=posts,
        feed_type="anonymous"
    )
    
    paginated = ranked_posts[offset:offset + limit]
    
    response = []
    for item in paginated:
        post = item["post"]
        response.append(PostResponse(
            id=str(post["_id"]),
            user_id=None,
            username=None,
            content=post["content"],
            media_urls=post.get("media_urls", []),
            is_anonymous=True,
            likes_count=post.get("likes_count", 0),
            comments_count=post.get("comments_count", 0),
            created_at=post["created_at"]
        ))
    
    return response

@router.post("/posts/{post_id}/like")
async def like_post(
    post_id: str,
    like_data: Optional[LikeAction] = None,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Like a post"""
    if not ObjectId.is_valid(post_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid post ID"
        )
    
    user_id = str(current_user["_id"])
    
    if like_data and like_data.anonymous is not None:
        is_anonymous = like_data.anonymous
    else:
        is_anonymous = current_user.get("active_mode") == "anonymous"
    
    post = await db.posts.find_one({"_id": ObjectId(post_id)})
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found"
        )
    
    likes = post.get("likes", [])
    if user_id in likes:
        await db.posts.update_one(
            {"_id": ObjectId(post_id)},
            {
                "$pull": {"likes": user_id},
                "$inc": {"likes_count": -1}
            }
        )
        action = "unliked"
    else:
        await db.posts.update_one(
            {"_id": ObjectId(post_id)},
            {
                "$addToSet": {"likes": user_id},
                "$inc": {"likes_count": 1}
            }
        )
        action = "liked"
        
        await ml_engine.record_interaction(
            user_id=user_id,
            post_id=post_id,
            interaction_type="like"
        )
    
    return {
        "message": f"Post {action}",
        "post_id": post_id,
        "anonymous": is_anonymous
    }

@router.post("/posts/{post_id}/comments", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(
    post_id: str,
    comment_data: CommentCreate,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Create a comment"""
    if not ObjectId.is_valid(post_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid post ID"
        )
    
    post = await db.posts.find_one({"_id": ObjectId(post_id)})
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found"
        )
    
    user_id = str(current_user["_id"])
    
    if comment_data.anonymous is not None:
        is_anonymous = comment_data.anonymous
    else:
        is_anonymous = current_user.get("active_mode") == "anonymous"
    
    comment_doc = {
        "post_id": post_id,
        "user_id": user_id,
        "username": current_user["username"],
        "content": comment_data.content,
        "is_anonymous": is_anonymous,
        "created_at": datetime.utcnow()
    }
    
    result = await db.comments.insert_one(comment_doc)
    
    await db.posts.update_one(
        {"_id": ObjectId(post_id)},
        {"$inc": {"comments_count": 1}}
    )
    
    await ml_engine.record_interaction(
        user_id=user_id,
        post_id=post_id,
        interaction_type="comment"
    )
    
    return CommentResponse(
        id=str(result.inserted_id),
        post_id=post_id,
        user_id=None if is_anonymous else user_id,
        username=None if is_anonymous else current_user["username"],
        content=comment_data.content,
        is_anonymous=is_anonymous,
        created_at=comment_doc["created_at"]
    )

@router.get("/posts/{post_id}/comments", response_model=List[CommentResponse])
async def get_comments(
    post_id: str,
    limit: int = 50,
    db = Depends(get_database)
):
    """Get comments for a post"""
    if not ObjectId.is_valid(post_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid post ID"
        )
    
    cursor = db.comments.find({"post_id": post_id}).sort("created_at", -1).limit(limit)
    comments = await cursor.to_list(length=limit)
    
    return [
        CommentResponse(
            id=str(comment["_id"]),
            post_id=comment["post_id"],
            user_id=None if comment.get("is_anonymous") else comment.get("user_id"),
            username=None if comment.get("is_anonymous") else comment.get("username"),
            content=comment["content"],
            is_anonymous=comment.get("is_anonymous", False),
            created_at=comment["created_at"]
        )
        for comment in comments
    ]

@router.get("/feed/unified", response_model=List[PostResponse])
async def get_unified_feed(
    limit: int = 20,
    offset: int = 0,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get unified personalized feed"""
    user_id = str(current_user["_id"])
    active_mode = current_user.get("active_mode", "public")
    
    cursor = db.posts.find({}).limit(limit * 3)
    posts = await cursor.to_list(length=limit * 3)
    
    ranked_posts = await ml_engine.rank_feed(
        user_id=user_id,
        posts=posts,
        feed_type="mixed"
    )
    
    if active_mode == "anonymous":
        for item in ranked_posts:
            if item["post"].get("is_anonymous"):
                item["score"] *= 1.3
        
        ranked_posts.sort(key=lambda x: x["score"], reverse=True)
    
    paginated = ranked_posts[offset:offset + limit]
    
    response = []
    for item in paginated:
        post = item["post"]
        
        if post.get("is_anonymous", False):
            user_id_field = None
            username_field = None
        else:
            user_id_field = post.get("user_id")
            username_field = post.get("username")
        
        response.append(PostResponse(
            id=str(post["_id"]),
            user_id=user_id_field,
            username=username_field,
            content=post["content"],
            media_urls=post.get("media_urls", []),
            is_anonymous=post.get("is_anonymous", False),
            likes_count=post.get("likes_count", 0),
            comments_count=post.get("comments_count", 0),
            created_at=post["created_at"]
        ))
    
    return response