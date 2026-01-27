# Frontend Integration Guide
## Mode-Switching Implementation

This guide shows how to integrate the v2.0 backend's mode-switching features into your React Native frontend.

---

## 🎯 Overview

The backend now fully supports:
- ✅ **App-level mode switching** (persistent user preference)
- ✅ **Post-level mode selection** (per-post override)
- ✅ **Anonymous interactions** (likes and comments)
- ✅ **Unified feed** (mode-aware content ranking)
- ✅ **Public profiles** (safe user viewing)

---

## 📱 Implementation Steps

### **Step 1: Setup API Client**

```javascript
// api/client.js
import axios from 'axios';
import AsyncStorage from '@react-native-async-storage/async-storage';

const API_BASE_URL = 'http://localhost:8000'; // or your production URL

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
});

// Add auth token to requests
apiClient.interceptors.request.use(async (config) => {
  const token = await AsyncStorage.getItem('accessToken');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Handle token refresh
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error.response?.status === 401) {
      const refreshToken = await AsyncStorage.getItem('refreshToken');
      if (refreshToken) {
        try {
          const { data } = await axios.post(`${API_BASE_URL}/auth/refresh`, {
            refresh_token: refreshToken,
          });
          await AsyncStorage.setItem('accessToken', data.access_token);
          await AsyncStorage.setItem('refreshToken', data.refresh_token);
          
          // Retry original request
          error.config.headers.Authorization = `Bearer ${data.access_token}`;
          return apiClient(error.config);
        } catch {
          // Refresh failed, logout user
          await AsyncStorage.clear();
          // Navigate to login screen
        }
      }
    }
    return Promise.reject(error);
  }
);

export default apiClient;
```

---

### **Step 2: Create Mode Context**

```javascript
// contexts/ModeContext.js
import React, { createContext, useState, useEffect, useContext } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import apiClient from '../api/client';

const ModeContext = createContext();

export const ModeProvider = ({ children }) => {
  const [activeMode, setActiveMode] = useState('public'); // 'public' | 'anonymous'
  const [loading, setLoading] = useState(true);

  // Load mode on app start
  useEffect(() => {
    loadMode();
  }, []);

  const loadMode = async () => {
    try {
      // Try to get from backend first
      const { data } = await apiClient.get('/auth/me');
      setActiveMode(data.active_mode);
      await AsyncStorage.setItem('activeMode', data.active_mode);
    } catch (error) {
      // Fallback to local storage
      const cachedMode = await AsyncStorage.getItem('activeMode');
      setActiveMode(cachedMode || 'public');
    } finally {
      setLoading(false);
    }
  };

  const switchMode = async (newMode) => {
    try {
      // Update backend
      await apiClient.post('/users/set-mode', { mode: newMode });
      
      // Update local state
      setActiveMode(newMode);
      await AsyncStorage.setItem('activeMode', newMode);
      
      // Clear any cached identity-specific data
      // This is where you'd clear profile images, etc.
      
      return true;
    } catch (error) {
      console.error('Failed to switch mode:', error);
      return false;
    }
  };

  return (
    <ModeContext.Provider value={{ activeMode, switchMode, loading }}>
      {children}
    </ModeContext.Provider>
  );
};

export const useMode = () => {
  const context = useContext(ModeContext);
  if (!context) {
    throw new Error('useMode must be used within ModeProvider');
  }
  return context;
};
```

---

### **Step 3: Mode Toggle UI Component**

```javascript
// components/ModeToggle.js
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, Modal, StyleSheet } from 'react-native';
import { useMode } from '../contexts/ModeContext';

export const ModeToggle = () => {
  const { activeMode, switchMode } = useMode();
  const [showModal, setShowModal] = useState(false);

  const handleModeSwitch = async () => {
    const newMode = activeMode === 'public' ? 'anonymous' : 'public';
    const success = await switchMode(newMode);
    if (success) {
      setShowModal(false);
    }
  };

  return (
    <>
      {/* Mode Indicator */}
      <TouchableOpacity 
        style={[
          styles.indicator,
          activeMode === 'anonymous' && styles.indicatorAnonymous
        ]}
        onPress={() => setShowModal(true)}
      >
        <Text style={styles.indicatorText}>
          {activeMode === 'anonymous' ? '🔒' : '👤'}
        </Text>
      </TouchableOpacity>

      {/* Mode Switch Modal */}
      <Modal
        visible={showModal}
        transparent
        animationType="slide"
        onRequestClose={() => setShowModal(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>
              {activeMode === 'public' ? 'Switch to Anonymous Mode?' : 'Switch to Public Mode?'}
            </Text>
            
            <Text style={styles.modalDescription}>
              {activeMode === 'public' 
                ? 'Your identity will not be visible, but community rules still apply.'
                : 'Your profile and identity will be visible to others.'}
            </Text>

            <View style={styles.modalButtons}>
              <TouchableOpacity 
                style={[styles.button, styles.buttonCancel]}
                onPress={() => setShowModal(false)}
              >
                <Text style={styles.buttonText}>Cancel</Text>
              </TouchableOpacity>
              
              <TouchableOpacity 
                style={[styles.button, styles.buttonConfirm]}
                onPress={handleModeSwitch}
              >
                <Text style={styles.buttonText}>Switch</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </>
  );
};

const styles = StyleSheet.create({
  indicator: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: 'rgba(255, 255, 255, 0.1)',
    justifyContent: 'center',
    alignItems: 'center',
    // Glass effect
    backdropFilter: 'blur(10px)',
  },
  indicatorAnonymous: {
    backgroundColor: 'rgba(139, 0, 0, 0.2)', // Burgundy tint
  },
  indicatorText: {
    fontSize: 20,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0, 0, 0, 0.7)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: '#1a1a1a',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    padding: 24,
  },
  modalTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 12,
  },
  modalDescription: {
    fontSize: 14,
    color: '#aaa',
    marginBottom: 24,
  },
  modalButtons: {
    flexDirection: 'row',
    gap: 12,
  },
  button: {
    flex: 1,
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  buttonCancel: {
    backgroundColor: '#333',
  },
  buttonConfirm: {
    backgroundColor: '#8b0000', // Burgundy
  },
  buttonText: {
    color: '#fff',
    fontWeight: '600',
  },
});
```

