# API Documentation

## Base URL
- Development: `http://localhost:8000`
- Production: `https://your-domain.com`

## Authentication

All protected endpoints require JWT token in Authorization header:
```
Authorization: Bearer <access_token>
```

### Register User
```http
POST /auth/register
Content-Type: application/json

{
  "username": "johndoe",
  "email": "john@example.com",
  "password": "securepass123",
  "full_name": "John Doe"
}

Response: 201 Created
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

### Login
```http
POST /auth/login
Content-Type: application/json

{
  "email": "john@example.com",
  "password": "securepass123"
}

Response: 200 OK
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

### Refresh Token
```http
POST /auth/refresh
Content-Type: application/json

{
  "refresh_token": "eyJ..."
}

Response: 200 OK
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

### Get Current User
```http
GET /auth/me
Authorization: Bearer <token>

Response: 200 OK
{
  "id": "507f1f77bcf86cd799439011",
  "username": "johndoe",
  "email": "john@example.com",
  "full_name": "John Doe",
  "bio": null,
  "profile_picture": null,
  "ai_assist_enabled": false,
  "created_at": "2026-01-22T10:00:00Z"
}
```

## Posts & Feeds

### Create Public Post
```http
POST /posts/public
Authorization: Bearer <token>
Content-Type: application/json

{
  "content": "Hello world!",
  "media_urls": [
    "https://res.cloudinary.com/..."
  ]
}

Response: 201 Created
{
  "id": "507f1f77bcf86cd799439011",
  "user_id": "507f1f77bcf86cd799439012",
  "username": "johndoe",
  "content": "Hello world!",
  "media_urls": ["https://..."],
  "is_anonymous": false,
  "likes_count": 0,
  "comments_count": 0,
  "created_at": "2026-01-22T10:00:00Z"
}
```

### Create Anonymous Post
```http
POST /posts/anonymous
Authorization: Bearer <token>
Content-Type: application/json

{
  "content": "Anonymous thoughts...",
  "media_urls": []
}

Response: 201 Created
{
  "id": "507f1f77bcf86cd799439011",
  "user_id": null,
  "username": null,
  "content": "Anonymous thoughts...",
  "media_urls": [],
  "is_anonymous": true,
  "likes_count": 0,
  "comments_count": 0,
  "created_at": "2026-01-22T10:00:00Z"
}
```

### Get Public Feed (ML-Ranked)
```http
GET /feed/public?limit=20&offset=0
Authorization: Bearer <token>

Response: 200 OK
[
  {
    "id": "507f1f77bcf86cd799439011",
    "user_id": "507f1f77bcf86cd799439012",
    "username": "johndoe",
    "content": "Hello world!",
    "media_urls": [],
    "is_anonymous": false,
    "likes_count": 5,
    "comments_count": 2,
    "created_at": "2026-01-22T10:00:00Z"
  }
]
```

### Like/Unlike Post
```http
POST /posts/{post_id}/like
Authorization: Bearer <token>

Response: 200 OK
{
  "message": "Post liked",
  "post_id": "507f1f77bcf86cd799439011"
}
```

### Create Comment
```http
POST /posts/{post_id}/comments
Authorization: Bearer <token>
Content-Type: application/json

{
  "content": "Great post!"
}

Response: 201 Created
{
  "id": "507f1f77bcf86cd799439013",
  "post_id": "507f1f77bcf86cd799439011",
  "user_id": "507f1f77bcf86cd799439012",
  "username": "johndoe",
  "content": "Great post!",
  "created_at": "2026-01-22T10:05:00Z"
}
```

## Messaging

### Send Message
```http
POST /messages/send
Authorization: Bearer <token>
Content-Type: application/json

{
  "receiver_id": "507f1f77bcf86cd799439014",
  "content": "Hey, how are you?"
}

Response: 201 Created
{
  "id": "507f1f77bcf86cd799439015",
  "conversation_id": "abc123...",
  "sender_id": "507f1f77bcf86cd799439012",
  "receiver_id": "507f1f77bcf86cd799439014",
  "content": "Hey, how are you?",
  "timestamp": "2026-01-22T10:00:00Z",
  "read": false
}
```

### Get Message Thread
```http
GET /messages/thread/{other_user_id}?limit=50
Authorization: Bearer <token>

Response: 200 OK
[
  {
    "id": "507f1f77bcf86cd799439015",
    "conversation_id": "abc123...",
    "sender_id": "507f1f77bcf86cd799439012",
    "receiver_id": "507f1f77bcf86cd799439014",
    "content": "Hey, how are you?",
    "timestamp": "2026-01-22T10:00:00Z",
    "read": true
  }
]
```

### Get Conversations List
```http
GET /messages/conversations
Authorization: Bearer <token>

Response: 200 OK
[
  {
    "conversation_id": "abc123...",
    "other_user": {
      "id": "507f1f77bcf86cd799439014",
      "username": "janedoe",
      "full_name": "Jane Doe",
      "profile_picture": null
    },
    "last_message": {
      "content": "See you later!",
      "timestamp": "2026-01-22T10:30:00Z",
      "sender_id": "507f1f77bcf86cd799439014"
    },
    "unread_count": 2
  }
]
```

### Get Conversation State
```http
GET /conversation/state/{conversation_id}
Authorization: Bearer <token>

