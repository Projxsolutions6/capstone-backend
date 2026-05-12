from pydantic import BaseModel, EmailStr, Field, validator, model_validator
from typing import Optional, List, Literal, Dict, Any
from datetime import datetime
from bson import ObjectId

class PyObjectId(ObjectId):
    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v):
        if not ObjectId.is_valid(v):
            raise ValueError("Invalid ObjectId")
        return ObjectId(v)

    @classmethod
    def __get_pydantic_json_schema__(cls, field_schema):
        field_schema.update(type="string")

# ==================== Auth Models ====================

class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=30)
    email: EmailStr
    password: str = Field(..., min_length=8)
    full_name: str = Field(..., min_length=1, max_length=100)
    
    @validator('username')
    def username_alphanumeric(cls, v):
        if not v.replace('_', '').isalnum():
            raise ValueError('Username must be alphanumeric (underscores allowed)')
        return v.lower()

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    user_id: str
    email: str
    exp: Optional[float] = None  # For token expiry

class RefreshTokenRequest(BaseModel):
    refresh_token: str

# ==================== User Models ====================

class UserProfile(BaseModel):
    id: str
    username: str
    email: str
    full_name: str
    bio: Optional[str] = None
    profile_picture: Optional[str] = None
    is_verified: bool = False  # NEW: Verified badge
    ai_assist_enabled: bool = False
    active_mode: Literal["public", "anonymous"] = "public"
    followers_count: int = 0  # NEW
    following_count: int = 0  # NEW
    posts_count: int = 0  # NEW
    created_at: datetime
    
    class Config:
        json_encoders = {ObjectId: str}

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    bio: Optional[str] = None
    profile_picture: Optional[str] = None
    ai_assist_enabled: Optional[bool] = None

class ModeSwitch(BaseModel):
    mode: Literal["public", "anonymous"]

class PublicUserProfile(BaseModel):
    """Public-facing user profile (excludes sensitive data)"""
    id: str
    username: str
    full_name: str
    bio: Optional[str] = None
    profile_picture: Optional[str] = None
    is_verified: bool = False  # NEW: Verified badge
    followers_count: int = 0  # NEW
    following_count: int = 0  # NEW
    posts_count: int = 0  # NEW
    is_following: bool = False  # NEW: Whether current user follows this user
    created_at: datetime
    
    class Config:
        json_encoders = {ObjectId: str}

# ==================== Follow Models ====================

class FollowAction(BaseModel):
    """Follow/unfollow action"""
    target_user_id: str

class FollowResponse(BaseModel):
    """Follow action response"""
    action: Literal["followed", "unfollowed"]
    target_user_id: str
    target_username: str
    followers_count: int
    following_count: int

# ==================== Search Models ====================

class SearchQuery(BaseModel):
    """Search query parameters"""
    query: str = Field(..., min_length=1, max_length=100)
    type: Literal["users", "posts", "all"] = "all"
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

class SearchResult(BaseModel):
    """Combined search results"""
    users: List[PublicUserProfile] = []
    posts: List['PostResponse'] = []
    total_users: int = 0
    total_posts: int = 0

# ==================== Post Models ====================

class PostCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)
    media_urls: Optional[List[str]] = []
    is_anonymous: bool = False

class PostResponse(BaseModel):
    id: str
    user_id: Optional[str] = None  # None for anonymous posts
    username: Optional[str] = None  # None for anonymous posts
    full_name: Optional[str] = None  # NEW: For display
    profile_picture: Optional[str] = None  # NEW: For avatar
    is_verified: Optional[bool] = False  # NEW: Verified badge
    content: str
    media_urls: List[str]
    is_anonymous: bool
    likes_count: int = 0
    comments_count: int = 0
    created_at: datetime
    
    class Config:
        json_encoders = {ObjectId: str}

class CommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)
    anonymous: Optional[bool] = False
    parent_comment_id: Optional[str] = None  # NEW: For replies

class LikeAction(BaseModel):
    """Optional body for like endpoint to support anonymous likes"""
    anonymous: Optional[bool] = False

class CommentResponse(BaseModel):
    id: str
    post_id: str
    user_id: Optional[str] = None  # None if anonymous
    username: Optional[str] = None  # None if anonymous
    full_name: Optional[str] = None  # NEW: For display
    profile_picture: Optional[str] = None  # NEW: For avatar
    is_verified: Optional[bool] = False  # NEW: Verified badge
    content: str
    is_anonymous: bool = False
    parent_comment_id: Optional[str] = None  # NEW: For replies
    replies_count: int = 0  # NEW: Count of replies
    likes_count: int = 0  # NEW: Comment likes
    created_at: datetime
    
    class Config:
        json_encoders = {ObjectId: str}

# ==================== Message Models ====================

class MessageSend(BaseModel):
    receiver_id: str
    content: Optional[str] = Field(None, min_length=1, max_length=2000)
    post_id: Optional[str] = None

    @model_validator(mode='after')
    def content_or_post_required(self):
        if not self.content and not self.post_id:
            raise ValueError("Either content or post_id must be provided")
        return self

class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    sender_id: str
    receiver_id: str
    content: Optional[str] = None
    type: str = "message"           # "message" | "post_share" | "story_reply"
    post_id: Optional[str] = None
    post: Optional[Dict[str, Any]] = None
    story_id: Optional[str] = None
    story_reply_id: Optional[str] = None
    sender_profile_picture: Optional[str] = None
    timestamp: datetime
    read: bool = False

    class Config:
        json_encoders = {ObjectId: str}

