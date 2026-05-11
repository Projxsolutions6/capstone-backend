"""
app/routes/stories.py
──────────────────────
Stories endpoints

Stories expire automatically after 24 hours (MongoDB TTL index on `expires_at`).

Endpoints
---------
POST   /stories                    Create a story (text / photo / video)
POST   /stories/upload-media       Upload story photo or video → returns Cloudinary URL
GET    /stories/feed               Stories from followed users (grouped by user)
GET    /stories/my                 Own stories (all, including expired)
GET    /stories/{story_id}         Single story
DELETE /stories/{story_id}         Delete own story
POST   /stories/{story_id}/view    Record a story view
POST   /stories/{story_id}/react   React to a story
POST   /stories/{story_id}/like    Toggle like on a story
GET    /stories/{story_id}/likes   Liker list (own stories only)
POST   /stories/{story_id}/reply   Send a text reply to a story
GET    /stories/{story_id}/replies Story replies (owner sees all; others see own)
GET    /stories/{story_id}/viewers Story viewer list (own stories only)

Security applied at every create / view endpoint:
  - Moderation check (profanity, threats, scam, phishing)
  - URL safety scan on text content
  - Scam pattern detection
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta
from typing import List, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.auth import get_current_user, get_optional_user
from app.cloudinary_utils import uploader
from app.database import get_database
from app.models import (
    StoryCreate,
    StoryFeedItem,
    StoryLikeResponse,
    StoryReactionCreate,
    StoryReactionResponse,
    StoryReplyCreate,
    StoryReplyResponse,
    StoryResponse,
)
from app.services.moderation import content_moderator
from app.services.scam_detector import scam_detector
from app.services.url_safety import url_safety_checker
from app.websocket_manager import manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/stories", tags=["Stories"])


def _generate_conversation_id(user_id_1: str, user_id_2: str) -> str:
    """Generate a deterministic conversation ID from two user IDs (order-independent)."""
    ids = sorted([user_id_1, user_id_2])
    return hashlib.sha256(f"{ids[0]}:{ids[1]}".encode()).hexdigest()

STORY_TTL_HOURS = 24


# ── Helpers ────────────────────────────────────────────────────────────────────

def _validate_object_id(value: str, label: str = "ID") -> ObjectId:
    if not ObjectId.is_valid(value):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid {label}")
    return ObjectId(value)


async def _build_story_response(
    story: dict,
    author: dict,
    viewer_id: Optional[str],
    db,
) -> StoryResponse:
    """Convert a raw MongoDB story document to StoryResponse."""
    story_id = str(story["_id"])

    # Check if viewer has seen / liked this story
    has_viewed = False
    has_liked = False
    if viewer_id:
        has_viewed = await db.story_views.find_one(
            {"story_id": story_id, "viewer_id": viewer_id}
        ) is not None
        has_liked = await db.story_likes.find_one(
            {"story_id": story_id, "user_id": viewer_id}
        ) is not None

    # URL safety scan on text content (cached, fast)
    url_warnings: list = []
    text = story.get("text_content") or ""
    if text:
        scan = await url_safety_checker.scan_text(text)
        url_warnings = url_safety_checker.get_warnings(scan)

    like_count = await db.story_likes.count_documents({"story_id": story_id})
    reply_count = await db.story_replies.count_documents({"story_id": story_id})

    # Fetch shared post data if this story is a post share
    shared_post_id = story.get("shared_post_id")
    shared_post_dict = None
    if shared_post_id and ObjectId.is_valid(shared_post_id):
        post_doc = await db.posts.find_one({"_id": ObjectId(shared_post_id)})
        if post_doc:
            shared_post_dict = {
                "id": str(post_doc["_id"]),
                "content": post_doc.get("content", ""),
                "media_urls": post_doc.get("media_urls", []),
                "is_anonymous": post_doc.get("is_anonymous", False),
                "likes_count": post_doc.get("likes_count", 0),
                "comments_count": post_doc.get("comments_count", 0),
                "created_at": post_doc["created_at"].isoformat(),
            }

    return StoryResponse(
        id=story_id,
        user_id=str(story["user_id"]),
        username=author.get("username", ""),
        full_name=author.get("full_name", ""),
        profile_picture=author.get("profile_picture"),
        is_verified=author.get("is_verified", False),
        content_type=story["content_type"],
        text_content=story.get("text_content"),
        media_url=story.get("media_url"),
        background_color=story.get("background_color", "#000000"),
        font_style=story.get("font_style", "default"),
        shared_post_id=shared_post_id,
        shared_post=shared_post_dict,
        created_at=story["created_at"],
        expires_at=story["expires_at"],
        view_count=story.get("view_count", 0),
        reaction_count=story.get("reaction_count", 0),
        like_count=like_count,
        reply_count=reply_count,
        has_viewed=has_viewed,
        has_liked=has_liked,
        url_warnings=url_warnings,
    )


# ── Create story ───────────────────────────────────────────────────────────────

@router.post("", response_model=StoryResponse, status_code=status.HTTP_201_CREATED)
async def create_story(
    story_data: StoryCreate,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Create a new story.

    * **text** stories: provide `text_content`, `background_color`, `font_style`.
    * **photo** / **video** stories: upload media first via `POST /stories/upload-media`,
      then pass the returned URL as `media_url`.

    Stories expire automatically after 24 hours.
    """
    user_id = str(current_user["_id"])
    now = datetime.utcnow()

    # ── Validate shared post (if provided) ─────────────────────────────────────
    if story_data.shared_post_id:
        if not ObjectId.is_valid(story_data.shared_post_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid shared_post_id"
            )
        post_exists = await db.posts.find_one({"_id": ObjectId(story_data.shared_post_id)})
        if not post_exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Shared post not found"
            )

    # ── Content moderation ─────────────────────────────────────────────────────
    text_to_check = story_data.text_content or ""
    if text_to_check:
        mod_result = content_moderator.moderate(text_to_check)
        if mod_result.action == "block":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=mod_result.reason or "Story content violates community guidelines",
            )

        # Scam / social-engineering check
        scam_result = scam_detector.detect(text_to_check)
        if scam_result.warning_level == "critical":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=scam_result.warning_message or "Story content flagged for potential scam",
            )

    # ── Persist ────────────────────────────────────────────────────────────────
    doc = {
        "user_id": user_id,
        "content_type": story_data.content_type,
        "text_content": story_data.text_content,
        "media_url": story_data.media_url,
        "background_color": story_data.background_color,
        "font_style": story_data.font_style,
        "shared_post_id": story_data.shared_post_id,
        "created_at": now,
        "expires_at": now + timedelta(hours=STORY_TTL_HOURS),
        "view_count": 0,
        "reaction_count": 0,
    }
    result = await db.stories.insert_one(doc)
    doc["_id"] = result.inserted_id

    logger.info("Story created by user %s (type=%s)", user_id, story_data.content_type)

    return await _build_story_response(doc, current_user, viewer_id=user_id, db=db)