---

### **Step 4: Post Composer with Mode Selection**

```javascript
// components/PostComposer.js
import React, { useState } from 'react';
import { View, TextInput, TouchableOpacity, Text, StyleSheet } from 'react-native';
import { useMode } from '../contexts/ModeContext';
import apiClient from '../api/client';

export const PostComposer = ({ onPostCreated }) => {
  const { activeMode } = useMode();
  const [content, setContent] = useState('');
  const [selectedMode, setSelectedMode] = useState(activeMode); // Post-level override
  const [posting, setPosting] = useState(false);

  const handlePost = async () => {
    if (!content.trim() || posting) return;

    setPosting(true);
    try {
      const endpoint = selectedMode === 'anonymous' 
        ? '/posts/anonymous' 
        : '/posts/public';
      
      const { data } = await apiClient.post(endpoint, {
        content: content.trim(),
        media_urls: [],
      });

      setContent('');
      onPostCreated?.(data);
    } catch (error) {
      console.error('Failed to create post:', error);
      // Show error to user
    } finally {
      setPosting(false);
    }
  };

  return (
    <View style={styles.container}>
      {/* Mode Selector */}
      <View style={styles.modeSelector}>
        <TouchableOpacity
          style={[
            styles.modeButton,
            selectedMode === 'public' && styles.modeButtonActive
          ]}
          onPress={() => setSelectedMode('public')}
        >
          <Text style={styles.modeButtonText}>Public Post</Text>
        </TouchableOpacity>
        
        <TouchableOpacity
          style={[
            styles.modeButton,
            selectedMode === 'anonymous' && styles.modeButtonActive
          ]}
          onPress={() => setSelectedMode('anonymous')}
        >
          <Text style={styles.modeButtonText}>Anonymous Post</Text>
        </TouchableOpacity>
      </View>

      {/* Content Input */}
      <TextInput
        style={styles.input}
        placeholder={
          selectedMode === 'anonymous' 
            ? "Share anonymously..." 
            : "What's on your mind?"
        }
        placeholderTextColor="#666"
        value={content}
        onChangeText={setContent}
        multiline
        maxLength={5000}
      />

      {/* Post Button */}
      <TouchableOpacity 
        style={[styles.postButton, posting && styles.postButtonDisabled]}
        onPress={handlePost}
        disabled={posting}
      >
        <Text style={styles.postButtonText}>
          {posting ? 'Posting...' : 'Post'}
        </Text>
      </TouchableOpacity>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    backgroundColor: '#1a1a1a',
    padding: 16,
  },
  modeSelector: {
    flexDirection: 'row',
    gap: 8,
    marginBottom: 16,
  },
  modeButton: {
    flex: 1,
    padding: 12,
    borderRadius: 8,
    backgroundColor: '#2a2a2a',
    alignItems: 'center',
  },
  modeButtonActive: {
    backgroundColor: '#8b0000',
  },
  modeButtonText: {
    color: '#fff',
    fontWeight: '600',
  },
  input: {
    backgroundColor: '#2a2a2a',
    borderRadius: 12,
    padding: 16,
    color: '#fff',
    minHeight: 100,
    textAlignVertical: 'top',
    marginBottom: 16,
  },
  postButton: {
    backgroundColor: '#8b0000',
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  postButtonDisabled: {
    opacity: 0.5,
  },
  postButtonText: {
    color: '#fff',
    fontWeight: 'bold',
    fontSize: 16,
  },
});
```

---

### **Step 5: Unified Feed**

