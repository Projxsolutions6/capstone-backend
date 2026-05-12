from fastapi import APIRouter, Depends, HTTPException, status, Request
from typing import List, Optional
from datetime import datetime
from app.models import PostCreate, PostResponse, CommentCreate, CommentResponse, FeedRequest, LikeAction
from app.auth import get_current_user, get_optional_user
from app.database import get_database
from app.rate_limiting import check_anonymous_post_limit, check_general_rate_limit, get_client_ip
from app.ml_engine import ml_engine
from bson import ObjectId
import hashlib
import logging

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Posts & Feeds"])

# ==================== NEW: GET All Posts (Public) ====================

@router.get("/posts", response_model=List[PostResponse])
async def get_all_posts(
    limit: int = 20,
    offset: int = 0,
    is_anonymous: Optional[bool] = None,
    db = Depends(get_database)
):
    """
    Get all posts (public endpoint, no auth required)
    
    Parameters:
    - limit: Number of posts to return (default 20)
    - offset: Pagination offset (default 0)
    - is_anonymous: Filter by anonymous (true/false) or all posts (null)
    """
    query = {}
    if is_anonymous is not None:
        query["is_anonymous"] = is_anonymous
    
    cursor = db.posts.find(query).sort("created_at", -1).skip(offset).limit(limit)
    posts = await cursor.to_list(length=limit)
    
    return [
        PostResponse(
            id=str(post["_id"]),
            user_id=None if post.get("is_anonymous") else post.get("user_id"),
            username=None if post.get("is_anonymous") else post.get("username"),
            full_name=None if post.get("is_anonymous") else post.get("full_name"),
            profile_picture=None if post.get("is_anonymous") else post.get("profile_picture"),
            is_verified=None if post.get("is_anonymous") else post.get("is_verified", False),
            content=post["content"],
            media_urls=post.get("media_urls", []),
            is_anonymous=post.get("is_anonymous", False),
            likes_count=post.get("likes_count", 0),
            comments_count=post.get("comments_count", 0),
            created_at=post["created_at"]
        )
        for post in posts
    ]

@router.post("/posts", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    post_data: PostCreate,
    request: Request,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Create a post (public or anonymous based on post_data.is_anonymous)

    Security:
    - User authentication required
    - Rate limiting
    - Anonymous posts use hashed identifier
    """
    user_id = str(current_user["_id"])

    # Rate limiting
    if post_data.is_anonymous:
        await check_anonymous_post_limit(request, user_id)
    else:
        await check_general_rate_limit(request, user_id)

    # Create post document
    if post_data.is_anonymous:
        # Generate hashed anonymous identifier
        anon_identifier = hashlib.sha256(
            f"{user_id}:anonymous_salt_key".encode()
        ).hexdigest()[:16]

        post_doc = {
            "anon_identifier": anon_identifier,
            "content": post_data.content,
            "media_urls": post_data.media_urls or [],
            "is_anonymous": True,
            "likes": [],
            "likes_count": 0,
            "comments_count": 0,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }
    else:
        post_doc = {
            "user_id": user_id,
            "username": current_user["username"],
            "full_name": current_user["full_name"],
            "profile_picture": current_user.get("profile_picture"),
            "is_verified": current_user.get("is_verified", False),
            "content": post_data.content,
            "media_urls": post_data.media_urls or [],
            "is_anonymous": False,
            "likes": [],
            "likes_count": 0,
            "comments_count": 0,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }

    # Insert post
    result = await db.posts.insert_one(post_doc)
    post_id = str(result.inserted_id)

    # Increment user's posts_count
    if not post_data.is_anonymous:
        await db.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$inc": {"posts_count": 1}}
        )

    logger.info(f"{'Anonymous' if post_data.is_anonymous else 'Public'} post created by user {current_user['username']}")

    return PostResponse(
        id=post_id,
        user_id=None if post_data.is_anonymous else user_id,
        username=None if post_data.is_anonymous else current_user["username"],
        full_name=None if post_data.is_anonymous else current_user["full_name"],
        profile_picture=None if post_data.is_anonymous else current_user.get("profile_picture"),
        is_verified=None if post_data.is_anonymous else current_user.get("is_verified", False),
        content=post_data.content,
        media_urls=post_data.media_urls or [],
        is_anonymous=post_data.is_anonymous,
        likes_count=0,
        comments_count=0,
        created_at=post_doc["created_at"]
    )

@router.delete("/posts/{post_id}")
async def delete_post(
    post_id: str,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Delete a post (only owner can delete)"""
    if not ObjectId.is_valid(post_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid post ID"
        )

    user_id = str(current_user["_id"])
    post = await db.posts.find_one({"_id": ObjectId(post_id)})

    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found"
        )

    # Check ownership
    if post.get("is_anonymous"):
        anon_identifier = hashlib.sha256(
            f"{user_id}:anonymous_salt_key".encode()
        ).hexdigest()[:16]

        if post.get("anon_identifier") != anon_identifier:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to delete this post"
            )
    else:
        if post.get("user_id") != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to delete this post"
            )

    # Delete post and related data
    await db.posts.delete_one({"_id": ObjectId(post_id)})
    await db.comments.delete_many({"post_id": post_id})
    await db.comment_likes.delete_many({"post_id": post_id})

    # Decrement user's posts_count
    if not post.get("is_anonymous"):
        await db.users.update_one(
            {"_id": ObjectId(user_id), "posts_count": {"$gt": 0}},
            {"$inc": {"posts_count": -1}}
        )

    logger.info(f"Post {post_id} deleted by user {current_user['username']}")

    return {
        "message": "Post deleted successfully",
        "post_id": post_id,
        "timestamp": datetime.utcnow()
    }