# ── Upload story media ─────────────────────────────────────────────────────────

@router.post("/upload-media")
async def upload_story_media(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    """
    Upload a photo or video for use in a story.

    * Images: max 10MB (JPG, PNG, GIF, WebP)
    * Videos: max 50MB (MP4, MOV, AVI, WebM)

    Returns a `media_url` to pass to `POST /stories`.
    """
    user_id = str(current_user["_id"])
    content_type = file.content_type or ""

    if content_type.startswith("image/"):
        result = await uploader.upload_story_image(file=file, user_id=user_id)
        media_type = "photo"
    elif content_type.startswith("video/"):
        result = await uploader.upload_story_video(file=file, user_id=user_id)
        media_type = "video"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be an image or video",
        )

    return {
        "message": "Media uploaded successfully",
        "media_url": result["url"],
        "public_id": result["public_id"],
        "resource_type": result["resource_type"],
        "media_type": media_type,
    }


# ── Stories feed ───────────────────────────────────────────────────────────────

@router.get("/feed", response_model=List[StoryFeedItem])
async def get_stories_feed(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Get active stories from users the current user follows, plus own stories.
    Stories are grouped by user; own stories appear first.
    """
    user_id = str(current_user["_id"])
    now = datetime.utcnow()

    # Collect followed user IDs
    cursor = db.follows.find({"follower_id": user_id}, {"following_id": 1})
    follows = await cursor.to_list(length=500)
    followed_ids = [f["following_id"] for f in follows]

    # Include own ID so own stories appear in the feed
    all_ids = [user_id] + followed_ids

    # Fetch active stories (not expired) for all those users
    cursor = db.stories.find(
        {"user_id": {"$in": all_ids}, "expires_at": {"$gt": now}},
        sort=[("created_at", -1)],
    )
    raw_stories = await cursor.to_list(length=500)

    if not raw_stories:
        return []

    # Batch-load user documents
    unique_user_ids = list({s["user_id"] for s in raw_stories})
    cursor = db.users.find(
        {"_id": {"$in": [ObjectId(uid) for uid in unique_user_ids if ObjectId.is_valid(uid)]}},
        {"_id": 1, "username": 1, "full_name": 1, "profile_picture": 1, "is_verified": 1},
    )
    user_docs = await cursor.to_list(length=500)
    user_map = {str(u["_id"]): u for u in user_docs}

    # Batch-load views and likes for this viewer
    story_ids = [str(s["_id"]) for s in raw_stories]
    cursor = db.story_views.find({"story_id": {"$in": story_ids}, "viewer_id": user_id})
    view_docs = await cursor.to_list(length=2000)
    viewed_story_ids = {v["story_id"] for v in view_docs}

    cursor = db.story_likes.find({"story_id": {"$in": story_ids}, "user_id": user_id})
    like_docs = await cursor.to_list(length=2000)
    liked_story_ids = {lk["story_id"] for lk in like_docs}

    # Batch-load like counts and reply counts per story
    like_count_map: dict = {}
    reply_count_map: dict = {}
    for sid in story_ids:
        like_count_map[sid] = await db.story_likes.count_documents({"story_id": sid})
        reply_count_map[sid] = await db.story_replies.count_documents({"story_id": sid})

    # Batch URL safety scan — only for text stories
    url_warnings_map: dict = {}
    for story in raw_stories:
        text = story.get("text_content") or ""
        if text:
            scan = await url_safety_checker.scan_text(text)
            url_warnings_map[str(story["_id"])] = url_safety_checker.get_warnings(scan)

    # Group by user
    groups: dict = {}
    for story in raw_stories:
        uid = story["user_id"]
        if uid not in groups:
            groups[uid] = []
        groups[uid].append(story)

    # Build response: own stories first, then others
    feed_items: List[StoryFeedItem] = []
    ordered_ids = [user_id] + [uid for uid in unique_user_ids if uid != user_id]

    for uid in ordered_ids:
        if uid not in groups:
            continue
        author = user_map.get(uid, {})
        stories_for_user = groups[uid]
        story_responses = []
        has_unseen = False

        for story in stories_for_user:
            sid = str(story["_id"])
            has_viewed = sid in viewed_story_ids
            if not has_viewed:
                has_unseen = True

            story_responses.append(
                StoryResponse(
                    id=sid,
                    user_id=uid,
                    username=author.get("username", ""),
                    full_name=author.get("full_name", ""),
                    profile_picture=author.get("profile_picture"),
                    is_verified=author.get("is_verified", False),
                    content_type=story["content_type"],
                    text_content=story.get("text_content"),
                    media_url=story.get("media_url"),
                    background_color=story.get("background_color", "#000000"),
                    font_style=story.get("font_style", "default"),
                    shared_post_id=story.get("shared_post_id"),
                    created_at=story["created_at"],
                    expires_at=story["expires_at"],
                    view_count=story.get("view_count", 0),
                    reaction_count=story.get("reaction_count", 0),
                    like_count=like_count_map.get(sid, 0),
                    reply_count=reply_count_map.get(sid, 0),
                    has_viewed=has_viewed,
                    has_liked=sid in liked_story_ids,
                    url_warnings=url_warnings_map.get(sid, []),
                )
            )

        feed_items.append(
            StoryFeedItem(
                user_id=uid,
                username=author.get("username", ""),
                full_name=author.get("full_name", ""),
                profile_picture=author.get("profile_picture"),
                is_verified=author.get("is_verified", False),
                stories=story_responses,
                has_unseen=has_unseen,
            )
        )

    return feed_items


# ── Own stories ────────────────────────────────────────────────────────────────

@router.get("/my", response_model=List[StoryResponse])
async def get_my_stories(
    include_expired: bool = Query(default=False),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """Get own stories. By default returns only active (non-expired) stories."""
    user_id = str(current_user["_id"])
    query: dict = {"user_id": user_id}
    if not include_expired:
        query["expires_at"] = {"$gt": datetime.utcnow()}

    cursor = db.stories.find(query, sort=[("created_at", -1)])
    stories = await cursor.to_list(length=100)

    return [
        await _build_story_response(s, current_user, viewer_id=user_id, db=db)
        for s in stories
    ]


# ── Single story ───────────────────────────────────────────────────────────────

@router.get("/{story_id}", response_model=StoryResponse)
async def get_story(
    story_id: str,
    current_user: Optional[dict] = Depends(get_optional_user),
    db=Depends(get_database),
):
    """Get a single story by ID."""
    oid = _validate_object_id(story_id, "story ID")
    story = await db.stories.find_one({"_id": oid})

    if not story:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")

    if story["expires_at"] < datetime.utcnow():
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Story has expired")

    author = await db.users.find_one(
        {"_id": ObjectId(story["user_id"])},
        {"_id": 1, "username": 1, "full_name": 1, "profile_picture": 1, "is_verified": 1},
    )
    if not author:
        author = {}

    viewer_id = str(current_user["_id"]) if current_user else None
    return await _build_story_response(story, author, viewer_id=viewer_id, db=db)


# ── Delete story ───────────────────────────────────────────────────────────────

@router.delete("/{story_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_story(
    story_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """Delete own story (also removes associated views and reactions)."""
    oid = _validate_object_id(story_id, "story ID")
    story = await db.stories.find_one({"_id": oid})

    if not story:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")

    if story["user_id"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own stories",
        )

    # Delete story + associated data
    await db.stories.delete_one({"_id": oid})
    await db.story_views.delete_many({"story_id": story_id})
    await db.story_reactions.delete_many({"story_id": story_id})
    await db.story_likes.delete_many({"story_id": story_id})
    await db.story_replies.delete_many({"story_id": story_id})

    logger.info("Story %s deleted by user %s", story_id, str(current_user["_id"]))


# ── View story ─────────────────────────────────────────────────────────────────

@router.post("/{story_id}/view", status_code=status.HTTP_200_OK)
async def view_story(
    story_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """Record that the current user viewed a story (idempotent)."""
    oid = _validate_object_id(story_id, "story ID")
    story = await db.stories.find_one({"_id": oid, "expires_at": {"$gt": datetime.utcnow()}})

    if not story:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Story not found or has expired",
        )

    viewer_id = str(current_user["_id"])
    # Idempotent insert via upsert
    existing = await db.story_views.find_one({"story_id": story_id, "viewer_id": viewer_id})
    if not existing:
        await db.story_views.insert_one(
            {"story_id": story_id, "viewer_id": viewer_id, "viewed_at": datetime.utcnow()}
        )
        await db.stories.update_one({"_id": oid}, {"$inc": {"view_count": 1}})

    return {"message": "View recorded", "story_id": story_id}


# ── React to story ─────────────────────────────────────────────────────────────

@router.post("/{story_id}/react", response_model=StoryReactionResponse)
async def react_to_story(
    story_id: str,
    reaction: StoryReactionCreate,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    React to a story. Each user can have one active reaction per story
    (calling again replaces the previous reaction).
    """
    oid = _validate_object_id(story_id, "story ID")
    story = await db.stories.find_one({"_id": oid, "expires_at": {"$gt": datetime.utcnow()}})

    if not story:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Story not found or has expired",
        )

    user_id = str(current_user["_id"])
    existing = await db.story_reactions.find_one({"story_id": story_id, "user_id": user_id})

    if existing:
        await db.story_reactions.update_one(
            {"_id": existing["_id"]},
            {"$set": {"reaction_type": reaction.reaction_type, "updated_at": datetime.utcnow()}},
        )
    else:
        await db.story_reactions.insert_one(
            {
                "story_id": story_id,
                "user_id": user_id,
                "reaction_type": reaction.reaction_type,
                "created_at": datetime.utcnow(),
            }
        )
        await db.stories.update_one({"_id": oid}, {"$inc": {"reaction_count": 1}})

    total = await db.story_reactions.count_documents({"story_id": story_id})
    return StoryReactionResponse(
        story_id=story_id,
        reaction_type=reaction.reaction_type,
        total_reactions=total,
    )


