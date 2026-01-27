# Project Structure

```
social-platform-backend/
│
├── app/
│   ├── __init__.py                      # App package initializer
│   ├── main.py                          # FastAPI application entry point
│   ├── config.py                        # Configuration management
│   ├── database.py                      # MongoDB connection & indexes
│   ├── auth.py                          # Authentication utilities (JWT, password hashing)
│   ├── models.py                        # Pydantic models for validation
│   ├── rate_limiting.py                 # Rate limiting middleware
│   ├── conversation_intelligence.py    # Conversation signal classification
│   ├── ai_assistance.py                 # Gemini AI integration
│   ├── ml_engine.py                     # ML recommendation engine
│   │
│   └── routes/
│       ├── __init__.py                  # Routes package initializer
│       ├── auth.py                      # Authentication endpoints
│       ├── posts.py                     # Posts & feeds endpoints
│       ├── messages.py                  # Messaging endpoints
│       ├── ai.py                        # AI assistance endpoints
│       └── ml.py                        # ML & recommendations endpoints
│
├── requirements.txt                     # Python dependencies
├── .env.example                         # Environment variables template
├── .gitignore                          # Git ignore rules
├── Dockerfile                          # Docker container definition
├── docker-compose.yml                  # Docker Compose configuration
├── Procfile                            # Process file for deployment
├── render.yaml                         # Render deployment configuration
├── README.md                           # Main documentation
├── API_DOCUMENTATION.md                # Detailed API documentation
├── DEPLOYMENT.md                       # Deployment guide
└── STRUCTURE.md                        # This file
```

## 📁 Directory Details

### `/app`
Main application directory containing all backend logic.

### `/app/routes`
API endpoint definitions organized by feature:
- **auth.py**: User registration, login, token refresh
- **posts.py**: Post creation, feeds, likes, comments
- **messages.py**: Direct messaging, conversation threads
- **ai.py**: AI-powered suggestions, toggle controls
- **ml.py**: ML interactions, recommendations, statistics

## 📄 Key Files

### Configuration & Setup

- **config.py**: Centralized configuration using Pydantic settings
  - Environment variable management
  - CORS origins
  - Rate limit settings
  - JWT configuration

- **database.py**: MongoDB connection management
  - Async Motor client
  - Index creation
  - Connection lifecycle

- **.env.example**: Template for environment variables
  - MongoDB connection string
  - API keys (Gemini, Cloudinary)
  - JWT secrets
  - Rate limits

### Core Logic

- **auth.py**: Authentication & authorization
  - Password hashing (bcrypt)
  - JWT token creation/verification
  - Current user dependency injection
  - Brute-force protection

- **models.py**: Data validation schemas
  - Pydantic models for request/response
  - Type safety
  - Input validation

- **rate_limiting.py**: Rate limiting middleware
  - MongoDB-based rate limiting
  - IP and user-based limits
  - Configurable windows and thresholds

### Intelligence & ML

- **conversation_intelligence.py**: Message analysis pipeline
  - Patois/slang normalization
  - Signal classification (romantic, conflict, etc.)
  - Privacy-preserving signal storage
  - Deterministic state computation

- **ai_assistance.py**: AI integration
  - Gemini API client
  - Prompt engineering with constraints
  - Fallback suggestions
  - Rate limiting for cost control

- **ml_engine.py**: Recommendation system
  - User preference learning
  - Hybrid scoring (ML + rules)
  - Feed ranking
  - Diversity enforcement

### Entry Point

- **main.py**: FastAPI application
  - App initialization
  - Middleware configuration
  - Router registration
  - Global exception handling
  - Lifespan events (startup/shutdown)

## 🗂️ Database Collections

### Core Collections

1. **users**
   - User accounts and profiles
   - Authentication data (hashed passwords)
   - Settings (AI assist enabled)
   - Indexes: email (unique), username (unique)

2. **posts**
   - Public and anonymous posts
   - Content and media URLs
   - Engagement metrics (likes, comments)
   - Indexes: created_at, user_id, is_anonymous

3. **messages**
   - Direct messages
   - Conversation threading
   - Read status
   - Indexes: conversation_id, sender_id, receiver_id

4. **comments**
   - Post comments
   - User attribution
   - Timestamps
   - Index: post_id

### Intelligence Collections

5. **conversation_signals**
   - Classified message signals
   - Confidence scores
   - Privacy-preserving (no raw text)
   - Indexes: conversation_id, timestamp

6. **conversation_states**
   - Computed conversation states
   - Dominant tones
   - Allowed response styles
   - Index: conversation_id (unique)

### ML Collections

7. **interactions**
   - User engagement tracking
   - Interaction types (like, comment, view)
   - Dwell times
   - Indexes: user_id, post_id, timestamp

8. **feed_metadata**
   - Feed scoring transparency
   - ML relevance scores
   - Component scores
   - Index: post_id, ml_score

### System Collections

9. **rate_limits**
   - Rate limiting records
   - Request counts and windows
   - TTL index for auto-cleanup
   - Index: key (unique), reset_at (TTL)

## 🔄 Request Flow

### Example: Creating a Public Post

