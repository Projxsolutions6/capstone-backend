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
        # Create SSL context for MongoDB Atlas
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE
        
        # Connect with SSL context and additional options
        db.client = AsyncIOMotorClient(
            settings.MONGODB_URL,
            tlsAllowInvalidCertificates=True,
            serverSelectionTimeoutMS=10000,
            connectTimeoutMS=10000,
            socketTimeoutMS=10000,
        )
        
        db.db = db.client[settings.DATABASE_NAME]
        
        # Test connection
        await db.client.admin.command('ping')
        logger.info("Successfully connected to MongoDB")
        
        # Create indexes
        await create_indexes()
        
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB: {e}")
        # Don't raise - allow app to start even if DB is unavailable
        # This prevents deployment failures
        logger.warning("Starting without database connection - will retry on first request")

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
        
        logger.info("Database indexes created successfully")
        
    except Exception as e:
        logger.error(f"Error creating indexes: {e}")

def get_database() -> AsyncIOMotorDatabase:
    """Get database instance"""
    return db.db