# ── Like / unlike story ────────────────────────────────────────────────────────

@router.post("/{story_id}/like", response_model=StoryLikeResponse)
async def like_story(
    story_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Toggle a like on a story. Calling once likes it; calling again unlikes it.
    Cannot like your own story.
    """
    oid = _validate_object_id(story_id, "story ID")
    story = await db.stories.find_one({"_id": oid, "expires_at": {"$gt": datetime.utcnow()}})

    if not story:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Story not found or has expired",
        )

    user_id = str(current_user["_id"])
    if story["user_id"] == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot like your own story",
        )

    existing = await db.story_likes.find_one({"story_id": story_id, "user_id": user_id})

    if existing:
        await db.story_likes.delete_one({"_id": existing["_id"]})
        liked = False
    else:
        await db.story_likes.insert_one(
            {"story_id": story_id, "user_id": user_id, "created_at": datetime.utcnow()}
        )
        liked = True

    like_count = await db.story_likes.count_documents({"story_id": story_id})
    return StoryLikeResponse(story_id=story_id, liked=liked, like_count=like_count)


@router.get("/{story_id}/likes")
async def get_story_likes(
    story_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Get the list of users who liked a story (own stories only).
    Returns liker profiles ordered by most recent like first.
    """
    oid = _validate_object_id(story_id, "story ID")
    story = await db.stories.find_one({"_id": oid})

    if not story:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")

    if story["user_id"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view likes on your own stories",
        )

    cursor = db.story_likes.find(
        {"story_id": story_id},
        sort=[("created_at", -1)],
    ).skip(offset).limit(limit)
    like_docs = await cursor.to_list(length=limit)

    liker_ids = [lk["user_id"] for lk in like_docs]
    if not liker_ids:
        return {"likers": [], "total": 0}

    cursor = db.users.find(
        {"_id": {"$in": [ObjectId(uid) for uid in liker_ids if ObjectId.is_valid(uid)]}},
        {"_id": 1, "username": 1, "full_name": 1, "profile_picture": 1, "is_verified": 1},
    )
    user_docs = await cursor.to_list(length=limit)
    user_map = {str(u["_id"]): u for u in user_docs}

    likers = []
    for lk in like_docs:
        uid = lk["user_id"]
        u = user_map.get(uid, {})
        likers.append(
            {
                "user_id": uid,
                "username": u.get("username", "Unknown"),
                "full_name": u.get("full_name", ""),
                "profile_picture": u.get("profile_picture"),
                "is_verified": u.get("is_verified", False),
                "liked_at": lk["created_at"],
            }
        )

    total = await db.story_likes.count_documents({"story_id": story_id})
    return {"likers": likers, "total": total}


# ── Reply to story ─────────────────────────────────────────────────────────────

@router.post("/{story_id}/reply", response_model=StoryReplyResponse, status_code=status.HTTP_201_CREATED)
async def reply_to_story(
    story_id: str,
    reply: StoryReplyCreate,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Send a text reply to a story. The story owner can see all replies via
    `GET /stories/{story_id}/replies`. The story must be active (not expired).
    """
    oid = _validate_object_id(story_id, "story ID")
    story = await db.stories.find_one({"_id": oid, "expires_at": {"$gt": datetime.utcnow()}})

    if not story:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Story not found or has expired",
        )

    # Content moderation
    mod_result = content_moderator.moderate(reply.content)
    if mod_result.action == "block":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=mod_result.reason or "Reply content violates community guidelines",
        )

    scam_result = scam_detector.detect(reply.content)
    if scam_result.warning_level == "critical":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=scam_result.warning_message or "Reply content flagged for potential scam",
        )

    sender_id = str(current_user["_id"])
    story_owner_id = story["user_id"]
    now = datetime.utcnow()

    # Persist into story_replies collection (existing behaviour)
    reply_doc = {
        "story_id": story_id,
        "story_owner_id": story_owner_id,
        "sender_id": sender_id,
        "content": reply.content,
        "created_at": now,
    }
    result = await db.story_replies.insert_one(reply_doc)
    reply_id = str(result.inserted_id)

    # --- Link reply into the conversation / messaging system ---
    # Replying to your own story is a no-op for the conversation thread.
    if sender_id != story_owner_id:
        conversation_id = _generate_conversation_id(sender_id, story_owner_id)

        message_doc = {
            "conversation_id": conversation_id,
            "sender_id": sender_id,
            "receiver_id": story_owner_id,
            "content": reply.content,
            "story_id": story_id,          # marks this as a story-reply message
            "story_reply_id": reply_id,
            "timestamp": now,
            "read": False,
        }
        await db.messages.insert_one(message_doc)

        # Real-time delivery to the story owner if they are online
        if manager.is_user_online(story_owner_id):
            await manager.send_personal_message(
                message={
                    "type": "new_message",
                    "data": {
                        "conversation_id": conversation_id,
                        "sender_id": sender_id,
                        "receiver_id": story_owner_id,
                        "content": reply.content,
                        "story_id": story_id,
                        "story_reply_id": reply_id,
                        "timestamp": now.isoformat(),
                        "read": False,
                    },
                },
                user_id=story_owner_id,
            )

    logger.info("Story reply %s on story %s by user %s", reply_id, story_id, sender_id)

    return StoryReplyResponse(
        id=reply_id,
        story_id=story_id,
        sender_id=sender_id,
        sender_username=current_user.get("username", ""),
        sender_full_name=current_user.get("full_name", ""),
        sender_profile_picture=current_user.get("profile_picture"),
        content=reply.content,
        created_at=now,
    )


@router.get("/{story_id}/replies", response_model=List[StoryReplyResponse])
async def get_story_replies(
    story_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Get replies for a story.

    * **Story owner**: sees all replies.
    * **Other users**: see only their own replies.
    """
    oid = _validate_object_id(story_id, "story ID")
    story = await db.stories.find_one({"_id": oid})

    if not story:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")

    user_id = str(current_user["_id"])
    is_owner = story["user_id"] == user_id

    query = {"story_id": story_id}
    if not is_owner:
        query["sender_id"] = user_id

    cursor = db.story_replies.find(
        query, sort=[("created_at", -1)]
    ).skip(offset).limit(limit)
    reply_docs = await cursor.to_list(length=limit)

    if not reply_docs:
        return []

    sender_ids = list({r["sender_id"] for r in reply_docs})
    cursor = db.users.find(
        {"_id": {"$in": [ObjectId(sid) for sid in sender_ids if ObjectId.is_valid(sid)]}},
        {"_id": 1, "username": 1, "full_name": 1, "profile_picture": 1},
    )
    user_docs = await cursor.to_list(length=limit)
    user_map = {str(u["_id"]): u for u in user_docs}

    responses = []
    for r in reply_docs:
        sender = user_map.get(r["sender_id"], {})
        responses.append(
            StoryReplyResponse(
                id=str(r["_id"]),
                story_id=story_id,
                sender_id=r["sender_id"],
                sender_username=sender.get("username", "Unknown"),
                sender_full_name=sender.get("full_name", ""),
                sender_profile_picture=sender.get("profile_picture"),
                content=r["content"],
                created_at=r["created_at"],
            )
        )
    return responses


# ── Story viewers ──────────────────────────────────────────────────────────────

@router.get("/{story_id}/viewers")
async def get_story_viewers(
    story_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_database),
):
    """
    Get the list of users who viewed a story (own stories only).
    Returns viewer profiles ordered by most recent view first.
    """
    oid = _validate_object_id(story_id, "story ID")
    story = await db.stories.find_one({"_id": oid})

    if not story:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")

    if story["user_id"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view viewers of your own stories",
        )

    cursor = db.story_views.find(
        {"story_id": story_id},
        sort=[("viewed_at", -1)],
    ).skip(offset).limit(limit)
    views = await cursor.to_list(length=limit)

    viewer_ids = [v["viewer_id"] for v in views]
    if not viewer_ids:
        return {"viewers": [], "total": 0}

    cursor = db.users.find(
        {"_id": {"$in": [ObjectId(vid) for vid in viewer_ids if ObjectId.is_valid(vid)]}},
        {"_id": 1, "username": 1, "full_name": 1, "profile_picture": 1, "is_verified": 1},
    )
    user_docs = await cursor.to_list(length=limit)
    user_map = {str(u["_id"]): u for u in user_docs}

    viewers = []
    for view in views:
        uid = view["viewer_id"]
        u = user_map.get(uid, {})
        viewers.append(
            {
                "user_id": uid,
                "username": u.get("username", "Unknown"),
                "full_name": u.get("full_name", ""),
                "profile_picture": u.get("profile_picture"),
                "is_verified": u.get("is_verified", False),
                "viewed_at": view["viewed_at"],
            }
        )

    total = await db.story_views.count_documents({"story_id": story_id})
    return {"viewers": viewers, "total": total}
