"""
Cloudinary Upload Utility
Handles image uploads for profile pictures and post media
"""

import cloudinary
import cloudinary.uploader
from cloudinary.utils import cloudinary_url
from fastapi import UploadFile, HTTPException, status
from app.config import settings
import logging
from typing import Optional, Dict
import io
from PIL import Image

logger = logging.getLogger(__name__)

# Configure Cloudinary
cloudinary.config(
    cloud_name=settings.CLOUDINARY_CLOUD_NAME,
    api_key=settings.CLOUDINARY_API_KEY,
    api_secret=settings.CLOUDINARY_API_SECRET,
    secure=True
)

class CloudinaryUploader:
    """Handle all Cloudinary upload operations"""

    # Maximum file sizes
    MAX_PROFILE_PICTURE_SIZE = 5 * 1024 * 1024   # 5MB
    MAX_POST_IMAGE_SIZE = 10 * 1024 * 1024        # 10MB
    MAX_STORY_IMAGE_SIZE = 10 * 1024 * 1024       # 10MB
    MAX_STORY_VIDEO_SIZE = 50 * 1024 * 1024       # 50MB

    # Allowed formats
    ALLOWED_IMAGE_FORMATS = {"jpg", "jpeg", "png", "gif", "webp"}
    ALLOWED_VIDEO_FORMATS = {"mp4", "mov", "avi", "webm", "mkv"}
    
    @staticmethod
    async def validate_image(file: UploadFile, max_size: int) -> bytes:
        """Validate image file"""
        # Check content type
        if not file.content_type or not file.content_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be an image"
            )
        
        # Read file content
        content = await file.read()
        
        # Check file size
        if len(content) > max_size:
            max_size_mb = max_size / (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Image size must be less than {max_size_mb}MB"
            )
        
        # Validate it's actually an image
        try:
            image = Image.open(io.BytesIO(content))
            image.verify()
            
            # Check format
            if image.format.lower() not in CloudinaryUploader.ALLOWED_IMAGE_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Image format must be one of: {', '.join(CloudinaryUploader.ALLOWED_IMAGE_FORMATS)}"
                )
        except Exception as e:
            logger.error(f"Image validation failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid image file"
            )
        
        return content
    
    @staticmethod
    async def upload_profile_picture(
        file: UploadFile,
        user_id: str,
        old_image_url: Optional[str] = None
    ) -> Dict[str, str]:
        """
        Upload profile picture to Cloudinary
        
        Args:
            file: The uploaded file
            user_id: User ID for unique naming
            old_image_url: Previous profile picture URL (for deletion)
            
        Returns:
            Dict with url and public_id
        """
        try:
            # Validate image
            content = await CloudinaryUploader.validate_image(
                file,
                CloudinaryUploader.MAX_PROFILE_PICTURE_SIZE
            )
            
            # Delete old image if exists
            if old_image_url:
                await CloudinaryUploader.delete_image_from_url(old_image_url)
            
            # Upload to Cloudinary
            upload_result = cloudinary.uploader.upload(
                content,
                folder="profile_pictures",
                public_id=f"user_{user_id}",
                overwrite=True,
                transformation=[
                    {"width": 400, "height": 400, "crop": "fill", "gravity": "face"},
                    {"quality": "auto:good"},
                    {"fetch_format": "auto"}
                ]
            )
            
            logger.info(f"Profile picture uploaded for user {user_id}: {upload_result['secure_url']}")
            
            return {
                "url": upload_result["secure_url"],
                "public_id": upload_result["public_id"]
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Cloudinary upload failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload image"
            )
    
    @staticmethod
    async def upload_post_image(
        file: UploadFile,
        user_id: str,
        post_id: Optional[str] = None
    ) -> Dict[str, str]:
        """
        Upload post image to Cloudinary
        
        Args:
            file: The uploaded file
            user_id: User ID
            post_id: Optional post ID for naming
            
        Returns:
            Dict with url and public_id
        """
        try:
            # Validate image
            content = await CloudinaryUploader.validate_image(
                file,
                CloudinaryUploader.MAX_POST_IMAGE_SIZE
            )
            
            # Generate unique public_id
            import uuid
            unique_id = post_id or str(uuid.uuid4())
            
            # Upload to Cloudinary
            upload_result = cloudinary.uploader.upload(
                content,
                folder="post_images",
                public_id=f"post_{user_id}_{unique_id}",
                transformation=[
                    {"width": 1080, "crop": "limit"},
                    {"quality": "auto:good"},
                    {"fetch_format": "auto"}
                ]
            )
            
            logger.info(f"Post image uploaded: {upload_result['secure_url']}")
            
            return {
                "url": upload_result["secure_url"],
                "public_id": upload_result["public_id"]
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Cloudinary upload failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload image"
            )
    
    @staticmethod
    async def delete_image_from_url(image_url: str) -> bool:
        """
        Delete image from Cloudinary using URL
        
        Args:
            image_url: Cloudinary image URL
            
        Returns:
            True if deleted successfully
        """
        try:
            # Extract public_id from URL
            # URL format: https://res.cloudinary.com/{cloud_name}/image/upload/{transformations}/{public_id}.{format}
            if "cloudinary.com" not in image_url:
                return False
            
            # Get public_id from URL
            parts = image_url.split("/")
            if "upload" in parts:
                upload_index = parts.index("upload")
                # Everything after upload/ is version/public_id or public_id
                public_id_parts = parts[upload_index + 1:]
                
                # Skip version if exists (starts with v)
                if public_id_parts[0].startswith("v"):
                    public_id_parts = public_id_parts[1:]
                
                # Join remaining parts and remove extension
                public_id_with_ext = "/".join(public_id_parts)
                public_id = public_id_with_ext.rsplit(".", 1)[0]
                
                # Delete from Cloudinary
                result = cloudinary.uploader.destroy(public_id)
                logger.info(f"Deleted image: {public_id}, result: {result}")
                
                return result.get("result") == "ok"
            
            return False
            
        except Exception as e:
            logger.error(f"Failed to delete image from Cloudinary: {e}")
            return False
    
    @staticmethod
    async def delete_image_by_public_id(public_id: str) -> bool:
        """
        Delete image from Cloudinary using public_id
        
        Args:
            public_id: Cloudinary public_id
            
        Returns:
            True if deleted successfully
        """
        try:
            result = cloudinary.uploader.destroy(public_id)
            logger.info(f"Deleted image: {public_id}, result: {result}")
            return result.get("result") == "ok"
        except Exception as e:
            logger.error(f"Failed to delete image: {e}")
            return False

    @staticmethod
    async def validate_video(file: UploadFile, max_size: int) -> bytes:
        """Validate video file type and size."""
        # Check content type
        if not file.content_type or not file.content_type.startswith("video/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be a video",
            )

        content = await file.read()

        if len(content) > max_size:
            max_size_mb = max_size / (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Video size must be less than {max_size_mb}MB",
            )

        # Basic check — video files start with known magic bytes
        # MP4: ftyp, MOV: ftyp, WebM: 1a 45 df a3
        magic = content[:12]
        if not (
            magic[4:8] in (b"ftyp", b"moov", b"mdat")  # MP4/MOV
            or magic[:4] == b"\x1a\x45\xdf\xa3"         # WebM/MKV
            or magic[:4] == b"RIFF"                      # AVI
        ):
            # Lenient: trust content-type header if magic bytes unrecognised
            logger.warning("Video magic bytes unrecognised — trusting Content-Type header")

        return content

    @staticmethod
    async def upload_story_image(
        file: UploadFile,
        user_id: str,
        story_id: Optional[str] = None,
    ) -> Dict[str, str]:
        """Upload story photo to Cloudinary (max 10MB, portrait optimised)."""
        try:
            content = await CloudinaryUploader.validate_image(
                file,
                CloudinaryUploader.MAX_STORY_IMAGE_SIZE,
            )

            import uuid
            unique_id = story_id or str(uuid.uuid4())

            upload_result = cloudinary.uploader.upload(
                content,
                folder="story_media",
                public_id=f"story_img_{user_id}_{unique_id}",
                transformation=[
                    {"width": 1080, "height": 1920, "crop": "limit"},
                    {"quality": "auto:good"},
                    {"fetch_format": "auto"},
                ],
            )

            logger.info("Story image uploaded: %s", upload_result["secure_url"])
            return {
                "url": upload_result["secure_url"],
                "public_id": upload_result["public_id"],
                "resource_type": "image",
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error("Cloudinary story image upload failed: %s", e)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload story image",
            )

    @staticmethod
    async def upload_story_video(
        file: UploadFile,
        user_id: str,
        story_id: Optional[str] = None,
    ) -> Dict[str, str]:
        """Upload story video to Cloudinary (max 50MB)."""
        try:
            content = await CloudinaryUploader.validate_video(
                file,
                CloudinaryUploader.MAX_STORY_VIDEO_SIZE,
            )

            import uuid
            unique_id = story_id or str(uuid.uuid4())

            upload_result = cloudinary.uploader.upload(
                content,
                resource_type="video",
                folder="story_media",
                public_id=f"story_vid_{user_id}_{unique_id}",
                transformation=[
                    {"width": 1080, "height": 1920, "crop": "limit"},
                    {"quality": "auto"},
                    {"format": "mp4"},
                ],
            )

            logger.info("Story video uploaded: %s", upload_result["secure_url"])
            return {
                "url": upload_result["secure_url"],
                "public_id": upload_result["public_id"],
                "resource_type": "video",
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error("Cloudinary story video upload failed: %s", e)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload story video",
            )


# Create singleton instance
uploader = CloudinaryUploader()