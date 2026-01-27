# Complete API Endpoints Reference v2.0
## ✨ **Mode-Switching Ready**

This backend fully supports the frontend's mode-switching UX requirements.

## Base URL
- Development: `http://localhost:8000`
- Production: `https://your-api-domain.com`

---

## 🔐 AUTHENTICATION ENDPOINTS

### 1. Register New User
**POST /auth/register**

```json
{
  "username": "johndoe",
  "email": "john@example.com",
  "password": "SecurePass123!",
  "full_name": "John Doe"
}
```

**Response (201):**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

---

### 2. Login User
**POST /auth/login**

```json
{
  "email": "john@example.com",
  "password": "SecurePass123!"
}
```

**Response (200):**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

---

### 3. Refresh Access Token
**POST /auth/refresh**

```json
{
  "refresh_token": "eyJ..."
}
```

**Response (200):**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

---

### 4. Get Current User Profile
**GET /auth/me**  
**Auth:** Required

**Response (200):**
```json
{
  "id": "507f1f77bcf86cd799439011",
  "username": "johndoe",
  "email": "john@example.com",
  "full_name": "John Doe",
  "bio": "Software developer",
  "profile_picture": "https://...",
  "ai_assist_enabled": true,
  "active_mode": "public",
  "created_at": "2026-01-22T10:00:00Z"
}
```

---

## 👤 USER MANAGEMENT ENDPOINTS

### 5. Set Active Mode ⭐ **NEW**
**POST /users/set-mode**  
**Auth:** Required  
**Purpose:** Switch between public and anonymous mode (app-level)

```json
{
  "mode": "anonymous"
}
```

**Response (200):**
```json
{
  "active_mode": "anonymous",
  "message": "Mode switched to anonymous",
  "timestamp": "2026-01-22T10:30:00Z"
}
```

**Valid modes:** `"public"` | `"anonymous"`

---

### 6. Get Current Mode
**GET /users/mode**  
**Auth:** Required  
**Purpose:** Quick check of user's active mode

**Response (200):**
```json
{
  "active_mode": "public",
  "user_id": "507f1f77bcf86cd799439011"
}
```

---

### 7. Get Public User Profile
**GET /users/profile/{user_id}**  
**Auth:** None (Public)  
**Purpose:** View another user's public profile

**Response (200):**
```json
{
  "id": "507f1f77bcf86cd799439011",
  "username": "johndoe",
  "full_name": "John Doe",
  "bio": "Software developer",
  "profile_picture": "https://...",
  "created_at": "2026-01-22T10:00:00Z"
}
```

**Security:** No email, no private settings exposed

---

### 8. Update Profile
**PUT /users/profile**  
**Auth:** Required

```json
{
  "full_name": "John D. Doe",
  "bio": "Updated bio",
  "profile_picture": "https://...",
  "ai_assist_enabled": true
}
```

**Response (200):** Full UserProfile object

---

## 📝 POSTS & FEEDS ENDPOINTS

### 9. Create Public Post
**POST /posts/public**  
**Auth:** Required

```json
{
  "content": "Hello world! 🚀",
  "media_urls": ["https://..."],
  "is_anonymous": false
}
```

**Response (201):**
```json
{
  "id": "507f...",
  "user_id": "507f...",
  "username": "johndoe",
  "content": "Hello world! 🚀",
  "media_urls": ["https://..."],
  "is_anonymous": false,
  "likes_count": 0,
  "comments_count": 0,
  "created_at": "2026-01-22T10:00:00Z"
}
```

---

### 10. Create Anonymous Post
**POST /posts/anonymous**  
**Auth:** Required  
**Rate Limit:** 10 per hour

```json
{
  "content": "Anonymous thoughts...",
  "media_urls": []
}
```