# ==================== FEED ENDPOINTS (NO AUTH REQUIRED) ====================

@router.get("/feed/public", response_model=List[PostResponse])
async def get_public_feed(
    limit: int = 20,
    offset: int = 0,
    current_user: Optional[dict] = Depends(get_optional_user),
    db = Depends(get_database)
):
    """
    Get public feed (NO AUTH REQUIRED)
    
    - If authenticated: returns ML-ranked personalized feed
    - If not authenticated: returns chronological feed
    """
    cursor = db.posts.find({"is_anonymous": False}).sort("created_at", -1).limit(limit * 3)
    posts = await cursor.to_list(length=limit * 3)

    # If user is authenticated, use ML ranking
    if current_user:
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
                full_name=post.get("full_name"),
                profile_picture=post.get("profile_picture"),
                is_verified=post.get("is_verified", False),
                content=post["content"],
                media_urls=post.get("media_urls", []),
                is_anonymous=False,
                likes_count=post.get("likes_count", 0),
                comments_count=post.get("comments_count", 0),
                created_at=post["created_at"]
            ))
        return response
    else:
        # Return chronological feed for non-authenticated users
        paginated = posts[offset:offset + limit]
        
        return [
            PostResponse(
                id=str(post["_id"]),
                user_id=post.get("user_id"),
                username=post.get("username"),
                full_name=post.get("full_name"),
                profile_picture=post.get("profile_picture"),
                is_verified=post.get("is_verified", False),
                content=post["content"],
                media_urls=post.get("media_urls", []),
                is_anonymous=False,
                likes_count=post.get("likes_count", 0),
                comments_count=post.get("comments_count", 0),
                created_at=post["created_at"]
            )
            for post in paginated
        ]