```
Client Request
    ↓
CORS Middleware
    ↓
Request Logging
    ↓
Rate Limiting Check
    ↓
JWT Authentication
    ↓
Route Handler (posts.py)
    ↓
Input Validation (Pydantic)
    ↓
Database Operation (MongoDB)
    ↓
Response Formatting
    ↓
Logging
    ↓
Client Response
```

### Example: Getting AI Suggestions

```
Client Request
    ↓
Authentication
    ↓
AI Assist Enabled Check
    ↓
Rate Limiting (AI-specific)
    ↓
Fetch Conversation Messages
    ↓
Compute Conversation State
    ↓
Build Constrained Prompt
    ↓
Call Gemini API
    ↓
Parse & Validate Suggestions
    ↓
Return with State
```

### Example: ML Feed Ranking

```
Fetch Posts from DB
    ↓
For Each Post:
  ├─ Compute ML Relevance
  ├─ Compute Freshness
  ├─ Compute Engagement
  └─ Compute Diversity Penalty
    ↓
Calculate Final Scores
    ↓
Sort by Score (descending)
    ↓
Store Metadata for Transparency
    ↓
Return Ranked Feed
```

## 🎯 Feature Locations

### Dual-Feed System
- **Implementation**: `app/routes/posts.py`
- **Functions**: `create_public_post()`, `create_anonymous_post()`
- **Security**: Anonymous identifier hashing in posts.py

### Conversation Intelligence
- **Implementation**: `app/conversation_intelligence.py`
- **Pipeline**: `process_message()` → normalize → classify → store
- **State Engine**: `compute_conversation_state()`

### AI Chat Assistance
- **Implementation**: `app/ai_assistance.py`
- **Gemini Client**: `AIAssistanceService` class
- **Constraints**: `build_prompt()` enforces backend rules

### ML Recommendations
- **Implementation**: `app/ml_engine.py`
- **Scoring**: `compute_final_score()`
- **Ranking**: `rank_feed()`

### Security Features
- **Rate Limiting**: `app/rate_limiting.py`
- **Authentication**: `app/auth.py`
- **CORS**: `app/main.py` middleware
- **Brute Force**: `app/routes/auth.py` login handler

## 🔧 Extending the System

### Adding New Endpoints

1. Create route in appropriate file under `app/routes/`
2. Define Pydantic models in `app/models.py`
3. Add route to router in route file
4. Router auto-registers in `app/main.py`

### Adding New ML Features

1. Extend `ml_engine.py` with new methods
2. Add interaction types in models
3. Update scoring logic if needed
4. Create new endpoint in `app/routes/ml.py`

### Adding New Conversation Signals

1. Add pattern to `conversation_intelligence.py`
2. Update `ConversationSignal` type in models
3. Update state computation logic
4. Test with sample messages

### Adding New Security Rules

1. Update rate limits in `config.py`
2. Add middleware in `main.py` if needed
3. Implement in `rate_limiting.py`
4. Test with high-volume requests

## 📊 Data Flow Diagram

```
┌──────────┐
│  Client  │
└────┬─────┘
     │ HTTP Request
     ↓
┌────────────┐
│   CORS     │ → Validates origin
└─────┬──────┘
      │
      ↓
┌────────────┐
│  Logging   │ → Records request
└─────┬──────┘
      │
      ↓
┌────────────┐
│Rate Limit  │ → Checks limits
└─────┬──────┘
      │
      ↓
┌────────────┐
│    Auth    │ → Validates JWT
└─────┬──────┘
      │
      ↓
┌────────────┐
│   Router   │ → Routes to handler
└─────┬──────┘
      │
      ├──→ Posts Handler
      │    └─→ ML Engine → MongoDB
      │
      ├──→ Messages Handler
      │    └─→ Conv. Intelligence → MongoDB
      │
      ├──→ AI Handler
      │    └─→ AI Service → Gemini API
      │
      └──→ ML Handler
           └─→ ML Engine → MongoDB
      │
      ↓
┌────────────┐
│  Response  │ → Format & send
└────────────┘
```

## 🧪 Testing Strategy

### Unit Tests (Recommended)
- Test individual functions in `conversation_intelligence.py`
- Test ML scoring functions
- Test authentication utilities

### Integration Tests
- Test complete API flows
- Test database operations
- Test AI integration

### Load Tests
- Test rate limiting effectiveness
- Test concurrent requests
- Test database performance

## 📝 Code Style

- **PEP 8**: Python style guide compliance
- **Type Hints**: Used throughout for clarity
- **Docstrings**: All public functions documented
- **Async/Await**: For database and external API calls
- **Error Handling**: Try-catch blocks with logging

## 🔐 Security Layers

```
Request
  ↓
┌─────────────────┐
│  Cloudflare     │ → DDoS, Bot protection
└────────┬────────┘
         ↓
┌─────────────────┐
│  CORS Check     │ → Origin validation
└────────┬────────┘
         ↓
┌─────────────────┐
│  Rate Limiting  │ → Request throttling
└────────┬────────┘
         ↓
┌─────────────────┐
│  JWT Auth       │ → Identity verification
└────────┬────────┘
         ↓
┌─────────────────┐
│  RBAC           │ → Permission check
└────────┬────────┘
         ↓
Application Logic
```