# ==================== Conversation Intelligence Models ====================

class ConversationSignal(BaseModel):
    signal: Literal["romantic", "flirty", "platonic", "professional", "conflict", "reconciliation"]
    confidence: float = Field(..., ge=0.0, le=1.0)
    timestamp: datetime

class ConversationState(BaseModel):
    conversation_id: str
    dominant_tone: str
    emotional_trend: str
    recent_conflict: bool
    user_role: Literal["initiator", "responder", "balanced"]
    allowed_response_styles: List[str]
    last_updated: datetime

class ConversationAnalysisRequest(BaseModel):
    conversation_id: str

# ==================== AI Assistance Models ====================

class AISuggestionRequest(BaseModel):
    conversation_id: str
    context_limit: int = Field(default=5, ge=1, le=10)

class AISuggestion(BaseModel):
    suggestion: str
    tone: str
    confidence: float

class AISuggestionsResponse(BaseModel):
    suggestions: List[AISuggestion]
    conversation_state: ConversationState

# ==================== Cyan AI Companion Models ====================

class CyanChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)

class CyanChatResponse(BaseModel):
    reply: str
    mood_detected: str
    conversation_id: str

class CyanTurn(BaseModel):
    role: str               # "user" | "cyan"
    content: str
    mood: Optional[str] = None
    timestamp: datetime

class CyanHistoryResponse(BaseModel):
    conversation_id: str
    turns: List[CyanTurn]

# ==================== ML & Feed Models ====================

class InteractionCreate(BaseModel):
    post_id: str
    interaction_type: Literal["like", "comment", "view", "share"]
    dwell_time: Optional[int] = None  # seconds

class FeedRequest(BaseModel):
    feed_type: Literal["public", "anonymous"] = "public"
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

class FeedScoreMetadata(BaseModel):
    post_id: str
    ml_relevance_score: float
    freshness_score: float
    engagement_score: float
    diversity_penalty: float
    final_score: float

class RecommendationRequest(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)
    feed_type: Literal["public", "anonymous", "mixed"] = "mixed"

# ==================== Story Models ====================

class StoryCreate(BaseModel):
    """Create a new story (text, photo, video, or shared post)."""
    content_type: Literal["text", "photo", "video"]
    text_content: Optional[str] = Field(None, max_length=500)
    media_url: Optional[str] = None
    background_color: Optional[str] = "#000000"
    font_style: Optional[str] = Field("default", pattern=r"^(default|bold|italic|script)$")
    shared_post_id: Optional[str] = None

    @validator("background_color")
    def validate_hex_color(cls, v):
        if v and not v.startswith("#"):
            raise ValueError("background_color must be a hex colour (e.g. #000000)")
        return v

    @model_validator(mode='after')
    def check_content_requirements(self):
        if self.shared_post_id:
            return self
        if self.content_type == "text" and not self.text_content:
            raise ValueError("text_content is required for text stories")
        if self.content_type in ("photo", "video") and not self.media_url:
            raise ValueError("media_url is required for photo/video stories")
        return self


class StoryResponse(BaseModel):
    """Public-facing story response."""
    id: str
    user_id: str
    username: str
    full_name: str
    profile_picture: Optional[str] = None
    is_verified: bool = False
    content_type: str                         # "text" | "photo" | "video"
    text_content: Optional[str] = None
    media_url: Optional[str] = None
    background_color: Optional[str] = "#000000"
    font_style: Optional[str] = "default"
    shared_post_id: Optional[str] = None
    shared_post: Optional[Dict[str, Any]] = None
    created_at: datetime
    expires_at: datetime
    view_count: int = 0
    reaction_count: int = 0
    like_count: int = 0
    reply_count: int = 0
    has_viewed: bool = False
    has_liked: bool = False
    url_warnings: List[Dict[str, Any]] = []

    class Config:
        json_encoders = {ObjectId: str}


class StoryFeedItem(BaseModel):
    """A single user's stories grouped for the feed."""
    user_id: str
    username: str
    full_name: str
    profile_picture: Optional[str] = None
    is_verified: bool = False
    stories: List[StoryResponse]
    has_unseen: bool = False                  # Any unseen stories from this user

    class Config:
        json_encoders = {ObjectId: str}


class StoryReactionCreate(BaseModel):
    reaction_type: Literal["heart", "laugh", "wow", "sad", "angry", "thumbs_up"]


class StoryReactionResponse(BaseModel):
    story_id: str
    reaction_type: str
    total_reactions: int


class StoryLikeResponse(BaseModel):
    story_id: str
    liked: bool          # True = liked, False = unliked
    like_count: int


class StoryReplyCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=500)


class StoryReplyResponse(BaseModel):
    id: str
    story_id: str
    sender_id: str
    sender_username: str
    sender_full_name: str
    sender_profile_picture: Optional[str] = None
    content: str
    created_at: datetime

    class Config:
        json_encoders = {ObjectId: str}


# ==================== Security / URL Safety Models ====================

class URLCheckRequest(BaseModel):
    url: str = Field(..., min_length=3, max_length=2000)


class URLCheckResponse(BaseModel):
    url: str
    is_safe: bool
    threat_type: Optional[str] = None
    confidence: float
    warning_message: Optional[str] = None


class ContentSecurityScanResult(BaseModel):
    """Result of scanning a piece of content for URLs and scam patterns."""
    url_warnings: List[Dict[str, Any]] = []
    scam_detected: bool = False
    scam_confidence: float = 0.0
    scam_types: List[str] = []
    warning_level: str = "none"


# Update forward references
SearchResult.model_rebuild()