**Response (201):**
```json
{
  "id": "507f...",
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

---

### 11. Get Public Feed
**GET /feed/public?limit=20&offset=0**  
**Auth:** Required

**Response:** Array of public PostResponse objects

---

### 12. Get Anonymous Feed
**GET /feed/anonymous?limit=20&offset=0**  
**Auth:** Required

**Response:** Array of anonymous PostResponse objects

---

### 13. Get Unified Feed ⭐ **NEW**
**GET /feed/unified?limit=20&offset=0**  
**Auth:** Required  
**Purpose:** Combined feed respecting active_mode

**Response (200):** Mixed array of posts

**Behavior:**
- If `active_mode == "anonymous"`: Boosts anonymous content (+30%)
- If `active_mode == "public"`: Balanced mix
- ML ranking applied across all content

---

### 14. Like/Unlike Post ⭐ **UPDATED**
**POST /posts/{post_id}/like**  
**Auth:** Required

**Request Body (Optional):**
```json
{
  "anonymous": true
}
```

**If omitted:** Uses user's `active_mode`

**Response (200):**
```json
{
  "message": "Post liked",
  "post_id": "507f...",
  "anonymous": true
}
```

**Security:** User ID always tracked internally for abuse prevention, but not exposed if anonymous

---

### 15. Create Comment ⭐ **UPDATED**
**POST /posts/{post_id}/comments**  
**Auth:** Required

```json
{
  "content": "Great post!",
  "anonymous": true
}
```

**If `anonymous` omitted:** Uses user's `active_mode`

**Response (201) - Anonymous:**
```json
{
  "id": "507f...",
  "post_id": "507f...",
  "user_id": null,
  "username": null,
  "content": "Great post!",
  "is_anonymous": true,
  "created_at": "2026-01-22T10:05:00Z"
}
```

**Response (201) - Public:**
```json
{
  "id": "507f...",
  "post_id": "507f...",
  "user_id": "507f...",
  "username": "johndoe",
  "content": "Great post!",
  "is_anonymous": false,
  "created_at": "2026-01-22T10:05:00Z"
}
```

---

### 16. Get Post Comments
**GET /posts/{post_id}/comments?limit=50**  
**Auth:** None

**Response:** Array of CommentResponse objects (respects `is_anonymous` flag)

---

## 💬 MESSAGING ENDPOINTS

### 17. Send Message
**POST /messages/send**  
**Auth:** Required

```json
{
  "receiver_id": "507f...",
  "content": "Hey! Wanna grab lunch tmr?"
}
```

**Response (201):**
```json
{
  "id": "507f...",
  "conversation_id": "abc...",
  "sender_id": "507f...",
  "receiver_id": "507f...",
  "content": "Hey! Wanna grab lunch tmr?",
  "timestamp": "2026-01-22T10:15:00Z",
  "read": false
}
```

**Backend Processing:** Triggers conversation intelligence pipeline

---

### 18. Get Message Thread
**GET /messages/thread/{other_user_id}?limit=50**  
**Auth:** Required

**Response:** Array of MessageResponse objects (chronological)

---

### 19. Get Conversations List
**GET /messages/conversations**  
**Auth:** Required

**Response:**
```json
[
  {
    "conversation_id": "abc...",
    "other_user": {
      "id": "507f...",
      "username": "janedoe",
      "full_name": "Jane Doe",
      "profile_picture": "https://..."
    },
    "last_message": {
      "content": "See you later!",
      "timestamp": "2026-01-22T10:30:00Z",
      "sender_id": "507f..."
    },
    "unread_count": 2
  }
]
```

---

### 20. Analyze Conversation
**POST /conversation/analyze**  
**Auth:** Required

```json
{
  "conversation_id": "abc..."
}
```

**Response (200):**
```json
{
  "conversation_id": "abc...",
  "dominant_tone": "friendly",
  "emotional_trend": "stable",
  "recent_conflict": false,
  "user_role": "balanced",
  "allowed_response_styles": ["playful", "neutral", "friendly"],
  "last_updated": "2026-01-22T10:30:00Z"
}
```

---

### 21. Get Conversation State
**GET /conversation/state/{conversation_id}**  
**Auth:** Required

**Response:** Same as analyze endpoint (cached)

---

## 🤖 AI ASSISTANCE ENDPOINTS

### 22. Get AI Suggestions
**POST /ai/suggestions**  
**Auth:** Required  
**Rate Limit:** 20 per hour

```json
{
  "conversation_id": "abc...",
  "context_limit": 5
}
```

**Response (200):**
```json
{
  "suggestions": [
    {
      "suggestion": "That sounds great!",
      "tone": "friendly",
      "confidence": 0.85
    }
  ],
  "conversation_state": { /* ConversationState object */ }
}
```

---

### 23. Toggle AI Assistance
**POST /ai/toggle-assist**  
**Auth:** Required

**Response (200):**
```json
{
  "ai_assist_enabled": true,
  "message": "AI assistance enabled"
}
```

---

### 24. Get AI Status
**GET /ai/status**  
**Auth:** Required

**Response (200):**
```json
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

---

## 📊 ML & RECOMMENDATIONS ENDPOINTS

### 25. Record Interaction
**POST /ml/interaction**  
**Auth:** Required

```json
{
  "post_id": "507f...",
  "interaction_type": "like",
  "dwell_time": 15
}
```

