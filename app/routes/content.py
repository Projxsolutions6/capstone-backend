"""
Content Generation Routes
AI-powered post styling and image generation
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import Optional, List, Dict
from app.auth import get_current_user
from app.content_styler import content_styler
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/content", tags=["Content Generation"])

class ContentAnalysisRequest(BaseModel):
    text: str
    
class StylePreviewRequest(BaseModel):
    text: str
    style: Optional[str] = None

class GenerateStyledImageRequest(BaseModel):
    text: str
    style: str
    width: Optional[int] = 1080
    height: Optional[int] = 1080

@router.post("/analyze")
async def analyze_content(
    request: ContentAnalysisRequest,
    current_user = Depends(get_current_user)
):
    """
    Analyze post content and suggest styling
    
    Returns theme, sentiment, keywords, and suggested visual style
    """
    try:
        analysis = await content_styler.analyze_content(request.text)
        return {
            "success": True,
            **analysis
        }
    except Exception as e:
        logger.error(f"Content analysis failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to analyze content"
        )

@router.post("/preview")
async def generate_preview(
    request: StylePreviewRequest,
    current_user = Depends(get_current_user)
):
    """
    Generate complete post preview with multiple style options
    
    Returns:
    - Content analysis
    - 3 styled image previews
    - Recommended style
    """
    try:
        preview = await content_styler.generate_post_preview(
            text=request.text,
            user_style_preference=request.style
        )
        
        return {
            "success": True,
            "analysis": preview.get("analysis", {}),
            "suggested_styles": preview.get("suggested_styles", []),
            "recommended_style": preview.get("recommended_style", "reflection")
        }
    except Exception as e:
        logger.error(f"Preview generation failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate preview: {str(e)}"
        )

@router.post("/generate-image")
async def generate_styled_image(
    request: GenerateStyledImageRequest,
    current_user = Depends(get_current_user)
):
    """
    Generate a single styled image with specific style
    
    Returns base64 encoded image
    """
    try:
        image_url = await content_styler.generate_styled_image(
            text=request.text,
            style=request.style,
            width=request.width,
            height=request.height
        )
        
        return {
            "success": True,
            "image_url": image_url,
            "style": request.style
        }
    except Exception as e:
        logger.error(f"Image generation failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate image"
        )

@router.get("/styles")
async def get_available_styles():
    """
    Get list of available styling templates
    """
    return {
        "success": True,
        "styles": {
            name: {
                "description": config["description"],
                "colors": config["colors"]
            }
            for name, config in content_styler.STYLE_TEMPLATES.items()
        }
    }