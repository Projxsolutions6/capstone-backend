from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from app.models import InteractionCreate, RecommendationRequest, PostResponse
from app.auth import get_current_user
from app.database import get_database
from app.ml_engine import ml_engine
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ml", tags=["ML & Recommendations"])

@router.post("/interaction")
async def record_interaction(
    interaction_data: InteractionCreate,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Record user interaction for ML training
    
    Interaction types:
    - like: User liked a post
    - comment: User commented on a post
    - view: User viewed a post
    - share: User shared a post
    
    Dwell time is optional but useful for engagement metrics
    """
    post_id = interaction_data.post_id
    
    # Validate post exists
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
    
    # Record interaction
    await ml_engine.record_interaction(
        user_id=str(current_user["_id"]),
        post_id=post_id,
        interaction_type=interaction_data.interaction_type,
        dwell_time=interaction_data.dwell_time
    )
    
    logger.info(f"Interaction recorded: {interaction_data.interaction_type} on post {post_id} by user {current_user['username']}")
    
    return {
        "message": "Interaction recorded",
        "interaction_type": interaction_data.interaction_type,
        "post_id": post_id
    }

@router.post("/recommendations", response_model=List[PostResponse])
async def get_recommendations(
    request_data: RecommendationRequest,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get personalized content recommendations
    
    ML Features:
    - User interaction history
    - Content type preferences
    - Engagement patterns
    - Anonymous vs public behavior
    
    Feed Ranking Logic:
    - ML relevance scoring (50% weight)
    - Freshness score (20% weight)
    - Engagement score (20% weight)
    - Diversity penalty (10% weight)
    
    This ensures:
    - Personalized content
    - Fresh discoveries
    - Avoiding echo chambers
    """
    user_id = str(current_user["_id"])
    
    # Get recommendations using ML engine
    recommendations = await ml_engine.get_recommendations(
        user_id=user_id,
        feed_type=request_data.feed_type,
        limit=request_data.limit
    )
    
    # Convert to response format
    response = []
    for item in recommendations:
        post = item["post"]
        
        # Handle anonymous vs public posts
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
    
    logger.info(f"Recommendations generated for user {current_user['username']}: {len(response)} posts")
    
    return response

@router.get("/feed-score/{post_id}")
async def get_feed_score(
    post_id: str,
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get detailed feed scoring for a post
    
    Shows transparency in ML ranking:
    - ML relevance score
    - Freshness score
    - Engagement score
    - Diversity penalty
    - Final combined score
    """
    # Validate post ID
    if not ObjectId.is_valid(post_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid post ID"
        )
    
    # Get post
    post = await db.posts.find_one({"_id": ObjectId(post_id)})
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found"
        )
    
    # Compute score
    score_data = await ml_engine.compute_final_score(
        user_id=str(current_user["_id"]),
        post=post
    )
    
    return {
        "post_id": post_id,
        "scoring": score_data,
        "explanation": {
            "ml_relevance": "Based on your interaction history and preferences",
            "freshness": "How recent the post is",
            "engagement": "Likes and comments from other users",
            "diversity_penalty": "Reduced if too similar to recent content"
        }
    }

@router.get("/stats")
async def get_ml_stats(
    current_user = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get ML statistics for current user
    
    Transparency feature: Shows user their interaction patterns
    """
    user_id = str(current_user["_id"])
    
    # Get interaction counts by type
    pipeline = [
        {"$match": {"user_id": user_id}},
        {"$group": {
            "_id": "$interaction_type",
            "count": {"$sum": 1}
        }}
    ]
    
    interaction_stats = await db.interactions.aggregate(pipeline).to_list(length=10)
    
    # Get total interactions
    total_interactions = sum(stat["count"] for stat in interaction_stats)
    
    # Get preference indicators
    interactions = await ml_engine.get_user_interaction_history(user_id, days=30)
    
    # Analyze preferences
    public_posts = 0
    anonymous_posts = 0
    
    for interaction in interactions:
        post_id = interaction.get("post_id")
        post = await db.posts.find_one({"_id": ObjectId(post_id)})
        
        if post:
            if post.get("is_anonymous", False):
                anonymous_posts += 1
            else:
                public_posts += 1
    
    return {
        "total_interactions": total_interactions,
        "interactions_by_type": {
            stat["_id"]: stat["count"]
            for stat in interaction_stats
        },
        "feed_preferences": {
            "public_posts_interacted": public_posts,
            "anonymous_posts_interacted": anonymous_posts
        },
        "ml_enabled": True,
        "personalization_active": total_interactions > 5
    }
