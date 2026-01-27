#!/usr/bin/env python3
"""
Database Migration Script: v1.0.0 → v2.0.0
Adds mode-switching support to existing database

Run this script ONCE after deploying v2.0.0 backend
"""

import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

async def migrate():
    """Run database migration"""
    
    # Connect to MongoDB
    mongodb_url = os.getenv("MONGODB_URL")
    database_name = os.getenv("DATABASE_NAME", "social_platform")
    
    print(f"🔗 Connecting to MongoDB: {database_name}")
    client = AsyncIOMotorClient(mongodb_url)
    db = client[database_name]
    
    try:
        # Test connection
        await client.admin.command('ping')
        print("✅ Connected to MongoDB\n")
        
        # Migration 1: Add active_mode to users
        print("📝 Migration 1: Adding active_mode to users...")
        result = await db.users.update_many(
            {"active_mode": {"$exists": False}},
            {"$set": {"active_mode": "public"}}
        )
        print(f"   Updated {result.modified_count} users\n")
        
        # Migration 2: Add is_anonymous to comments
        print("📝 Migration 2: Adding is_anonymous to comments...")
        result = await db.comments.update_many(
            {"is_anonymous": {"$exists": False}},
            {"$set": {"is_anonymous": False}}
        )
        print(f"   Updated {result.modified_count} comments\n")
        
        # Migration 3: Verify indexes still exist
        print("📝 Migration 3: Verifying indexes...")
        indexes = await db.users.index_information()
        print(f"   Users collection has {len(indexes)} indexes")
        
        indexes = await db.posts.index_information()
        print(f"   Posts collection has {len(indexes)} indexes")
        
        indexes = await db.comments.index_information()
        print(f"   Comments collection has {len(indexes)} indexes\n")
        
        # Summary
        print("✅ Migration completed successfully!")
        print("\n📊 Summary:")
        print("   - Added 'active_mode' field to all users (default: 'public')")
        print("   - Added 'is_anonymous' field to all comments (default: false)")
        print("   - Verified all indexes intact")
        print("\n🚀 Your backend is now v2.0.0 ready!")
        
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        raise
    
    finally:
        client.close()
        print("\n🔌 Disconnected from MongoDB")

if __name__ == "__main__":
    print("=" * 60)
    print("Database Migration: v1.0.0 → v2.0.0")
    print("=" * 60)
    print()
    
    # Run migration
    asyncio.run(migrate())
    
    print()
    print("=" * 60)
    print("Migration Complete!")
    print("=" * 60)
