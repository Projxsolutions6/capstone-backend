# AI-Augmented Social Media Platform - Backend v2.0
## ✨ **Now with Full Mode-Switching Support**

A production-grade backend for a novel, secure, AI-augmented social media platform with dual-feed architecture, conversation intelligence, and ML-driven recommendations.

**NEW in v2.0:** Complete app-level and post-level mode switching, anonymous interactions, and unified feed system.

## 🎯 Key Features

### 1. **Dual-Feed System with Mode Switching** ⭐ NEW
- **Public Feed**: Identity-based social interaction
- **Anonymous Feed**: Privacy-preserving moderated content
- **Unified Feed**: Combined feed with mode-aware ranking
- **App-Level Mode**: Users can switch their active mode
- **Post-Level Mode**: Choose mode per post
- **Anonymous Interactions**: Like and comment anonymously

### 2. **Conversation Intelligence** (Non-Trivial Computation)
- Message normalization with Caribbean Patois/dialect support
- ML-based signal classification (romantic, flirty, platonic, professional, conflict, reconciliation)
- Privacy-preserving signal storage (stores derived signals, NOT raw messages)
- Deterministic conversation state computation

### 3. **AI Chat Assistance** (Gemini Integration)
- Opt-in AI-powered message suggestions
- Backend-constrained behavior (AI generates text, backend determines constraints)
- Context-aware recommendations based on conversation state
- Rate-limited to prevent cost explosion

### 4. **ML-Driven Content Recommendation**
- Hybrid scoring: ML relevance + rule-based constraints
- Personalized feed ordering with diversity enforcement
- Anti-echo chamber mechanisms
- Transparency in algorithmic behavior

### 5. **Production-Grade Security**
- JWT authentication with refresh tokens
- RBAC (Role-Based Access Control)
- Aggressive rate limiting (IP + user-based)
- Brute-force protection with exponential backoff
- CORS with explicit origin whitelist
- Anonymous feed protection with no identity leakage

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     FastAPI Backend                          │
├─────────────────────────────────────────────────────────────┤
│  Authentication  │  Posts/Feeds  │  Messaging  │  AI/ML     │
├─────────────────────────────────────────────────────────────┤
│                  Conversation Intelligence                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │ Normalization│→ │Classification│→ │Signal Storage│     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
├─────────────────────────────────────────────────────────────┤
│                    ML Recommendation Engine                  │
│  ┌────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │
│  │Relevance│→ │Freshness│→ │Engagement│→ │Diversity │    │
│  └────────┘  └──────────┘  └──────────┘  └──────────┘    │
├─────────────────────────────────────────────────────────────┤
│                      MongoDB Database                        │
│  Users │ Posts │ Messages │ Signals │ Interactions │ State  │
└─────────────────────────────────────────────────────────────┘
```

## 📋 Prerequisites

- Python 3.9+
- MongoDB Atlas account (free tier)
- Google Gemini API key (for AI assistance)
- Cloudinary account (for media storage)

## 🚀 Quick Start

### 1. Clone and Setup

```bash
cd social-platform-backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Environment Configuration

Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
# MongoDB
MONGODB_URL=mongodb+srv://username:password@cluster.mongodb.net/?retryWrites=true&w=majority
DATABASE_NAME=social_platform

# JWT (CHANGE IN PRODUCTION)
SECRET_KEY=your-super-secret-key-change-this
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

# Cloudinary
CLOUDINARY_CLOUD_NAME=your_cloud_name
CLOUDINARY_API_KEY=your_api_key
CLOUDINARY_API_SECRET=your_api_secret

# Google Gemini
GEMINI_API_KEY=your_gemini_api_key

# CORS (Update for production)
ALLOWED_ORIGINS=http://localhost:3000,http://localhost:19006

# Environment
ENVIRONMENT=development
```

### 3. Run the Application

```bash
# Development mode
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Production mode
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

The API will be available at:
- **Base URL**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **OpenAPI Schema**: http://localhost:8000/openapi.json

## 🔌 API Endpoints

### Authentication
- `POST /auth/register` - Register new user
- `POST /auth/login` - Login user
- `POST /auth/refresh` - Refresh access token
- `GET /auth/me` - Get current user profile