@router.get("/feed/anonymous", response_model=List[PostResponse])
async def get_anonymous_feed(
    limit: int = 20,
    offset: int = 0,
    current_user: Optional[dict] = Depends(get_optional_user),
    db = Depends(get_database)
):
    """
    Get anonymous feed (NO AUTH REQUIRED)
    
    - If authenticated: returns ML-ranked personalized feed
    - If not authenticated: returns chronological feed
    """
    cursor = db.posts.find({"is_anonymous": True}).sort("created_at", -1).limit(limit * 3)
    posts = await cursor.to_list(length=limit * 3)

    # If user is authenticated, use ML ranking
    if current_user:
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
                full_name=None,
                profile_picture=None,
                is_verified=None,
                content=post["content"],
                media_urls=post.get("media_urls", []),
                is_anonymous=True,
                likes_count=post.get("likes_count", 0),
                comments_count=post.get("comments_count", 0),
                created_at=post["created_at"]
            ))
        return response
    else:
        # Return chronological feed for non-authenticated users
        paginated = posts[offset:offset + limit]
        
        return [
            PostResponse(
                id=str(post["_id"]),
                user_id=None,
                username=None,
                full_name=None,
                profile_picture=None,
                is_verified=None,
                content=post["content"],
                media_urls=post.get("media_urls", []),
                is_anonymous=True,
                likes_count=post.get("likes_count", 0),
                comments_count=post.get("comments_count", 0),
                created_at=post["created_at"]
            )
            for post in paginated
        ]

