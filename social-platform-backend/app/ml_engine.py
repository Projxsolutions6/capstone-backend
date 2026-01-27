import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.metrics.pairwise import cosine_similarity
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from app.database import get_database
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)

class MLRecommendationEngine:
    """
    Machine Learning-driven content recommendation and feed ordering
    Hybrid approach: ML scoring + rule-based constraints
    """
    
    def __init__(self):
        self.db = None
        self.scaler = StandardScaler()
    
    async def _get_db(self):
        """Lazy database initialization"""
        if self.db is None:
            from app.database import get_database
            self.db = get_database()
        return self.db
    
    async def record_interaction(
        self,
        user_id: str,
        post_id: str,
        interaction_type: str,
        dwell_time: Optional[int] = None
    ):
        """Record user interaction for ML training"""
        db = await self._get_db()
        
        interaction = {
            "user_id": user_id,
            "post_id": post_id,
            "interaction_type": interaction_type,
            "dwell_time": dwell_time,
            "timestamp": datetime.utcnow()
        }
        
        await db.interactions.insert_one(interaction)
    
    async def get_user_interaction_history(
        self,
        user_id: str,
        days: int = 30,
        limit: int = 100
    ) -> List[Dict]:
        """Get user's recent interactions"""
        db = await self._get_db()
        
        cutoff = datetime.utcnow() - timedelta(days=days)
        
        cursor = db.interactions.find({
            "user_id": user_id,
            "timestamp": {"$gte": cutoff}
        }).sort("timestamp", -1).limit(limit)
        
        return await cursor.to_list(length=limit)
    
    async def compute_ml_relevance_score(
        self,
        user_id: str,
        post: Dict
    ) -> float:
        """
        Compute ML-based relevance score for a post
        Uses user interaction history and post features
        """
        try:
            # Get user interaction history
            interactions = await self.get_user_interaction_history(user_id)
            
            if not interactions:
                # New user - return neutral score
                return 0.5
            
            # Extract features
            post_features = self._extract_post_features(post)
            user_preferences = await self._build_user_preferences(user_id, interactions)
            
            # Compute similarity score
            similarity = self._compute_similarity(post_features, user_preferences)
            
            # Normalize to 0-1 range
            score = max(0.0, min(1.0, similarity))
            
            return score
        
        except Exception as e:
            logger.error(f"Error computing ML relevance score: {e}")
            return 0.5  # Fallback neutral score
    
    def _extract_post_features(self, post: Dict) -> np.ndarray:
        """
        Extract numerical features from post
        """
        features = []
        
        # Content length feature
        content_length = len(post.get("content", ""))
        features.append(min(content_length / 1000, 1.0))  # Normalize
        
        # Media presence
        media_count = len(post.get("media_urls", []))
        features.append(min(media_count / 5, 1.0))
        
        # Engagement features
        likes_count = post.get("likes_count", 0)
        comments_count = post.get("comments_count", 0)
        features.append(min(likes_count / 100, 1.0))
        features.append(min(comments_count / 50, 1.0))
        
        # Time-based feature (recency)
        created_at = post.get("created_at", datetime.utcnow())
        hours_old = (datetime.utcnow() - created_at).total_seconds() / 3600
        recency = max(0, 1 - (hours_old / 168))  # Decay over 1 week
        features.append(recency)
        
        # Anonymous vs public
        is_anonymous = 1.0 if post.get("is_anonymous", False) else 0.0
        features.append(is_anonymous)
        
        return np.array(features)
    
    async def _build_user_preferences(
        self,
        user_id: str,
        interactions: List[Dict]
    ) -> np.ndarray:
        """
        Build user preference vector from interaction history
        """
        db = await self._get_db()
        
        # Weights for different interaction types
        interaction_weights = {
            "like": 1.0,
            "comment": 1.5,
            "share": 2.0,
            "view": 0.3
        }
        
        # Aggregate features from interacted posts
        feature_sums = np.zeros(6)  # Match post feature dimension
        total_weight = 0
        
        for interaction in interactions[:50]:  # Use last 50 interactions
            post_id = interaction.get("post_id")
            interaction_type = interaction.get("interaction_type")
            
            # Get post
            post = await db.posts.find_one({"_id": ObjectId(post_id)})
            if not post:
                continue
            
            # Extract features
            post_features = self._extract_post_features(post)
            
            # Weight by interaction type
            weight = interaction_weights.get(interaction_type, 0.5)
            feature_sums += post_features * weight
            total_weight += weight
        
        if total_weight > 0:
            preferences = feature_sums / total_weight
        else:
            preferences = np.ones(6) * 0.5  # Neutral preferences
        
        return preferences
    
    def _compute_similarity(
        self,
        post_features: np.ndarray,
        user_preferences: np.ndarray
    ) -> float:
        """Compute cosine similarity between post and user preferences"""
        # Reshape for sklearn
        post_features = post_features.reshape(1, -1)
        user_preferences = user_preferences.reshape(1, -1)
        
        # Compute cosine similarity
        similarity = cosine_similarity(post_features, user_preferences)[0][0]
        
        # Convert from [-1, 1] to [0, 1]
        normalized_similarity = (similarity + 1) / 2
        
        return normalized_similarity
    
    def compute_freshness_score(self, post: Dict) -> float:
        """Compute freshness score based on post age"""
        created_at = post.get("created_at", datetime.utcnow())
        hours_old = (datetime.utcnow() - created_at).total_seconds() / 3600
        
        # Exponential decay: score = e^(-hours/24)
        freshness = np.exp(-hours_old / 24)
        
        return freshness
    
    def compute_engagement_score(self, post: Dict) -> float:
        """Compute engagement score from likes and comments"""
        likes = post.get("likes_count", 0)
        comments = post.get("comments_count", 0)
        
        # Weighted engagement
        engagement = (likes * 1.0 + comments * 2.0) / 50
        
        # Normalize with sigmoid
        normalized = 1 / (1 + np.exp(-engagement))
        
        return normalized
    
    async def compute_diversity_penalty(
        self,
        user_id: str,
        post: Dict,
        recent_posts: List[Dict]
    ) -> float:
        """
        Compute diversity penalty to prevent echo chambers
        Penalizes posts too similar to recently shown content
        """
        if not recent_posts:
            return 0.0
        
        post_features = self._extract_post_features(post)
        
        # Compute similarity to recent posts
        similarities = []
        for recent_post in recent_posts[-10:]:  # Last 10 posts
            recent_features = self._extract_post_features(recent_post)
            similarity = self._compute_similarity(post_features, recent_features)
            similarities.append(similarity)
        
        # Average similarity as penalty
        avg_similarity = np.mean(similarities) if similarities else 0.0
        
        # Penalty increases with similarity
        penalty = avg_similarity * 0.3  # Max 0.3 penalty
        
        return penalty
    
    async def compute_final_score(
        self,
        user_id: str,
        post: Dict,
        recent_posts: List[Dict] = None
    ) -> Dict:
        """
        Compute final hybrid score for feed ranking
        Combines ML scoring with rule-based constraints
        """
        recent_posts = recent_posts or []
        
        # Individual score components
        ml_relevance = await self.compute_ml_relevance_score(user_id, post)
        freshness = self.compute_freshness_score(post)
        engagement = self.compute_engagement_score(post)
        diversity_penalty = await self.compute_diversity_penalty(user_id, post, recent_posts)
        
        # Weighted combination
        final_score = (
            0.5 * ml_relevance +
            0.2 * freshness +
            0.2 * engagement -
            0.1 * diversity_penalty
        )
        
        # Clamp to [0, 1]
        final_score = max(0.0, min(1.0, final_score))
        
        return {
            "post_id": str(post["_id"]),
            "ml_relevance_score": round(ml_relevance, 3),
            "freshness_score": round(freshness, 3),
            "engagement_score": round(engagement, 3),
            "diversity_penalty": round(diversity_penalty, 3),
            "final_score": round(final_score, 3)
        }
    
    async def rank_feed(
        self,
        user_id: str,
        posts: List[Dict],
        feed_type: str = "public"
    ) -> List[Dict]:
        """
        Rank posts for personalized feed
        """
        scored_posts = []
        recent_posts = []  # Track for diversity
        
        for post in posts:
            # Compute score
            score_data = await self.compute_final_score(user_id, post, recent_posts)
            
            # Store score metadata
            scored_posts.append({
                "post": post,
                "score": score_data["final_score"],
                "score_data": score_data
            })
            
            # Add to recent for diversity calculation
            recent_posts.append(post)
        
        # Sort by final score (descending)
        scored_posts.sort(key=lambda x: x["score"], reverse=True)
        
        # Store feed metadata for transparency
        db = await self._get_db()
        for item in scored_posts:
            await db.feed_metadata.update_one(
                {"post_id": item["score_data"]["post_id"]},
                {"$set": {
                    **item["score_data"],
                    "user_id": user_id,
                    "feed_type": feed_type,
                    "computed_at": datetime.utcnow()
                }},
                upsert=True
            )
        
        # Return ranked posts with scores
        return scored_posts
    
    async def get_recommendations(
        self,
        user_id: str,
        feed_type: str = "mixed",
        limit: int = 20
    ) -> List[Dict]:
        """
        Get personalized content recommendations
        """
        db = await self._get_db()
        
        # Build query based on feed type
        query = {}
        if feed_type == "public":
            query["is_anonymous"] = False
        elif feed_type == "anonymous":
            query["is_anonymous"] = True
        # "mixed" has no filter
        
        # Get recent posts (last 7 days)
        cutoff = datetime.utcnow() - timedelta(days=7)
        query["created_at"] = {"$gte": cutoff}
        
        # Fetch posts
        cursor = db.posts.find(query).limit(limit * 3)  # Fetch more for ranking
        posts = await cursor.to_list(length=limit * 3)
        
        # Rank posts
        ranked = await self.rank_feed(user_id, posts, feed_type)
        
        # Return top N
        return ranked[:limit]

# Global instance
ml_engine = MLRecommendationEngine()
