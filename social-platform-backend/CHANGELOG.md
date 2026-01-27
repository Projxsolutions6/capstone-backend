# CHANGELOG

## Version 2.0.0 - Mode-Switching Ready (2026-01-23)

### 🎯 Major Features

#### **App-Level Mode Switching**
- ✅ Added `active_mode` field to user model (`"public"` | `"anonymous"`)
- ✅ New endpoint: `POST /users/set-mode` - Switch between modes
- ✅ New endpoint: `GET /users/mode` - Quick mode check
- ✅ `GET /auth/me` now returns `active_mode` in profile

#### **Unified Feed System**
- ✅ New endpoint: `GET /feed/unified` - Combined feed with ML ranking
- ✅ Mode-aware content boosting (anonymous mode boosts anonymous content +30%)
- ✅ Seamless experience for frontend mode switching

#### **Anonymous Interactions**
- ✅ **Anonymous Likes**: `POST /posts/{id}/like` accepts optional `anonymous` flag
- ✅ **Anonymous Comments**: `POST /posts/{id}/comments` accepts optional `anonymous` flag
- ✅ Defaults to user's `active_mode` if flag not provided
- ✅ User ID always tracked internally for moderation (never exposed when anonymous)

#### **User Profile Management**
- ✅ New endpoint: `GET /users/profile/{user_id}` - View public profiles
- ✅ New endpoint: `PUT /users/profile` - Update own profile
- ✅ Public profiles exclude email and private settings

### 🔧 Technical Improvements

#### **Database Schema Updates**
```javascript
users: {
  active_mode: "public" | "anonymous",  // NEW
  mode_updated_at: DateTime             // NEW
}

comments: {
  is_anonymous: Boolean,  // NEW
  user_id: String,        // Always stored (internal)
  username: String        // Conditionally exposed
}
```

#### **Model Updates**
- Added `ModeSwitch` model for mode switching
- Added `PublicUserProfile` model (excludes sensitive data)
- Added `LikeAction` model for anonymous like flag
- Updated `CommentCreate` to support `anonymous` flag
- Updated `CommentResponse` to conditionally hide identity

#### **Security Enhancements**
- Anonymous interactions tracked internally for abuse prevention
- User identity never leaked in anonymous mode
- Mode validation throughout request lifecycle
- Graceful handling of mode mismatches

### 📝 API Changes

#### **New Endpoints (4)**
1. `POST /users/set-mode` - Switch active mode
2. `GET /users/mode` - Get current mode
3. `GET /users/profile/{user_id}` - View public profile
4. `PUT /users/profile` - Update own profile
5. `GET /feed/unified` - Mode-aware unified feed

#### **Updated Endpoints (3)**
1. `GET /auth/me` - Now returns `active_mode`
2. `POST /posts/{id}/like` - Accepts optional `anonymous` flag
3. `POST /posts/{id}/comments` - Accepts optional `anonymous` flag

#### **Total Endpoints: 30** (was 26)

### 🎨 Frontend Support

#### **Mode-Switching UX Requirements** ✅
- [x] App-level mode preference storage
- [x] Mode-aware feed personalization  
- [x] Anonymous interaction support
- [x] Public user profile viewing
- [x] Profile update capabilities
- [x] Graceful mode defaults

#### **Integration Pattern**
```javascript
// Get mode on login
const profile = await api.get('/auth/me');
setActiveMode(profile.active_mode);

// Switch mode
await api.post('/users/set-mode', { mode: 'anonymous' });

// Unified feed respects mode
const feed = await api.get('/feed/unified');

// Interactions default to active mode
await api.post(`/posts/${id}/like`); // Uses active_mode
await api.post(`/posts/${id}/like`, { anonymous: true }); // Explicit
```

### 🔄 Migration Notes

#### **Existing Users**
- Default `active_mode` is `"public"`
- No breaking changes to existing functionality
- Anonymous posts still work via separate endpoints

#### **Database Migration**
```javascript
// Add active_mode to existing users
db.users.updateMany(
  { active_mode: { $exists: false } },
  { $set: { active_mode: "public" } }
);

// Add is_anonymous to existing comments
db.comments.updateMany(
  { is_anonymous: { $exists: false } },
  { $set: { is_anonymous: false } }
);
```

### 📚 Documentation Updates
- ✅ Complete endpoint reference updated
- ✅ Frontend integration guide added
- ✅ Mode-switching examples provided
- ✅ Security model documented

### 🐛 Bug Fixes
- Fixed comment responses to respect anonymous flag
- Improved error handling for invalid user IDs
- Enhanced rate limiting for anonymous operations

---

## Version 1.0.0 - Initial Release (2026-01-22)

### Core Features
- ✅ Dual-feed system (public + anonymous)
- ✅ Conversation intelligence with signal classification
- ✅ AI-powered chat assistance (Gemini)
- ✅ ML-driven content recommendation
- ✅ JWT authentication with refresh tokens
- ✅ Rate limiting and brute-force protection
- ✅ Caribbean Patois/dialect support

### Endpoints (26)
- Authentication (4)
- Posts & Feeds (7)
- Messaging (5)
- AI Assistance (3)
- ML & Recommendations (4)
- System (2)

---

## Upgrade Path: 1.0.0 → 2.0.0

### Backend Changes Required
1. ✅ Update `requirements.txt` (no new dependencies)
2. ✅ Run database migration script
3. ✅ Deploy updated code
4. ✅ Verify `/health` endpoint

### Frontend Changes Required
1. Update API client to handle `active_mode`
2. Implement mode toggle UI
3. Switch from separate feeds to unified feed (optional)
4. Add anonymous flag to like/comment calls
5. Update profile viewing to use new endpoint

### Breaking Changes
**NONE** - Fully backward compatible
- Existing `/feed/public` and `/feed/anonymous` still work
- Existing like/comment endpoints work without changes
- New features are opt-in

---

## Future Roadmap

### Version 2.1.0 (Planned)
- [ ] Mode switch cooldown (prevent rapid toggling abuse)
- [ ] Enhanced ML personalization per mode
- [ ] Mode usage analytics
- [ ] Batch operations for anonymous content

### Version 3.0.0 (Planned)
- [ ] Real-time notifications
- [ ] WebSocket support for messaging
- [ ] Advanced content moderation AI
- [ ] Multi-media support (audio, polls)