@router.get("/feed/unified", response_model=List[PostResponse])
async def get_unified_feed(
    limit: int = 20,
    offset: int = 0,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get unified personalized feed (AUTH REQUIRED)"""
    user_id = str(current_user["_id"])
    active_mode = current_user.get("active_mode", "public")

    cursor = db.posts.find({}).limit(limit * 3)
    posts = await cursor.to_list(length=limit * 3)

    ranked_posts = await ml_engine.rank_feed(
        user_id=user_id,
        posts=posts,
        feed_type="mixed"
    )

    # Boost anonymous posts if user is in anonymous mode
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
            full_name_field = None
            profile_picture_field = None
        else:
            user_id_field = post.get("user_id")
            username_field = post.get("username")
            full_name_field = post.get("full_name")
            profile_picture_field = post.get("profile_picture")

        response.append(PostResponse(
            id=str(post["_id"]),
            user_id=user_id_field,
            username=username_field,
            full_name=full_name_field,
            profile_picture=profile_picture_field,
            is_verified=post.get("is_verified") if not post.get("is_anonymous", False) else None,
            content=post["content"],
            media_urls=post.get("media_urls", []),
            is_anonymous=post.get("is_anonymous", False),
            likes_count=post.get("likes_count", 0),
            comments_count=post.get("comments_count", 0),
            created_at=post["created_at"]
        ))

    return response

# ==================== POST INTERACTIONS ====================

@router.post("/posts/{post_id}/like")
async def like_post(
    post_id: str,
    like_data: Optional[LikeAction] = None,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Like/unlike a post"""
    if not ObjectId.is_valid(post_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid post ID"
        )

    user_id = str(current_user["_id"])

    # Determine if anonymous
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

    if is_anonymous:
        # Anonymous likes: stored in a separate private collection — never in the post document
        existing_anon_like = await db.post_anon_likes.find_one({
            "post_id": post_id,
            "user_id": user_id
        })
        if existing_anon_like:
            # Unlike: remove from private collection + decrement count
            await db.post_anon_likes.delete_one({"_id": existing_anon_like["_id"]})
            await db.posts.update_one(
                {"_id": ObjectId(post_id)},
                {"$inc": {"likes_count": -1}}
            )
            action = "unliked"
        else:
            # Like: insert into private collection (no user_id in post doc) + increment count
            await db.post_anon_likes.insert_one({
                "post_id": post_id,
                "user_id": user_id,
                "created_at": datetime.utcnow()
            })
            await db.posts.update_one(
                {"_id": ObjectId(post_id)},
                {"$inc": {"likes_count": 1}}
            )
            action = "liked"
            await ml_engine.record_interaction(
                user_id=user_id,
                post_id=post_id,
                interaction_type="like"
            )
    else:
        # Public likes: stored in the post's likes array (visible who liked)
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

@router.get("/posts/{post_id}", response_model=PostResponse)
async def get_post(
    post_id: str,
    db = Depends(get_database)
):
    """Get a single post by ID (NO AUTH REQUIRED)"""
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

    return PostResponse(
        id=str(post["_id"]),
        user_id=None if post.get("is_anonymous") else post.get("user_id"),
        username=None if post.get("is_anonymous") else post.get("username"),
        full_name=None if post.get("is_anonymous") else post.get("full_name"),
        profile_picture=None if post.get("is_anonymous") else post.get("profile_picture"),
        is_verified=None if post.get("is_anonymous") else post.get("is_verified", False),
        content=post["content"],
        media_urls=post.get("media_urls", []),
        is_anonymous=post.get("is_anonymous", False),
        likes_count=post.get("likes_count", 0),
        comments_count=post.get("comments_count", 0),
        created_at=post["created_at"]
    )

@router.get("/posts/user/{user_id}", response_model=List[PostResponse])
async def get_user_posts(
    user_id: str,
    limit: int = 20,
    offset: int = 0,
    db = Depends(get_database)
):
    """Get all public posts from a specific user (NO AUTH REQUIRED)"""
    if not ObjectId.is_valid(user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID"
        )

    cursor = db.posts.find({
        "user_id": user_id,
        "is_anonymous": False
    }).sort("created_at", -1).skip(offset).limit(limit)

    posts = await cursor.to_list(length=limit)

    return [
        PostResponse(
            id=str(post["_id"]),
            user_id=post.get("user_id"),
            username=post.get("username"),
            full_name=post.get("full_name"),
            profile_picture=post.get("profile_picture"),
            is_verified=post.get("is_verified", False),
            content=post["content"],
            media_urls=post.get("media_urls", []),
            is_anonymous=False,
            likes_count=post.get("likes_count", 0),
            comments_count=post.get("comments_count", 0),
            created_at=post["created_at"]
        )
        for post in posts
    ]

# ==================== COMMENTS ====================

@router.post("/posts/{post_id}/comments", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(
    post_id: str,
    comment_data: CommentCreate,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Create a comment or reply"""
    logger.info(
        "create_comment called: post_id=%s user=%s parent_comment_id=%r content_preview=%r",
        post_id,
        str(current_user.get("_id")),
        comment_data.parent_comment_id,
        comment_data.content[:40],
    )

    if not ObjectId.is_valid(post_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid post ID"
        )

    # Validate parent comment if reply
    if comment_data.parent_comment_id:
        if not ObjectId.is_valid(comment_data.parent_comment_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid parent comment ID"
            )

        parent_comment = await db.comments.find_one({"_id": ObjectId(comment_data.parent_comment_id)})
        if not parent_comment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parent comment not found"
            )

        if parent_comment["post_id"] != post_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Parent comment is not from this post"
            )

    post = await db.posts.find_one({"_id": ObjectId(post_id)})
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found"
        )

    user_id = str(current_user["_id"])

    # Determine if anonymous
    if comment_data.anonymous is not None:
        is_anonymous = comment_data.anonymous
    else:
        is_anonymous = current_user.get("active_mode") == "anonymous"

    # Create comment — strip all identity fields when anonymous
    if is_anonymous:
        comment_doc = {
            "post_id": post_id,
            "content": comment_data.content,
            "is_anonymous": True,
            "parent_comment_id": comment_data.parent_comment_id,
            "replies_count": 0,
            "likes": [],
            "likes_count": 0,
            "created_at": datetime.utcnow()
        }
    else:
        comment_doc = {
            "post_id": post_id,
            "user_id": user_id,
            "username": current_user["username"],
            "full_name": current_user["full_name"],
            "profile_picture": current_user.get("profile_picture"),
            "is_verified": current_user.get("is_verified", False),
            "content": comment_data.content,
            "is_anonymous": False,
            "parent_comment_id": comment_data.parent_comment_id,
            "replies_count": 0,
            "likes": [],
            "likes_count": 0,
            "created_at": datetime.utcnow()
        }

    result = await db.comments.insert_one(comment_doc)

    # Update counts
    if not comment_data.parent_comment_id:
        await db.posts.update_one(
            {"_id": ObjectId(post_id)},
            {"$inc": {"comments_count": 1}}
        )
    else:
        await db.comments.update_one(
            {"_id": ObjectId(comment_data.parent_comment_id)},
            {"$inc": {"replies_count": 1}}
        )

    # Record ML interaction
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
        full_name=None if is_anonymous else current_user["full_name"],
        profile_picture=None if is_anonymous else current_user.get("profile_picture"),
        is_verified=None if is_anonymous else current_user.get("is_verified", False),
        content=comment_data.content,
        is_anonymous=is_anonymous,
        parent_comment_id=comment_data.parent_comment_id,
        replies_count=0,
        likes_count=0,
        created_at=comment_doc["created_at"]
    )

@router.get("/posts/{post_id}/comments", response_model=List[CommentResponse])
async def get_comments(
    post_id: str,
    parent_id: Optional[str] = None,
    limit: int = 50,
    db = Depends(get_database)
):
    """Get comments for a post (NO AUTH REQUIRED)"""
    if not ObjectId.is_valid(post_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid post ID"
        )

    query = {"post_id": post_id}

    if parent_id:
        if not ObjectId.is_valid(parent_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid parent comment ID"
            )
        query["parent_comment_id"] = parent_id
    # When no parent_id is given, return ALL comments (parents + replies) as a
    # flat list so the frontend can group them by parent_comment_id.

    cursor = db.comments.find(query).sort("created_at", 1).limit(limit)
    comments = await cursor.to_list(length=limit)

    return [
        CommentResponse(
            id=str(comment["_id"]),
            post_id=comment["post_id"],
            user_id=None if comment.get("is_anonymous") else comment.get("user_id"),
            username=None if comment.get("is_anonymous") else comment.get("username"),
            full_name=None if comment.get("is_anonymous") else comment.get("full_name"),
            profile_picture=None if comment.get("is_anonymous") else comment.get("profile_picture"),
            is_verified=None if comment.get("is_anonymous") else comment.get("is_verified", False),
            content=comment["content"],
            is_anonymous=comment.get("is_anonymous", False),
            parent_comment_id=comment.get("parent_comment_id"),
            replies_count=comment.get("replies_count", 0),
            likes_count=comment.get("likes_count", 0),
            created_at=comment["created_at"]
        )
        for comment in comments
    ]

@router.post("/comments/{comment_id}/like")
async def like_comment(
    comment_id: str,
    like_data: Optional[LikeAction] = None,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """Like/unlike a comment"""
    if not ObjectId.is_valid(comment_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid comment ID"
        )

    user_id = str(current_user["_id"])

    # Determine if anonymous
    if like_data and like_data.anonymous is not None:
        is_anonymous = like_data.anonymous
    else:
        is_anonymous = current_user.get("active_mode") == "anonymous"

    comment = await db.comments.find_one({"_id": ObjectId(comment_id)})
    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found"
        )

    if is_anonymous:
        # Anonymous likes: stored in a separate private collection — not in the comment document
        existing_anon_like = await db.comment_anon_likes.find_one({
            "comment_id": comment_id,
            "user_id": user_id
        })
        if existing_anon_like:
            await db.comment_anon_likes.delete_one({"_id": existing_anon_like["_id"]})
            await db.comments.update_one(
                {"_id": ObjectId(comment_id)},
                {"$inc": {"likes_count": -1}}
            )
            action = "unliked"
        else:
            await db.comment_anon_likes.insert_one({
                "comment_id": comment_id,
                "user_id": user_id,
                "created_at": datetime.utcnow()
            })
            await db.comments.update_one(
                {"_id": ObjectId(comment_id)},
                {"$inc": {"likes_count": 1}}
            )
            action = "liked"
    else:
        # Public likes: stored in the comment's likes array
        likes = comment.get("likes", [])
        if user_id in likes:
            await db.comments.update_one(
                {"_id": ObjectId(comment_id)},
                {
                    "$pull": {"likes": user_id},
                    "$inc": {"likes_count": -1}
                }
            )
            action = "unliked"
        else:
            await db.comments.update_one(
                {"_id": ObjectId(comment_id)},
                {
                    "$addToSet": {"likes": user_id},
                    "$inc": {"likes_count": 1}
                }
            )
            action = "liked"

    return {
        "message": f"Comment {action}",
        "comment_id": comment_id,
        "anonymous": is_anonymous
    }