### Posts & Feeds
- `POST /posts/public` - Create public post
- `POST /posts/anonymous` - Create anonymous post
- `GET /feed/public` - Get personalized public feed (ML-ranked)
- `GET /feed/anonymous` - Get personalized anonymous feed (ML-ranked)
- `POST /posts/{post_id}/like` - Like/unlike post
- `POST /posts/{post_id}/comments` - Comment on post
- `GET /posts/{post_id}/comments` - Get post comments

### Messaging & Conversation Intelligence
- `POST /messages/send` - Send message (triggers intelligence pipeline)
- `GET /messages/thread/{other_user_id}` - Get message thread
- `GET /messages/conversations` - Get all conversations
- `POST /conversation/analyze` - Analyze conversation state
- `GET /conversation/state/{conversation_id}` - Get conversation state

### AI Assistance
- `POST /ai/suggestions` - Get AI-powered message suggestions
- `POST /ai/toggle-assist` - Enable/disable AI assistance
- `GET /ai/status` - Get AI status

### ML & Recommendations
- `POST /ml/interaction` - Record user interaction
- `POST /ml/recommendations` - Get personalized recommendations
- `GET /ml/feed-score/{post_id}` - Get feed scoring transparency
- `GET /ml/stats` - Get ML statistics

## 🔒 Security Features

### 1. Authentication & Authorization
- **JWT tokens** with short expiry (30 min access, 7 day refresh)
- **Password hashing** with bcrypt
- **Refresh token rotation**

### 2. Rate Limiting
```python
General API: 60 requests/minute
Login attempts: 5 attempts/15 minutes
Anonymous posts: 10 posts/hour
AI requests: 20 requests/hour
```

### 3. Brute-Force Protection
- Failed login attempt tracking
- Exponential backoff (2^n minutes, max 60)
- Automatic account lockout after 3 failed attempts

### 4. CORS
- Explicit origin whitelist (no wildcards)
- Credentials support enabled
- Configurable per environment

### 5. Anonymous Feed Protection
- Separate data collections
- Hashed internal identifiers (SHA-256)
- No identity leakage via APIs
- IP masking via CDN/proxy

## 🧠 Conversation Intelligence Pipeline

### Message Processing Flow

```
User Message
    ↓
1. Normalization
   - Lowercase conversion
   - Slang expansion (ntn → nothing)
   - Patois handling (yuh → you, mi → me)
    ↓
2. Signal Classification
   - Romantic detection
   - Conflict detection
   - Professional tone
   - Reconciliation signals
    ↓
3. Signal Storage (Privacy-Preserving)
   - Store: signal type + confidence + timestamp
   - NO raw message text stored
    ↓
4. State Computation (Deterministic)
   - Dominant tone
   - Emotional trend
   - Recent conflict flag
   - Allowed response styles
```

### Example Signal Storage

```json
{
  "signal": "conflict",
  "confidence": 0.82,
  "timestamp": "2026-01-22T22:40:00Z"
}
```

### Deterministic Constraint Logic

```python
IF recent_conflict == True AND confidence > 0.7:
    allowed_responses = ["apologetic", "de-escalating", "clarifying"]
ELSE:
    allowed_responses = ["playful", "neutral", "assertive"]
```

## 🤖 AI Assistance Design

### Key Principles
1. **Backend Determines Behavior** - AI only generates text
2. **Opt-In Only** - Users must enable AI assistance
3. **Rate Limited** - Prevents cost explosion
4. **Constrained Generation** - AI receives allowed styles from backend
5. **Never Auto-Sends** - User always chooses final message

### AI Integration Flow

```
User Requests Suggestions
    ↓
Backend Computes Conversation State
    ↓
Backend Builds Prompt with Constraints
    ↓
Gemini Generates 3 Suggestions
    ↓
Backend Validates Against Constraints
    ↓
User Selects & Sends (or ignores)
```

## 📊 ML Recommendation System

### Hybrid Scoring Formula

```python
final_score = (
    0.5 * ml_relevance_score +
    0.2 * freshness_score +
    0.2 * engagement_score -
    0.1 * diversity_penalty
)
```

### Features Used
- **User Interaction History**: Likes, comments, dwell time
- **Content Features**: Length, media count, engagement
- **Temporal Features**: Post age, recency
- **Behavioral Features**: Anonymous vs public preferences

