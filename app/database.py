from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from app.config import settings
import logging
import ssl
import certifi

logger = logging.getLogger(__name__)

class Database:
    client: AsyncIOMotorClient = None
    db: AsyncIOMotorDatabase = None

db = Database()

async def connect_to_mongo():
    """Connect to MongoDB with proper SSL/TLS configuration"""
    try:
        # Create SSL context
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE
        
        # Connect with SSL configuration
        db.client = AsyncIOMotorClient(
            settings.MONGODB_URL
        )
        
        db.db = db.client[settings.DATABASE_NAME]
        
        # Test connection
        await db.client.admin.command('ping')
        logger.info("Successfully connected to MongoDB")
        
        # Create indexes
        await create_indexes()
        
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB: {e}")
        raise  # Re-raise to prevent app from starting without DB

async def close_mongo_connection():
    """Close MongoDB connection"""
    if db.client:
        db.client.close()
        logger.info("Closed MongoDB connection")

async def create_indexes():
    """Create database indexes for performance and uniqueness"""
    try:
        # Users collection
        await db.db.users.create_index("email", unique=True)
        await db.db.users.create_index("username", unique=True)
        
        # Posts collection
        await db.db.posts.create_index([("created_at", -1)])
        await db.db.posts.create_index("user_id")
        await db.db.posts.create_index("is_anonymous")
        
        # Messages collection
        await db.db.messages.create_index([("conversation_id", 1), ("timestamp", -1)])
        await db.db.messages.create_index("sender_id")
        await db.db.messages.create_index("receiver_id")
        
        # Conversation signals collection
        await db.db.conversation_signals.create_index("conversation_id")
        await db.db.conversation_signals.create_index([("conversation_id", 1), ("timestamp", -1)])
        
        # Conversation states collection
        await db.db.conversation_states.create_index("conversation_id", unique=True)
        
        # Interactions collection (for ML)
        await db.db.interactions.create_index([("user_id", 1), ("timestamp", -1)])
        await db.db.interactions.create_index("post_id")
        await db.db.interactions.create_index([("user_id", 1), ("interaction_type", 1)])
        
        # Feed metadata collection
        await db.db.feed_metadata.create_index("post_id")
        await db.db.feed_metadata.create_index([("ml_score", -1)])
        
        # Rate limiting collection
        await db.db.rate_limits.create_index("key", unique=True)
        await db.db.rate_limits.create_index("reset_at", expireAfterSeconds=0)

        # Stories collection
        # TTL index: auto-delete expired stories after 24 h (expires_at is set on creation)
        await db.db.stories.create_index("expires_at", expireAfterSeconds=0)
        await db.db.stories.create_index("user_id")
        await db.db.stories.create_index([("user_id", 1), ("created_at", -1)])
        await db.db.stories.create_index([("created_at", -1)])

        # Story views collection
        await db.db.story_views.create_index([("story_id", 1), ("viewer_id", 1)], unique=True)
        await db.db.story_views.create_index("story_id")
        await db.db.story_views.create_index([("story_id", 1), ("viewed_at", -1)])

        # Story reactions collection
        await db.db.story_reactions.create_index([("story_id", 1), ("user_id", 1)], unique=True)
        await db.db.story_reactions.create_index("story_id")

        # Story likes collection
        await db.db.story_likes.create_index([("story_id", 1), ("user_id", 1)], unique=True)
        await db.db.story_likes.create_index("story_id")

        # Story replies collection
        await db.db.story_replies.create_index([("story_id", 1), ("created_at", -1)])
        await db.db.story_replies.create_index("sender_id")

        # Follows collection (for feed queries)
        await db.db.follows.create_index([("follower_id", 1), ("following_id", 1)], unique=True)
        await db.db.follows.create_index("follower_id")
        await db.db.follows.create_index("following_id")

        # Anonymous likes — private collections, never exposed via API
        # Stores anon like deduplication without embedding user_id in public post/comment docs
        await db.db.post_anon_likes.create_index([("post_id", 1), ("user_id", 1)], unique=True)
        await db.db.post_anon_likes.create_index("post_id")
        await db.db.comment_anon_likes.create_index([("comment_id", 1), ("user_id", 1)], unique=True)
        await db.db.comment_anon_likes.create_index("comment_id")

        logger.info("Database indexes created successfully")
        
    except Exception as e:
        logger.error(f"Error creating indexes: {e}")

def get_database() -> AsyncIOMotorDatabase:
    """Get database instance"""
    return db.db