Response: 200 OK
{
  "conversation_id": "abc123...",
  "dominant_tone": "friendly",
  "emotional_trend": "stable",
  "recent_conflict": false,
  "user_role": "balanced",
  "allowed_response_styles": ["playful", "neutral", "friendly"],
  "last_updated": "2026-01-22T10:30:00Z"
}
```

## AI Assistance

### Get AI Suggestions
```http
POST /ai/suggestions
Authorization: Bearer <token>
Content-Type: application/json

{
  "conversation_id": "abc123...",
  "context_limit": 5
}

Response: 200 OK
{
  "suggestions": [
    {
      "suggestion": "That sounds great! Let's do it.",
      "tone": "friendly",
      "confidence": 0.85
    },
    {
      "suggestion": "I'm down for that, when works for you?",
      "tone": "playful",
      "confidence": 0.80
    },
    {
      "suggestion": "Sounds good to me!",
      "tone": "neutral",
      "confidence": 0.75
    }
  ],
  "conversation_state": {
    "conversation_id": "abc123...",
    "dominant_tone": "friendly",
    "emotional_trend": "stable",
    "recent_conflict": false,
    "user_role": "balanced",
    "allowed_response_styles": ["playful", "neutral", "friendly"],
    "last_updated": "2026-01-22T10:30:00Z"
  }
}
```

### Toggle AI Assistance
```http
POST /ai/toggle-assist
Authorization: Bearer <token>

Response: 200 OK
{
  "ai_assist_enabled": true,
  "message": "AI assistance enabled"
}
```

### Get AI Status
```http
GET /ai/status
Authorization: Bearer <token>

Response: 200 OK
{
  "ai_assist_enabled": true,
  "model": "gemini-pro",
  "features": [
    "Context-aware suggestions",
    "Conversation state analysis",
    "Tone matching",
    "Caribbean dialect support"
  ]
}
```

## ML & Recommendations

### Record Interaction
```http
POST /ml/interaction
Authorization: Bearer <token>
Content-Type: application/json

{
  "post_id": "507f1f77bcf86cd799439011",
  "interaction_type": "like",
  "dwell_time": 15
}

Response: 200 OK
{
  "message": "Interaction recorded",
  "interaction_type": "like",
  "post_id": "507f1f77bcf86cd799439011"
}
```

### Get Recommendations
```http
POST /ml/recommendations
Authorization: Bearer <token>
Content-Type: application/json

{
  "limit": 10,
  "feed_type": "mixed"
}

Response: 200 OK
[
  {
    "id": "507f1f77bcf86cd799439011",
    "user_id": "507f1f77bcf86cd799439012",
    "username": "johndoe",
    "content": "Check this out!",
    "media_urls": [],
    "is_anonymous": false,
    "likes_count": 10,
    "comments_count": 3,
    "created_at": "2026-01-22T09:00:00Z"
  }
]
```

### Get Feed Score Transparency
```http
GET /ml/feed-score/{post_id}
Authorization: Bearer <token>

Response: 200 OK
{
  "post_id": "507f1f77bcf86cd799439011",
  "scoring": {
    "post_id": "507f1f77bcf86cd799439011",
    "ml_relevance_score": 0.75,
    "freshness_score": 0.85,
    "engagement_score": 0.65,
    "diversity_penalty": 0.10,
    "final_score": 0.725
  },
  "explanation": {
    "ml_relevance": "Based on your interaction history and preferences",
    "freshness": "How recent the post is",
    "engagement": "Likes and comments from other users",
    "diversity_penalty": "Reduced if too similar to recent content"
  }
}
```

### Get ML Statistics
```http
GET /ml/stats
Authorization: Bearer <token>

Response: 200 OK
{
  "total_interactions": 45,
  "interactions_by_type": {
    "like": 25,
    "comment": 12,
    "view": 8
  },
  "feed_preferences": {
    "public_posts_interacted": 30,
    "anonymous_posts_interacted": 15
  },
  "ml_enabled": true,
  "personalization_active": true
}
```

## Error Responses

### 400 Bad Request
```json
{
  "detail": "Invalid post ID"
}
```

### 401 Unauthorized
```json
{
  "detail": "Could not validate credentials"
}
```

### 403 Forbidden
```json
{
  "detail": "AI assistance not enabled. Enable in settings first."
}
```

### 404 Not Found
```json
{
  "detail": "Post not found"
}
```

### 429 Too Many Requests
```json
{
  "detail": "Rate limit exceeded. Try again in 300 seconds"
}
```

### 500 Internal Server Error
```json
{
  "detail": "Internal server error",
  "type": "internal_error"
}
```

## Rate Limits

- **General API**: 60 requests/minute per user
- **Login**: 5 attempts/15 minutes per email
- **Anonymous Posts**: 10 posts/hour per user
- **AI Requests**: 20 requests/hour per user

## Interactive Documentation

Visit `/docs` when the server is running for interactive Swagger UI documentation.