```javascript
// screens/FeedScreen.js
import React, { useState, useEffect } from 'react';
import { FlatList, RefreshControl } from 'react-native';
import { useMode } from '../contexts/ModeContext';
import apiClient from '../api/client';

export const FeedScreen = () => {
  const { activeMode } = useMode();
  const [posts, setPosts] = useState([]);
  const [refreshing, setRefreshing] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadFeed();
  }, [activeMode]); // Reload when mode changes

  const loadFeed = async () => {
    try {
      // Use unified feed (mode-aware)
      const { data } = await apiClient.get('/feed/unified', {
        params: { limit: 20, offset: 0 }
      });
      
      setPosts(data);
    } catch (error) {
      console.error('Failed to load feed:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const handleLike = async (postId) => {
    try {
      // Automatically uses active_mode if anonymous flag not provided
      await apiClient.post(`/posts/${postId}/like`);
      
      // Optimistic update
      setPosts(posts.map(post => 
        post.id === postId 
          ? { ...post, likes_count: post.likes_count + 1 }
          : post
      ));
    } catch (error) {
      console.error('Failed to like post:', error);
    }
  };

  return (
    <FlatList
      data={posts}
      keyExtractor={(item) => item.id}
      renderItem={({ item }) => (
        <PostCard 
          post={item} 
          onLike={() => handleLike(item.id)}
        />
      )}
      refreshControl={
        <RefreshControl refreshing={refreshing} onRefresh={loadFeed} />
      }
    />
  );
};
```

---

## 🎨 UI Adaptations Based on Mode

```javascript
// hooks/useModeStyling.js
import { useMode } from '../contexts/ModeContext';

export const useModeStyling = () => {
  const { activeMode } = useMode();

  return {
    // Glass blur intensity
    backdropBlur: activeMode === 'anonymous' ? 15 : 10,
    
    // Color tint
    tintColor: activeMode === 'anonymous' 
      ? 'rgba(139, 0, 0, 0.1)'  // Burgundy
      : 'rgba(255, 255, 255, 0.05)', // Neutral
    
    // Animation duration
    animationDuration: activeMode === 'anonymous' ? 400 : 300,
    
    // Profile visibility
    showProfiles: activeMode === 'public',
  };
};

// Usage in components:
const PostCard = ({ post }) => {
  const { tintColor, showProfiles } = useModeStyling();
  
  return (
    <View style={{ backgroundColor: tintColor }}>
      {showProfiles && post.username && (
        <Text>{post.username}</Text>
      )}
      {/* ... */}
    </View>
  );
};
```

---

## ✅ Complete Integration Checklist

### **App Initialization**
- [ ] Wrap app in `ModeProvider`
- [ ] Load user mode on app start
- [ ] Cache mode locally for offline access

### **Mode Switching UI**
- [ ] Mode indicator in navigation bar
- [ ] Mode switch modal/sheet
- [ ] Confirmation before switching
- [ ] Clear cached identity data on switch

### **Post Creation**
- [ ] Mode selector in composer
- [ ] Default to active mode
- [ ] Show preview for anonymous posts
- [ ] Confirmation for mode switch mid-compose

### **Feed Display**
- [ ] Use unified feed endpoint
- [ ] Reload feed on mode change
- [ ] Apply mode-specific styling
- [ ] Hide profiles in anonymous mode

### **Interactions**
- [ ] Likes respect active mode
- [ ] Comments respect active mode
- [ ] Anonymous comments hide user identity
- [ ] Profile navigation disabled in anonymous mode

### **Error Handling**
- [ ] Handle rate limits gracefully
- [ ] Show cooldown timers
- [ ] Graceful degradation if backend rejects

---

## 🔒 Security Best Practices

```javascript
// Never expose user IDs in anonymous mode
if (post.is_anonymous) {
  // ❌ DON'T DO THIS
  console.log('User:', post.user_id); // Will be null
  
  // ✅ DO THIS
  console.log('Anonymous post');
}

// Always respect backend's mode decisions
try {
  await apiClient.post('/posts/anonymous', { content });
} catch (error) {
  if (error.response?.status === 429) {
    // Show rate limit message, don't reveal details
    showError('Please wait before posting again');
  }
}

// Clear identity data when switching to anonymous
const switchToAnonymous = async () => {
  await switchMode('anonymous');
  
  // Clear cached data
  setCachedUserProfiles({});
  setCachedAvatars({});
  
  // Update UI
  forceRefresh();
};
```

---

## 📊 Testing Your Integration

### **Test Scenarios**
1. ✅ Switch to anonymous mode → Create post → Verify no username shown
2. ✅ Like post in anonymous mode → Verify identity not revealed
3. ✅ Comment in anonymous mode → Verify username is null
4. ✅ Switch to public mode → Create post → Verify username shown
5. ✅ View unified feed → Verify both types of posts shown
6. ✅ Hit rate limit → Verify graceful error handling

### **Backend Verification**
```bash
# Check user mode
curl -H "Authorization: Bearer TOKEN" http://localhost:8000/auth/me

# Switch mode
curl -X POST http://localhost:8000/users/set-mode \
  -H "Authorization: Bearer TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"mode": "anonymous"}'

# Verify unified feed
curl -H "Authorization: Bearer TOKEN" http://localhost:8000/feed/unified
```

---

## 🎯 Summary

With these implementations, your React Native app will have:
- ✅ Seamless mode switching UX
- ✅ Privacy-preserving anonymous mode
- ✅ Mode-aware content ranking
- ✅ Graceful error handling
- ✅ Secure identity protection

The backend is **100% ready** for your frontend implementation!
