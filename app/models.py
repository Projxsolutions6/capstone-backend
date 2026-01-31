from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List, Literal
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
    content: str = Field(..., min_length=1, max_length=2000)

class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    sender_id: str
    receiver_id: str
    content: str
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

# Update forward references
SearchResult.model_rebuild()