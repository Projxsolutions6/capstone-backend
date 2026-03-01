"""
AI Content Generation Service
Analyzes post text locally and generates contextual images with styled overlays.

PRIVACY:
- The analyze_content method performs ALL analysis locally using keyword
  matching and regex patterns. No post text is sent to Gemini or any
  external service.
- Image generation uses Pillow (PIL) entirely on-device.
"""
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
import io
import base64
import textwrap
from typing import Optional, Dict, List
import logging
import re

logger = logging.getLogger(__name__)


class ContentStyler:
    """Handles content styling and styled image generation (all local)."""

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

    # ── Local keyword sets for theme/sentiment detection ──────────────────────

    _POSITIVE_WORDS = frozenset([
        'happy', 'great', 'love', 'amazing', 'wonderful', 'excited', 'blessed',
        'grateful', 'joy', 'celebrate', 'win', 'success', 'beautiful', 'fantastic',
        'awesome', 'proud', 'thrilled', 'cheerful', 'delighted', 'brilliant',
        'glorious', 'magnificent', 'superb', 'incredible', 'outstanding',
    ])
    _NEGATIVE_WORDS = frozenset([
        'sad', 'bad', 'hate', 'terrible', 'awful', 'angry', 'upset',
        'disappointed', 'frustrated', 'struggle', 'hard', 'difficult',
        'miss', 'lost', 'broken', 'hurt', 'pain', 'worry', 'depressed',
        'hopeless', 'miserable', 'dreadful', 'horrible',
    ])
    _MOTIVATIONAL_WORDS = frozenset([
        'goal', 'dream', 'achieve', 'hustle', 'grind', 'motivate', 'inspire',
        'push', 'success', 'believe', 'focus', 'determination', 'ambition',
        'persist', 'overcome', 'champion', 'unstoppable', 'drive',
    ])
    _NATURE_WORDS = frozenset([
        'nature', 'tree', 'ocean', 'beach', 'mountain', 'sky', 'flower',
        'garden', 'forest', 'rain', 'sun', 'earth', 'water', 'wind', 'river',
        'sunset', 'sunrise', 'cloud', 'leaf', 'birds', 'wildlife', 'trail',
    ])
    _TECH_WORDS = frozenset([
        'tech', 'code', 'app', 'software', 'digital', 'crypto', 'data',
        'cloud', 'startup', 'innovation', 'developer', 'programming', 'ai',
        'machine', 'robot', 'algorithm', 'blockchain', 'platform',
    ])
    _ANNOUNCEMENT_PHRASES = [
        r'\bannounce\b', r'\bexcited to share\b', r'\bbig news\b',
        r'\blaunch\b', r'\bintroducing\b', r'\bofficial\b', r'\breveal\b',
        r'\bnew release\b', r'\bcoming soon\b',
    ]
    _STOP_WORDS = frozenset([
        'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'have',
        'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should',
        'may', 'might', 'can', 'to', 'of', 'in', 'on', 'at', 'by', 'for',
        'with', 'and', 'or', 'but', 'so', 'i', 'me', 'my', 'we', 'our',
        'you', 'your', 'it', 'its', 'this', 'that', 'these', 'those', 'not',
        'no', 'up', 'out', 'if', 'as', 'into', 'than', 'then', 'about',
        'just', 'from', 'they', 'them', 'their', 'he', 'she', 'his', 'her',
    ])

    def __init__(self):
        # Gemini model is NOT instantiated here — content analysis is local.
        # If future features need Gemini for non-text tasks, use gemini_secure.py.
        pass

    # ── Public API ────────────────────────────────────────────────────────────

    async def analyze_content(self, text: str) -> Dict:
        """
        Analyze post content and determine appropriate styling.

        PRIVACY: All analysis is performed locally using keyword matching
        and regex patterns. No text is sent to any external API.

        Returns:
            {
                "sentiment": str,
                "theme": str,
                "suggested_style": str,
                "image_prompt": str,   # abstract description only, no raw text
                "keywords": List[str]
            }
        """
        return self._local_analysis(text)

    async def generate_styled_image(
        self,
        text: str,
        style: str,
        image_prompt: Optional[str] = None,
        width: int = 1080,
        height: int = 1080
    ) -> str:
        """
        Generate a styled image with text overlay (fully local via Pillow).

        Returns:
            Base64-encoded PNG data URI string.
        """
        try:
            style_config = self.STYLE_TEMPLATES.get(style, self.STYLE_TEMPLATES["reflection"])

            image = self._create_gradient_background(width, height, style_config["colors"])
            image = self._add_text_overlay(image, text, style_config["font_style"], style_config["colors"])
            image = self._apply_style_effects(image, style_config["overlay"])

            buffered = io.BytesIO()
            image.save(buffered, format="PNG", quality=95)
            img_str = base64.b64encode(buffered.getvalue()).decode()

            return f"data:image/png;base64,{img_str}"

        except Exception as e:
            logger.error(f"Image generation failed: {e}")
            raise

    async def generate_post_preview(
        self,
        text: str,
        user_style_preference: Optional[str] = None
    ) -> Dict:
        """
        Generate a complete post preview with analysis and styled images.

        All content analysis is local; image generation uses Pillow only.

        Returns:
            {
                "analysis": {...},
                "suggested_styles": [{"style": ..., "description": ..., "image_url": ...}],
                "recommended_style": str
            }
        """
        analysis = await self.analyze_content(text)
        recommended_style = user_style_preference or analysis["suggested_style"]

        style_previews = []

        # Recommended style first
        try:
            recommended_image = await self.generate_styled_image(
                text, recommended_style, analysis["image_prompt"]
            )
            style_previews.append({
                "style": recommended_style,
                "description": self.STYLE_TEMPLATES[recommended_style]["description"],
                "image_url": recommended_image,
                "is_recommended": True
            })
        except Exception as e:
            logger.error(f"Failed to generate recommended style: {e}")

        # Two alternative styles
        alternative_styles = [
            s for s in ["motivational", "poetic", "reflection"]
            if s != recommended_style
        ][:2]

        for alt_style in alternative_styles:
            try:
                alt_image = await self.generate_styled_image(
                    text, alt_style, analysis["image_prompt"]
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

    # ── Local analysis (private) ──────────────────────────────────────────────

    def _local_analysis(self, text: str) -> Dict:
        """
        Full local analysis using regex and keyword matching.

        PRIVACY: No external calls. Raw text is processed in-process only.
        The returned dict never contains raw message/post text — only derived
        metadata (sentiment label, theme label, keyword list, abstract description).
        """
        text_lower = text.lower()
        words = re.findall(r'\b\w+\b', text_lower)

        # ── Sentiment ─────────────────────────────────────────────────────────
        positive_count = sum(1 for w in words if w in self._POSITIVE_WORDS)
        negative_count = sum(1 for w in words if w in self._NEGATIVE_WORDS)

        if positive_count > negative_count * 1.5:
            sentiment = "positive"
        elif negative_count > positive_count * 1.5:
            sentiment = "negative"
        elif positive_count > 0 and negative_count > 0:
            sentiment = "mixed"
        else:
            sentiment = "neutral"

        # ── Theme ─────────────────────────────────────────────────────────────
        motivational_count = sum(1 for w in words if w in self._MOTIVATIONAL_WORDS)
        nature_count = sum(1 for w in words if w in self._NATURE_WORDS)
        tech_count = sum(1 for w in words if w in self._TECH_WORDS)
        announcement_count = sum(
            1 for p in self._ANNOUNCEMENT_PHRASES
            if re.search(p, text_lower)
        )

        theme_scores = {
            "motivational": motivational_count,
            "nature": nature_count,
            "tech": tech_count,
            "announcement": announcement_count,
        }
        top_theme, top_score = max(theme_scores.items(), key=lambda kv: kv[1])

        if top_score == 0:
            theme = "celebration" if sentiment == "positive" else (
                "reflection" if sentiment == "negative" else "personal"
            )
        else:
            theme = top_theme

        # ── Keywords (local, filtered) ─────────────────────────────────────────
        keywords = [
            w for w in words
            if w not in self._STOP_WORDS and len(w) > 3
        ][:5]

        suggested_style = self._map_theme_to_style(theme)

        # Abstract image description — does NOT include raw text
        image_prompt = f"Abstract artistic {theme} theme, {sentiment} mood, vibrant colors"

        return {
            "sentiment": sentiment,
            "theme": theme,
            "suggested_style": suggested_style,
            "image_prompt": image_prompt,
            "keywords": keywords
        }

    def _map_theme_to_style(self, theme: str) -> str:
        """Map detected theme to a visual style template key."""
        mapping = {
            "motivational": "motivational",
            "celebration": "celebration",
            "reflection": "reflection",
            "announcement": "announcement",
            "nature": "nature",
            "tech": "tech",
            "personal": "poetic",
        }
        return mapping.get(theme, "reflection")

    # ── Pillow image helpers ──────────────────────────────────────────────────

    def _create_gradient_background(
        self,
        width: int,
        height: int,
        colors: List[str]
    ) -> Image.Image:
        """Create a vertical gradient background (local, no external calls)."""
        from PIL import ImageColor

        image = Image.new('RGB', (width, height))
        draw = ImageDraw.Draw(image)

        rgb_colors = [ImageColor.getrgb(c) for c in colors[:2]]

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
        """Add styled text overlay with enhanced readability."""
        draw = ImageDraw.Draw(image)
        width, height = image.size

        try:
            font_size = 72
            font = ImageFont.truetype(
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size
            )
        except Exception:
            font = ImageFont.load_default()

        wrapped_text = textwrap.fill(text, width=25)

        bbox = draw.textbbox((0, 0), wrapped_text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]

        x = (width - text_width) // 2
        y = (height - text_height) // 2

        padding = 40
        bg_rect = [x - padding, y - padding, x + text_width + padding, y + text_height + padding]

        draw.rounded_rectangle(bg_rect, radius=20, fill=(0, 0, 0, 200))

        shadow_layers = [
            (6, (0, 0, 0, 220)),
            (4, (0, 0, 0, 200)),
            (2, (0, 0, 0, 180)),
        ]
        for offset, color in shadow_layers:
            draw.multiline_text(
                (x + offset, y + offset), wrapped_text,
                font=font, fill=color, align='center'
            )

        draw.multiline_text(
            (x, y), wrapped_text,
            font=font, fill=(255, 255, 255, 255), align='center'
        )

        return image

    def _apply_style_effects(self, image: Image.Image, effect: str) -> Image.Image:
        """Apply style-specific visual effects using Pillow (local)."""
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


# Singleton instance
content_styler = ContentStyler()
