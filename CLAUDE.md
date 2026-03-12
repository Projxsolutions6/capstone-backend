# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the Application

```bash
# Install dependencies
pip install -r requirements.txt

# Development
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Production
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4

# Docker
docker-compose up
```

API docs: http://localhost:8000/docs

There is no test suite. Manual testing is done via cURL against the running server. No linting config exists.

## Architecture Overview

FastAPI + Motor (async MongoDB) + JWT auth. Key layers:

1. **Middleware stack** (`app/main.py`): `SecureLoggingMiddleware` → `WAFMiddleware` → `RequestSizeLimiter` → CORS. In gateway mode (port 8001), `MTLSMiddleware` is also applied.
2. **Auth** (`app/auth.py`): JWT access tokens (30 min) + refresh tokens (7 days), bcrypt passwords, token blacklist in MongoDB, exponential backoff on failed logins.
3. **Database** (`app/database.py`): All indexes created on startup. Stories use a TTL index on `expires_at`.
4. **Routes** (`app/routes/`): `auth`, `users`, `posts`, `messages`, `ai`, `ml`, `stories`, `security` — each file is a standalone `APIRouter`.
5. **Services** (`app/services/`): `sanitizer`, `moderation`, `templates`, `gemini_secure`, `url_safety`, `scam_detector`.
6. **Intelligence** (`app/`): `conversation_intelligence.py` (regex signal classification), `ml_engine.py` (sklearn feed ranking), `ai_assistance.py` (Gemini wrapper), `content_styler.py` (local PIL image gen).

## Privacy-Preserving AI Architecture (Critical)

**All Gemini calls MUST go through `app/services/gemini_secure.py` or `app/ai_assistance.py`. Never pass raw message content to any external API.**

- `app/conversation_intelligence.py` processes messages locally → stores ONLY signal labels (`romantic`, `conflict`, etc.) + confidence in `conversation_signals` collection. Raw text is never persisted.
- `app/ai_assistance.py` reads from `conversation_states` (abstract metadata: `dominant_tone`, `emotional_trend`, `recent_conflict`, `allowed_response_styles`) — never from the `messages` collection.
- `app/content_styler.py` performs all analysis locally via keyword sets + regex. Gemini is not used here.
- `app/services/moderation.py` is fully local (no external calls).

## Dual-Mode Feed

Users have `active_mode`: `public` or `anonymous`. Posts are tagged with `is_anonymous`. The ML feed (`app/ml_engine.py`) scores posts as:

```
0.5 * ml_relevance + 0.2 * freshness + 0.2 * engagement - 0.1 * diversity_penalty
```

Transparency endpoint: `GET /ml/feed-score/{post_id}` exposes the score breakdown.

## WebSocket Messaging

`WS /messages/ws?token=<access_token>` — handles typing indicators, online/offline presence, read receipts, multi-device. Rate-limited to 60 messages/min per user.

## Environment Variables

Required:
```
MONGODB_URL, DATABASE_NAME
SECRET_KEY, ALGORITHM=HS256
CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET
GEMINI_API_KEY
ADMIN_SECRET_KEY
ALLOWED_ORIGINS=http://localhost:3000,...
```

Optional:
```
GOOGLE_SAFE_BROWSING_API_KEY
REDIS_URL
ONESIGNAL_APP_ID, ONESIGNAL_REST_API_KEY, ONESIGNAL_ENABLED=false
GATEWAY_MODE=false, MTLS_ENABLED=false, CA_CERT_PATH=...
RATE_LIMIT_PER_MINUTE=60, ANON_POST_LIMIT_PER_HOUR=10, AI_REQUEST_LIMIT_PER_HOUR=20
```

## Key Patterns

- `get_current_user` dependency (from `app/auth.py`) is used on all authenticated routes.
- Admin-only routes check the `X-Admin-Secret` header against `ADMIN_SECRET_KEY`.
- AI assist is opt-in per user (`ai_assist_enabled` flag on user document).
- Rate limiting is enforced at the route level via `check_ai_request_limit` and `slowapi`.
- `app/waf.py` blocks SQL injection, XSS, NoSQL injection, path traversal, and command injection patterns at the middleware level.
