"""
Content Generator - Creates engaging posts and images
Supports multiple AI services (OpenAI, Groq) and free image sources
"""

import os
import requests
import json
from datetime import datetime
from typing import List, Tuple, Optional
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO
import logging
import random
import re

from config import (
    OPENAI_API_KEY, GROQ_API_KEY, CHANNEL_TOPIC, 
    USE_DALLE, USE_UNSPLASH, UNSPLASH_ACCESS_KEY,
    USE_GROQ, GROQ_MODEL, IMAGES_DIR, LOGS_DIR
)
from news_feed import fetch_headlines

logger = logging.getLogger(__name__)

THEMES = [
    "AI in everyday work",
    "money, prices and how people pay",
    "attention, habits and behaviour",
    "internet culture and online communities",
    "everyday life: home, cities, shopping, food",
    "trust, privacy and who controls information",
    "work, careers and skills",
    "relationships and loneliness in a connected world",
]
RECENT_POSTS_FILE = os.path.join(LOGS_DIR, "recent_posts.json")
RECENT_POSTS_KEEP = 8

class ContentGenerator:
    """Generate AI-driven posts and images"""
    
    def __init__(self):
        self.topic = CHANNEL_TOPIC
        self.last_image_query: Optional[str] = None
        
    def generate_post_text(self, time_of_day: str = "morning") -> str:
        """
        Generate engaging post text using AI

        Args:
            time_of_day: "morning" or "evening"

        Returns:
            Generated post text
        """
        self.last_image_query = None
        if USE_GROQ and GROQ_API_KEY:
            provider = "groq"
        elif OPENAI_API_KEY:
            provider = "openai"
        else:
            return self._generate_fallback_post(time_of_day)

        try:
            system, user = self._build_prompt(time_of_day)
            raw = self._complete(provider, system, user)
            post, image_query = self._parse_reply(raw)
            if not post:
                raise ValueError("empty post")
            post = self._tidy(post)
            self._remember(post)
            self.last_image_query = image_query
            return post
        except Exception as e:
            model = GROQ_MODEL if provider == "groq" else "gpt-4o-mini"
            logger.error(f"{provider} error ({model}): {e} - posting a fallback post instead")
            return self._generate_fallback_post(time_of_day)

    # ---- prompt -------------------------------------------------------

    def _build_prompt(self, time_of_day: str) -> Tuple[str, str]:
        theme = random.choice(THEMES)
        headlines = fetch_headlines(10)
        recent = self._load_recent()

        system = (
            "You write \"Signals of the Future\", a Telegram channel that notices "
            "quiet changes already happening in AI, money, behaviour, internet "
            "culture and everyday life, before most people name them. "
            "Your voice: calm, observational, precise, a little dry. Never preachy, "
            "never hype, no buzzwords, no hashtags, no calls to action."
        )

        parts = []
        if headlines:
            parts.append(
                "Today's headlines (raw material, not the topic list):\n"
                + "\n".join(f"- {h}" for h in headlines)
                + "\n\nPick exactly ONE headline, ideally one touching this "
                "theme: " + theme + ". Use only that headline; never combine "
                "stories or link unrelated news.\n"
                "Rules for facts: state only what the headline says, in one "
                "line at most. Add no numbers, names, causes, reactions or "
                "market moves that are not in the headline.\n"
                "Then spend the rest of the post on the human or social "
                "shift the story reveals: what people are starting to do, "
                "expect or accept differently. That is the point of the post, "
                "not the news. Don't sound like a news summary or an analyst; "
                "no labels like \"Shift:\" or \"Signal:\".\n"
                "Develop ONE idea that builds line by line, like a short "
                "thought, not a list of trends. Never state predictions or "
                "trends as facts (\"investors ask...\", \"a market emerges\"); "
                "if you speculate, make it a question or an \"if\". Prefer an "
                "everyday, relatable image over industry jargon. Don't name "
                "private or little-known people; say \"a founder\", \"one city\"."
            )
        else:
            parts.append(
                f"Theme for this post: {theme}. Pick one specific, concrete, "
                "real everyday example and write about the shift behind it. "
                "Do not invent statistics, laws or named events."
            )

        parts.append(
            "Format, strictly:\n"
            "- Line 1: one fitting emoji, a space, then a short hook (max 8 words).\n"
            "- Then 5 to 8 short lines, one thought per line, max 12 words each. "
            "Use a blank line to separate 2 or 3 small groups.\n"
            "- Last line: a quiet closing observation or question.\n"
            "- 50 to 80 words total. Plain text, no markdown, no quotes.\n"
            f"- It is the {time_of_day} post; don't mention the time of day."
        )

        parts.append(
            "Tone examples from the channel:\n"
            "\"📡 Silence is becoming a strategy.\n"
            "Governments pause instead of announce.\n"
            "Companies delay instead of deny.\"\n"
            "\"🔮 Ownership is becoming abstract.\n"
            "You don't own software. You subscribe.\n"
            "Access replaces possession.\""
        )

        if recent:
            parts.append(
                "Recent posts. Do not reuse their topics, hooks, openers or "
                "closing phrases:\n" + "\n".join(f"- {r}" for r in recent)
            )
        parts.append(
            "Avoid these overused moves: starting with \"Morning\", \"Evening\" "
            "or \"Cities\"; ending with \"What's changing is...\"; the words "
            "\"quietly\", \"quiet\", \"whisper\", \"texture\", "
            "\"landscape\", \"systemic\"."
        )

        parts.append(
            'Reply with JSON only: {"post": "<the post, with \\n line breaks>", '
            '"image_query": "<2-3 plain English words for a stock photo that '
            'fits the post, e.g. \'empty office\' or \'cash register\'>"}'
        )
        return system, "\n\n".join(parts)

    def _complete(self, provider: str, system: str, user: str) -> str:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        if provider == "groq":
            from groq import Groq
            client = Groq(api_key=GROQ_API_KEY)
            kwargs = dict(
                model=GROQ_MODEL,
                messages=messages,
                # gpt-oss models reason before answering; leave room for it
                max_completion_tokens=2048,
                reasoning_effort="medium",
                include_reasoning=False,
                temperature=0.9,
            )
            try:
                response = client.chat.completions.create(
                    response_format={"type": "json_object"}, **kwargs
                )
            except Exception as e:
                # Some models reject JSON mode; the reply parser copes with plain text
                logger.warning(f"JSON mode failed ({e}); retrying without it")
                response = client.chat.completions.create(**kwargs)
        else:
            from openai import OpenAI
            client = OpenAI(api_key=OPENAI_API_KEY)
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                max_tokens=500,
                response_format={"type": "json_object"},
                temperature=0.9,
            )
        return (response.choices[0].message.content or "").strip()

    @staticmethod
    def _parse_reply(raw: str) -> Tuple[str, Optional[str]]:
        """Read {"post", "image_query"}; accept plain text as a fallback."""
        try:
            match = re.search(r"\{.*\}", raw, re.S)
            data = json.loads(match.group(0) if match else raw)
            post = str(data.get("post", "")).strip()
            query = str(data.get("image_query", "")).strip() or None
            return post, query
        except Exception:
            return raw.strip(), None

    @staticmethod
    def _tidy(post: str) -> str:
        """Break any long paragraph into one sentence per line."""
        post = post.replace("\\n", "\n").strip().strip('"')
        out = []
        for line in post.split("\n"):
            line = line.strip()
            if len(line) > 110:
                out.extend(s.strip() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip())
            else:
                out.append(line)
        text = "\n".join(out)
        return re.sub(r"\n{3,}", "\n\n", text)

    # ---- memory of recent posts ---------------------------------------

    def _load_recent(self) -> List[str]:
        try:
            with open(RECENT_POSTS_FILE) as f:
                return json.load(f)[-RECENT_POSTS_KEEP:]
        except Exception:
            return []

    def _remember(self, post: str) -> None:
        first_lines = " / ".join(l for l in post.split("\n") if l.strip())[:160]
        recent = (self._load_recent() + [first_lines])[-RECENT_POSTS_KEEP:]
        try:
            with open(RECENT_POSTS_FILE, "w") as f:
                json.dump(recent, f, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"Could not save recent posts: {e}")

    def _generate_fallback_post(self, time_of_day: str) -> str:
        """Fallback posts if APIs fail - matches channel style"""
        fallback_posts = {
            "morning": [
                "📡 Data isn't neutral.\nAlgorithms aren't objective.\nYet we treat both like facts.\n\nInfrastructure shapes belief.\nBelief shapes what we build next.\n\nThe systems we use don't just deliver information—\nthey reshape how we think.\nEvery default is a choice.\nEvery algorithm is a philosophy.\n\nNotice which infrastructure you live inside.\nThen ask: who built this? Why this shape? What's invisible by design?",
                "🔇 Power used to announce itself loudly.\nNow it whispers through defaults.\n\nDefault settings.\nDefault recommendations.\nDefault privacy policies.\n\nThe future isn't about force—\nit's about what stays invisible.\nWhat never requires your attention.\nWhat you never even know you're choosing.\n\nThe strongest systems are the ones you don't notice you're inside.",
                "∞ Everything is becoming predictable.\nExcept prediction itself.\n\nThe more we optimize,\nthe fewer surprises remain.\nBut systems that can't surprise\nbecome systems we stop trusting.\n\nWe want prediction. We crave certainty.\nBut certainty without surprise is just control.\n\nWhat happens when everything is optimized\nand nothing shocks us anymore?",
            ],
            "evening": [
                "🔮 We talk about the future.\nBut we live in someone else's present.\n\nTheir infrastructure.\nTheir incentives.\nTheir rules.\nTheir bets on what matters.\n\nThe signal isn't technology—\nit's choice becoming invisible.\nPower isn't in what you can see.\nIt's in what's already decided before you arrive.\n\nNotice first. Understand the shape. Then ask: whose future is this building?",
                "🪫 Connection costs nothing now.\nExcept attention.\nExcept time.\nExcept knowing who's listening.\n\nFree has always had a price.\nThe price was just harder to see.\n\nNow the price is your data.\nNow it's your attention span.\nNow it's your belief in what's real.\n\nWe thought connection would set us free.\nInstead, it became the mechanism of capture.",
                "⚖️ Systems don't fail dramatically.\nThey fade.\n\nService gets slower.\nFeatures disappear.\nSupport stops responding.\nNotice the silence.\n\nIt's not a crash—\nit's a quiet withdrawal.\nA slow descent.\n\nAnd quiet is harder to protest.\nYou can't organize against something that whispers itself away.\nBut when the system fades, so does your trust in building the next one.",
            ]
        }
        
        posts = fallback_posts.get(time_of_day, fallback_posts["morning"])
        return random.choice(posts)
    
    def generate_image(self, post_text: str) -> Optional[str]:
        """
        Generate or fetch an image for the post
        
        Args:
            post_text: The post text to generate image for
            
        Returns:
            Path to the generated image
        """
        logger.info(f"generate_image called: USE_DALLE={USE_DALLE}, USE_UNSPLASH={USE_UNSPLASH}")
        if USE_DALLE and OPENAI_API_KEY:
            logger.info("Using DALL-E for image generation")
            return self._generate_with_dalle(post_text)
        elif USE_UNSPLASH:
            logger.info("Using Unsplash for image fetching")
            return self._fetch_from_unsplash(post_text)
        else:
            logger.info("Using simple image generation (fallback)")
            return self._create_simple_image(post_text)
    
    def _generate_with_dalle(self, post_text: str) -> Optional[str]:
        """Generate image using DALL-E"""
        try:
            from openai import OpenAI
            client = OpenAI(api_key=OPENAI_API_KEY)
            
            prompt = f"Create an eye-catching, professional image related to: {self.topic}. Make it vibrant and engaging for social media."
            
            response = client.images.generate(
                model="dall-e-3",
                prompt=prompt,
                size="1024x1024",
                quality="standard",
                n=1
            )
            
            image_url = response.data[0].url
            img_response = requests.get(image_url)
            img = Image.open(BytesIO(img_response.content))
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            image_path = os.path.join(IMAGES_DIR, f"dalle_{timestamp}.png")
            img.save(image_path)
            
            logger.info(f"DALL-E image generated: {image_path}")
            return image_path
            
        except Exception as e:
            logger.error(f"DALL-E error: {e}")
            return None
    
    def _fetch_from_unsplash(self, post_text: str) -> Optional[str]:
        """Fetch free images from Unsplash API"""
        try:
            keywords = self.last_image_query or "abstract technology"
            
            url = "https://api.unsplash.com/photos/random"
            params = {
                "query": keywords,
                "client_id": UNSPLASH_ACCESS_KEY if UNSPLASH_ACCESS_KEY else "demo",
                "w": 1024,
                "h": 1024
            }
            
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                image_url = data["urls"]["regular"]
                
                img_response = requests.get(image_url, timeout=10)
                img = Image.open(BytesIO(img_response.content))
                
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                image_path = os.path.join(IMAGES_DIR, f"unsplash_{timestamp}.png")
                img.save(image_path)
                
                logger.info(f"Unsplash image fetched: {image_path}")
                return image_path
            
        except Exception as e:
            logger.error(f"Unsplash error: {e}")
        
        return None
    
    def _create_simple_image(self, post_text: str) -> str:
        """Create a simple but attractive image with text"""
        try:
            logger.info("Creating simple image...")
            width, height = 1024, 1024
            img = Image.new("RGB", (width, height), color=(15, 23, 42))
            draw = ImageDraw.Draw(img)
            
            try:
                title_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 60)
                text_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 36)
            except:
                title_font = ImageFont.load_default()
                text_font = ImageFont.load_default()
            
            lines = post_text.split("\n")
            title = lines[0][:40] if lines else self.topic
            
            draw.rectangle([(50, 50), (974, 974)], outline=(100, 150, 255), width=5)
            draw.ellipse([(100, 100), (300, 300)], outline=(100, 150, 255), width=2)
            draw.ellipse([(724, 724), (924, 924)], outline=(100, 150, 255), width=2)
            
            draw.text((100, 200), title, fill=(100, 200, 255), font=title_font)
            draw.text((100, 400), f"📡 {self.topic}", fill=(200, 220, 255), font=text_font)
            draw.text((100, 700), "Signals", fill=(150, 255, 200), font=text_font)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            image_path = os.path.join(IMAGES_DIR, f"generated_{timestamp}.png")
            img.save(image_path)
            
            # Verify file was written
            if os.path.exists(image_path):
                file_size = os.path.getsize(image_path)
                logger.info(f"✅ Image created successfully: {image_path} ({file_size} bytes)")
                return image_path
            else:
                logger.error(f"❌ Image file not found after save: {image_path}")
                return None
            
        except Exception as e:
            logger.error(f"❌ Image creation error: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None


def get_content_generator() -> ContentGenerator:
    """Get or create content generator instance"""
    return ContentGenerator()
