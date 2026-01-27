"""
AI Content Generation Service
Analyzes post text and generates contextual images with styled overlays
"""
import google.generativeai as genai
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
import io
import base64
import textwrap
from typing import Optional, Dict, List, Tuple
import logging
import os
import requests
from datetime import datetime

logger = logging.getLogger(__name__)

# Configure Gemini
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

class ContentStyler:
    """Handles AI-powered content styling and image generation"""
    
    STYLE_TEMPLATES = {
        "motivational": {
            "colors": ["#FF6B6B", "#4ECDC4", "#FFE66D"],
            "font_style": "bold",
            "overlay": "gradient",
            "description": "Energetic and inspiring"
        },
        "poetic": {
            "colors": ["#A8DADC", "#457B9D", "#1D3557"],
            "font_style": "italic",
            "overlay": "soft_blur",
            "description": "Elegant and thoughtful"
        },
        "celebration": {
            "colors": ["#FFD700", "#FF69B4", "#00CED1"],
            "font_style": "bold",
            "overlay": "sparkle",
            "description": "Joyful and festive"
        },
        "reflection": {
            "colors": ["#6C757D", "#ADB5BD", "#DEE2E6"],
            "font_style": "regular",
            "overlay": "muted",
            "description": "Calm and contemplative"
        },
        "announcement": {
            "colors": ["#8B0000", "#DC143C", "#FFFFFF"],
            "font_style": "bold",
            "overlay": "sharp",
            "description": "Bold and attention-grabbing"
        },
        "nature": {
            "colors": ["#2D6A4F", "#52B788", "#B7E4C7"],
            "font_style": "regular",
            "overlay": "natural",
            "description": "Earthy and organic"
        },
        "tech": {
            "colors": ["#0A0A0A", "#1A1A1A", "#8B0000"],
            "font_style": "bold",
            "overlay": "grid",
            "description": "Modern and digital"
        }
    }
    
    def __init__(self):
        self.model = genai.GenerativeModel('gemini-pro') if GEMINI_API_KEY else None
    
    async def analyze_content(self, text: str) -> Dict:
        """
        Analyze text content and determine appropriate styling
        
        Returns:
            {
                "sentiment": str,
                "theme": str,
                "suggested_style": str,
                "image_prompt": str,
                "keywords": List[str]
            }
        """
        if not self.model:
            # Fallback to simple analysis
            return self._simple_analysis(text)
        
        try:
            prompt = f"""Analyze this social media post and provide:
1. Sentiment (positive/negative/neutral/mixed)
2. Main theme (motivational/celebration/reflection/announcement/nature/tech/personal)
3. 3-5 keywords that capture the essence
4. A visual description for an AI image generator (20-30 words, vivid and artistic)

Post: "{text}"

Respond in JSON format:
{{
    "sentiment": "...",
    "theme": "...",
    "keywords": ["...", "..."],
    "image_prompt": "..."
}}
"""
            
            response = await self.model.generate_content_async(prompt)
            
            # Parse response
            import json
            result = json.loads(response.text.strip().replace('```json', '').replace('```', ''))
            
            # Map theme to style
            theme = result.get("theme", "reflection")
            suggested_style = self._map_theme_to_style(theme)
            
            return {
                "sentiment": result.get("sentiment", "neutral"),
                "theme": theme,
                "suggested_style": suggested_style,
                "image_prompt": result.get("image_prompt", ""),
                "keywords": result.get("keywords", [])
            }
            
        except Exception as e:
            logger.error(f"Content analysis failed: {e}")
            return self._simple_analysis(text)
    
    def _simple_analysis(self, text: str) -> Dict:
        """Fallback analysis without AI"""
        text_lower = text.lower()
        
        # Simple sentiment
        positive_words = ['happy', 'great', 'love', 'amazing', 'wonderful', 'excited']
        negative_words = ['sad', 'bad', 'hate', 'terrible', 'awful']
        
        positive_count = sum(1 for word in positive_words if word in text_lower)
        negative_count = sum(1 for word in negative_words if word in text_lower)
        
        if positive_count > negative_count:
            sentiment = "positive"
            theme = "celebration"
        elif negative_count > positive_count:
            sentiment = "negative"
            theme = "reflection"
        else:
            sentiment = "neutral"
            theme = "personal"
        
        suggested_style = self._map_theme_to_style(theme)
        
        return {
            "sentiment": sentiment,
            "theme": theme,
            "suggested_style": suggested_style,
            "image_prompt": f"Abstract artistic representation of: {text[:50]}",
            "keywords": text_lower.split()[:5]
        }
    
    def _map_theme_to_style(self, theme: str) -> str:
        """Map theme to visual style template"""
        theme_mapping = {
            "motivational": "motivational",
            "celebration": "celebration",
            "reflection": "reflection",
            "announcement": "announcement",
            "nature": "nature",
            "tech": "tech",
            "personal": "poetic"
        }
        return theme_mapping.get(theme, "reflection")
    
    async def generate_styled_image(
        self,
        text: str,
        style: str,
        image_prompt: Optional[str] = None,
        width: int = 1080,
        height: int = 1080
    ) -> str:
        """
        Generate a styled image with text overlay
        
        Returns:
            Base64 encoded image string
        """
        try:
            # Get style config
            style_config = self.STYLE_TEMPLATES.get(style, self.STYLE_TEMPLATES["reflection"])
            
            # Create base image (gradient background)
            image = self._create_gradient_background(
                width, height, 
                style_config["colors"]
            )
            
            # Add text overlay
            image = self._add_text_overlay(
                image, text,
                style_config["font_style"],
                style_config["colors"]
            )
            
            # Apply style-specific effects
            image = self._apply_style_effects(image, style_config["overlay"])
            
            # Convert to base64
            buffered = io.BytesIO()
            image.save(buffered, format="PNG", quality=95)
            img_str = base64.b64encode(buffered.getvalue()).decode()
            
            return f"data:image/png;base64,{img_str}"
            
        except Exception as e:
            logger.error(f"Image generation failed: {e}")
            raise
    
    def _create_gradient_background(
        self, 
        width: int, 
        height: int, 
        colors: List[str]
    ) -> Image.Image:
        """Create gradient background"""
        from PIL import ImageColor
        
        image = Image.new('RGB', (width, height))
        draw = ImageDraw.Draw(image)
        
        # Convert hex to RGB
        rgb_colors = [ImageColor.getrgb(c) for c in colors[:2]]
        
        # Create vertical gradient
        for y in range(height):
            ratio = y / height
            r = int(rgb_colors[0][0] * (1 - ratio) + rgb_colors[1][0] * ratio)
            g = int(rgb_colors[0][1] * (1 - ratio) + rgb_colors[1][1] * ratio)
            b = int(rgb_colors[0][2] * (1 - ratio) + rgb_colors[1][2] * ratio)
            
            draw.line([(0, y), (width, y)], fill=(r, g, b))
        
        return image
    
    def _add_text_overlay(
        self,
        image: Image.Image,
        text: str,
        font_style: str,
        colors: List[str]
    ) -> Image.Image:
        """Add styled text overlay with enhanced readability"""
        draw = ImageDraw.Draw(image)
        width, height = image.size
        
        # Load font (fallback to default if custom not available)
        try:
            font_size = 72  # Increased from 60
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
        except:
            font = ImageFont.load_default()
        
        # Wrap text
        max_width = width - 160  # Increased margin from 120
        wrapped_text = textwrap.fill(text, width=25)  # Reduced from 30 for better wrapping
        
        # Get text bounding box
        bbox = draw.textbbox((0, 0), wrapped_text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        
        # Center text
        x = (width - text_width) // 2
        y = (height - text_height) // 2
        
        # Add semi-transparent background rectangle for readability
        padding = 40
        bg_rect = [
            x - padding,
            y - padding,
            x + text_width + padding,
            y + text_height + padding
        ]
        
        # Draw rounded rectangle background with high opacity
        draw.rounded_rectangle(
            bg_rect,
            radius=20,
            fill=(0, 0, 0, 200)  # Much darker background
        )
        
        # Add multiple shadow layers for depth
        shadow_layers = [
            (6, (0, 0, 0, 220)),
            (4, (0, 0, 0, 200)),
            (2, (0, 0, 0, 180))
        ]
        
        for offset, color in shadow_layers:
            draw.multiline_text(
                (x + offset, y + offset),
                wrapped_text,
                font=font,
                fill=color,
                align='center'
            )
        
        # Add main text in bright white
        draw.multiline_text(
            (x, y),
            wrapped_text,
            font=font,
            fill=(255, 255, 255, 255),  # Full opacity white
            align='center'
        )
        
        return image
    
    def _apply_style_effects(
        self,
        image: Image.Image,
        effect: str
    ) -> Image.Image:
        """Apply style-specific visual effects"""
        if effect == "soft_blur":
            image = image.filter(ImageFilter.GaussianBlur(radius=1))
        
        elif effect == "muted":
            enhancer = ImageEnhance.Color(image)
            image = enhancer.enhance(0.7)
        
        elif effect == "sharp":
            enhancer = ImageEnhance.Sharpness(image)
            image = enhancer.enhance(2.0)
        
        elif effect == "sparkle":
            enhancer = ImageEnhance.Brightness(image)
            image = enhancer.enhance(1.1)
        
        return image
    
    async def generate_post_preview(
        self,
        text: str,
        user_style_preference: Optional[str] = None
    ) -> Dict:
        """
        Generate complete post preview with analysis and styled image
        
        Returns:
            {
                "analysis": {...},
                "suggested_styles": [
                    {"style": "...", "description": "...", "image_url": "..."}
                ],
                "recommended_style": "..."
            }
        """
        # Analyze content
        analysis = await self.analyze_content(text)
        
        # Get suggested style
        recommended_style = user_style_preference or analysis["suggested_style"]
        
        # Generate preview for top 3 styles
        style_previews = []
        
        # Recommended style first
        try:
            recommended_image = await self.generate_styled_image(
                text,
                recommended_style,
                analysis["image_prompt"]
            )
            
            style_previews.append({
                "style": recommended_style,
                "description": self.STYLE_TEMPLATES[recommended_style]["description"],
                "image_url": recommended_image,
                "is_recommended": True
            })
        except Exception as e:
            logger.error(f"Failed to generate recommended style: {e}")
        
        # Add 2 alternative styles
        alternative_styles = [
            style for style in ["motivational", "poetic", "reflection"]
            if style != recommended_style
        ][:2]
        
        for alt_style in alternative_styles:
            try:
                alt_image = await self.generate_styled_image(
                    text,
                    alt_style,
                    analysis["image_prompt"]
                )
                
                style_previews.append({
                    "style": alt_style,
                    "description": self.STYLE_TEMPLATES[alt_style]["description"],
                    "image_url": alt_image,
                    "is_recommended": False
                })
            except Exception as e:
                logger.error(f"Failed to generate alternative style {alt_style}: {e}")
        
        return {
            "analysis": analysis,
            "suggested_styles": style_previews,
            "recommended_style": recommended_style
        }


# Create singleton instance
content_styler = ContentStyler()