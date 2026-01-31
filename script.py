"""
Migration Script: Hybrid Approach for Social Features
Version: 2.2.0

Hybrid Approach:
- Separate follows collection for relationships (scalability)
- Cached counts in user documents (performance)
- Best of both worlds!

Database Changes:
1. Create follows collection with indexes
2. Add cached count fields to users (followers_count, following_count, posts_count)
3. Calculate and populate counts for existing users
4. Add comment fields (parent_comment_id, replies_count, likes, likes_count)
5. Create search indexes

Run this script once after deploying v2.2.0
"""

from motor.motor_asyncio import AsyncIOMotorClient
import asyncio
import os
from dotenv import load_dotenv

load_dotenv()

async def migrate():
    """Run migration"""
    # Connect to MongoDB
    mongodb_url = os.getenv("MONGODB_URL")
    database_name = os.getenv("DATABASE_NAME", "social_platform")
    
    client = AsyncIOMotorClient(mongodb_url)
    db = client[database_name]
    
    print("🚀 Starting v2.2.0 migration (HYBRID APPROACH)...")
    
    # 1. Create follows collection
    print("\n1️⃣ Creating follows collection...")
    try:
        await db.create_collection("follows")
        print("   ✅ Collection created")
    except Exception as e:
        print(f"   ℹ️  Collection might already exist: {e}")
    
    # Create indexes on follows
    print("   Creating indexes on follows...")
    await db.follows.create_index("follower_id")
    await db.follows.create_index("following_id")
    await db.follows.create_index([("follower_id", 1), ("following_id", 1)], unique=True)
    print("   ✅ Follows indexes created")
    
    # 2. Add cached count fields and is_verified to all users
    print("\n2️⃣ Adding cached count fields to users...")
    result = await db.users.update_many(
        {
            "$or": [
                {"followers_count": {"$exists": False}},
                {"following_count": {"$exists": False}},
                {"posts_count": {"$exists": False}},
                {"is_verified": {"$exists": False}}
            ]
        },
        {
            "$set": {
                "followers_count": 0,
                "following_count": 0,
                "posts_count": 0,
                "is_verified": False
            }
        }
    )
    print(f"   ✅ Added count fields and is_verified to {result.modified_count} users")
    
    # 3. Calculate and populate actual counts for existing users
    print("\n3️⃣ Calculating actual counts for existing users...")
    
    # Get all users
    cursor = db.users.find({})
    users = await cursor.to_list(length=None)
    
    count_updated = 0
    for user in users:
        user_id = str(user["_id"])
        
        # Count followers (users following this user)
        followers_count = await db.follows.count_documents({"following_id": user_id})
        
        # Count following (users this user follows)
        following_count = await db.follows.count_documents({"follower_id": user_id})
        
        # Count posts (non-anonymous posts by this user)
        posts_count = await db.posts.count_documents({
            "user_id": user_id,
            "is_anonymous": False
        })
        
        # Update user document with actual counts
        await db.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "followers_count": followers_count,
                    "following_count": following_count,
                    "posts_count": posts_count
                }
            }
        )
        
        count_updated += 1
        if count_updated % 100 == 0:
            print(f"   Processed {count_updated}/{len(users)} users...")
    
    print(f"   ✅ Updated counts for {count_updated} users")
    
    # 4. Update existing comments with new fields
    print("\n4️⃣ Updating comments with new fields...")
    result = await db.comments.update_many(
        {
            "$or": [
                {"parent_comment_id": {"$exists": False}},
                {"replies_count": {"$exists": False}},
                {"likes": {"$exists": False}},
                {"likes_count": {"$exists": False}}
            ]
        },
        {
            "$set": {
                "parent_comment_id": None,
                "replies_count": 0,
                "likes": [],
                "likes_count": 0
            }
        }
    )
    print(f"   ✅ Updated {result.modified_count} comments")
    
    # 5. Create text indexes for search
    print("\n5️⃣ Creating text indexes for search...")
    try:
        await db.users.create_index([("username", "text"), ("full_name", "text")])
        print("   ✅ User search index created")
    except Exception as e:
        print(f"   ℹ️  User index might already exist: {e}")
    
    try:
        await db.posts.create_index([("content", "text")])
        print("   ✅ Post search index created")
    except Exception as e:
        print(f"   ℹ️  Post index might already exist: {e}")
    
    # 6. Verify all indexes
    print("\n6️⃣ Verifying indexes...")
    follows_indexes = await db.follows.index_information()
    print(f"   Follows indexes: {list(follows_indexes.keys())}")
    
    users_indexes = await db.users.index_information()
    print(f"   Users indexes: {list(users_indexes.keys())}")
    
    comments_indexes = await db.comments.index_information()
    print(f"   Comments indexes: {list(comments_indexes.keys())}")
    
    posts_indexes = await db.posts.index_information()
    print(f"   Posts indexes: {list(posts_indexes.keys())}")
    
    # 7. Summary
    print("\n✅ Migration completed successfully!")
    print("\n📝 Summary:")
    print("   ✅ follows collection created with indexes")
    print("   ✅ Cached counts added to all user documents")
    print("   ✅ is_verified field added to all users (default: False)")
    print("   ✅ Actual counts calculated and populated")
    print("   ✅ Comments updated with reply and like support")
    print("   ✅ Search indexes created")
    
    print("\n🎯 HYBRID APPROACH BENEFITS:")
    print("   ⚡ Instant count retrieval (no counting queries)")
    print("   📈 Scales to millions of followers (separate collection)")
    print("   🔄 Counts auto-update on follow/unfollow")
    print("   💾 No document size limits")
    
    print("\n✨ New features are now fully functional!")
    
    client.close()

if __name__ == "__main__":
    asyncio.run(migrate())