**Types:** `"like"` | `"comment"` | `"view"` | `"share"`

---

### 26. Get Recommendations
**POST /ml/recommendations**  
**Auth:** Required

```json
{
  "limit": 10,
  "feed_type": "mixed"
}
```

**Feed types:** `"public"` | `"anonymous"` | `"mixed"`

---

### 27. Get Feed Score Transparency
**GET /ml/feed-score/{post_id}**  
**Auth:** Required

**Response:**
```json
{
  "post_id": "507f...",
  "scoring": {
    "ml_relevance_score": 0.75,
    "freshness_score": 0.85,
    "engagement_score": 0.65,
    "diversity_penalty": 0.10,
    "final_score": 0.725
  },
  "explanation": { /* ... */ }
}
```

---

### 28. Get ML Statistics
**GET /ml/stats**  
**Auth:** Required

**Response:**
```json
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

---

## 🏥 SYSTEM ENDPOINTS

### 29. Root
**GET /**

**Response:** API information

---

### 30. Health Check
**GET /health**

**Response:**
```json
{
  "status": "healthy",
  "database": "healthy",
  "environment": "production",
  "timestamp": 1706000000.0
}
```

---

## 🎯 FRONTEND INTEGRATION GUIDE

### **Mode Switching Implementation**

```javascript
// 1. On app launch, get user's active mode
const { data } = await api.get('/auth/me');
setActiveMode(data.active_mode); // "public" or "anonymous"

// 2. When user toggles mode
await api.post('/users/set-mode', { mode: 'anonymous' });
setActiveMode('anonymous');
// Clear cached identity-specific UI elements

// 3. Post creation defaults to active mode
const endpoint = activeMode === 'anonymous' 
  ? '/posts/anonymous' 
  : '/posts/public';

// 4. Use unified feed for seamless experience
const feed = await api.get('/feed/unified', {
  params: { limit: 20, offset: 0 }
});
// Backend automatically boosts content based on active_mode

// 5. Interactions respect active mode
await api.post(`/posts/${postId}/like`, {
  anonymous: activeMode === 'anonymous'
});
// If omitted, uses user's stored active_mode

// 6. Comments respect active mode
await api.post(`/posts/${postId}/comments`, {
  content: "Great post!",
  anonymous: activeMode === 'anonymous'
});
```

---

## 🔒 SECURITY FEATURES

### **Anonymous Mode Protections**
- User ID always tracked internally for moderation
- Identity never exposed in API responses when anonymous
- Separate rate limits for anonymous posts (10/hour)
- Hashed internal identifiers (SHA-256)

### **Mode Validation**
- Backend stores user's `active_mode` preference
- Frontend can send mode with each request
- Backend validates and applies appropriate logic
- Prevents accidental identity exposure

---

## 📊 ENDPOINT SUMMARY

| Category | Count |
|----------|-------|
| Authentication | 4 |
| User Management | 4 ⭐ NEW |
| Posts & Feeds | 8 (3 updated) |
| Messaging | 5 |
| AI Assistance | 3 |
| ML & Recommendations | 4 |
| System | 2 |
| **TOTAL** | **30** |

---

## ✨ NEW FEATURES FOR FRONTEND

1. ✅ **App-level mode switching** (`POST /users/set-mode`)
2. ✅ **Mode-aware unified feed** (`GET /feed/unified`)
3. ✅ **Anonymous likes** (optional `anonymous` flag)
4. ✅ **Anonymous comments** (optional `anonymous` flag)
5. ✅ **Public user profiles** (`GET /users/profile/{id}`)
6. ✅ **Quick mode check** (`GET /users/mode`)
7. ✅ **Profile updates** (`PUT /users/profile`)

---

## 🎨 MODE-AWARE UI BEHAVIORS

### **When active_mode == "anonymous":**
- Unified feed boosts anonymous content (+30%)
- Post creation defaults to anonymous
- Likes/comments default to anonymous
- UI shows abstract avatar/glyph
- Burgundy tint shift
- Increased glass blur

### **When active_mode == "public":**
- Unified feed shows balanced mix
- Post creation defaults to public
- Likes/comments default to public
- UI shows user avatar/profile
- Neutral color temperature
- Standard transparency

---

## 🔐 AUTHENTICATION HEADER

All protected endpoints require:
```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

---

## ⚡ RATE LIMITS

| Endpoint | Limit |
|----------|-------|
| General API | 60/minute |
| Login | 5/15min |
| Anonymous posts | 10/hour |
| AI suggestions | 20/hour |

---

## 📖 Interactive Documentation

Visit `/docs` when server is running for Swagger UI.