### Anti-Echo Chamber Mechanisms
1. **Diversity Penalty**: Reduces score for content similar to recently shown
2. **Freshness Weighting**: Prioritizes newer content
3. **Random Exploration**: Periodic injection of diverse content

## 🌐 Deployment

### Recommended Free Infrastructure

1. **API Hosting**: Render / Railway / Fly.io
2. **Database**: MongoDB Atlas (Free Tier - 512MB)
3. **CDN/Security**: Cloudflare (Free Tier)
   - DDoS protection
   - Rate limiting
   - WAF rules
   - SSL/TLS
4. **Media Storage**: Cloudinary (Free Tier)

### Deployment Steps (Render Example)

1. Create `render.yaml`:

```yaml
services:
  - type: web
    name: social-platform-api
    env: python
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT
    envVars:
      - key: MONGODB_URL
        sync: false
      - key: SECRET_KEY
        generateValue: true
      - key: GEMINI_API_KEY
        sync: false
      - key: CLOUDINARY_CLOUD_NAME
        sync: false
      - key: CLOUDINARY_API_KEY
        sync: false
      - key: CLOUDINARY_API_SECRET
        sync: false
      - key: ENVIRONMENT
        value: production
```

2. Connect to GitHub and deploy
3. Configure environment variables in Render dashboard
4. Enable Cloudflare proxy for additional security

## 🧪 Testing

### Manual Testing with cURL

```bash
# Register user
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "email": "test@example.com",
    "password": "securepass123",
    "full_name": "Test User"
  }'

# Login
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "securepass123"
  }'

# Create post (use token from login)
curl -X POST http://localhost:8000/posts/public \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "content": "Hello world!",
    "media_urls": []
  }'
```

## 📝 Caribbean Dialect Support

The system includes comprehensive Patois/dialect mappings:

```python
"ntn" → "nothing"
"yuh" → "you"
"mi" → "me"
"dem" → "them"
"wah" → "what"
"cyah" → "can't"
# ... and many more
```

This enables accurate signal classification for Caribbean users.

## 🔧 Configuration

### Rate Limits (Adjustable in .env)

```env
RATE_LIMIT_PER_MINUTE=60
ANON_POST_LIMIT_PER_HOUR=10
AI_REQUEST_LIMIT_PER_HOUR=20
```

### JWT Settings

```env
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
```

## 📚 Database Schema

### Collections

1. **users**: User accounts and profiles
2. **posts**: Public and anonymous posts
3. **messages**: Direct messages
4. **conversation_signals**: Privacy-preserving signal storage
5. **conversation_states**: Computed conversation states
6. **interactions**: User interactions for ML
7. **feed_metadata**: Feed scoring metadata
8. **rate_limits**: Rate limiting records
9. **comments**: Post comments

### Indexes

Automatically created on startup for optimal performance:
- User email/username (unique)
- Post timestamps
- Message conversation threads
- Interaction histories
- Feed scores

## 🎓 Academic Evaluation Points

This implementation demonstrates:

1. **Non-Trivial Computation**: Conversation state engine with deterministic logic
2. **ML Integration**: Hybrid recommendation system with transparency
3. **Cybersecurity**: Multi-layered defense (JWT, rate limiting, brute-force protection)
4. **Ethical AI**: Backend-constrained AI, opt-in design, privacy-preserving
5. **Distributed Systems**: MongoDB indexes, async I/O, scalable architecture
6. **Privacy Engineering**: Anonymous feed with hashed identifiers, signal storage
7. **Production Readiness**: Logging, health checks, CORS, error handling

## 🐛 Troubleshooting

### MongoDB Connection Issues
- Verify connection string in `.env`
- Check IP whitelist in MongoDB Atlas
- Ensure network access is configured

### AI Assistance Not Working
- Verify Gemini API key
- Check user has `ai_assist_enabled: true`
- Verify rate limits not exceeded

### Rate Limiting Too Aggressive
- Adjust limits in `.env`
- Clear rate limit records: `db.rate_limits.deleteMany({})`

## 📄 License

This is an academic project for evaluation purposes.

## 👥 Support

For issues or questions, refer to the API documentation at `/docs` when running the server.
