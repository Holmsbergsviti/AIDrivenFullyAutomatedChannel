"""
Main Application - AI-Driven Automated Telegram Channel Poster
Runs 24/7 and posts at scheduled times (10:00 and 20:00 by default)
"""

import asyncio
import logging
import sys
from pathlib import Path
from threading import Thread
from flask import Flask
import os

app = Flask(__name__)

@app.route("/")
def home():
    return "Bot is running!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

# Start the web server in a separate thread
Thread(target=run_web, daemon=True).start()

# ...existing code to start your scheduler/bot...

# Create logs directory if it doesn't exist
logs_dir = Path('logs')
logs_dir.mkdir(exist_ok=True)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(logs_dir / 'bot.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

# httpx logs full request URLs, which include the Telegram bot token
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# Import scheduler
from scheduler import get_scheduler
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL_ID, OPENAI_API_KEY, USE_UNSPLASH, USE_DALLE, USE_GROQ, GROQ_API_KEY

logger.info(f"Configuration: USE_UNSPLASH={USE_UNSPLASH}, USE_DALLE={USE_DALLE}")


def validate_configuration():
    """Validate that all required configuration is set.

    Only the Telegram settings are required. A missing LLM key is a warning:
    the bot falls back to curated posts, so it must not stop the process.
    """
    errors = []

    if not TELEGRAM_BOT_TOKEN:
        errors.append("❌ TELEGRAM_BOT_TOKEN is not set")
    if not TELEGRAM_CHANNEL_ID:
        errors.append("❌ TELEGRAM_CHANNEL_ID is not set")

    if not ((USE_GROQ and GROQ_API_KEY) or OPENAI_API_KEY):
        logger.warning("⚠️  No LLM key set (GROQ_API_KEY with USE_GROQ=true, or OPENAI_API_KEY); posting curated fallback posts")

    if errors:
        logger.error("Configuration validation failed:")
        for error in errors:
            logger.error(error)
        logger.error("\nPlease set up your .env file with required values")
        return False

    logger.info("✅ Configuration validated successfully")
    return True


async def main():
    """Main application entry point"""
    logger.info("=" * 60)
    logger.info("🤖 AI-Driven Telegram Channel Automation")
    logger.info("=" * 60)
    
    # Validate configuration
    if not validate_configuration():
        sys.exit(1)
    
    # Initialize scheduler
    scheduler = get_scheduler()
    
    # Start scheduler (the health endpoint is already running, started at import)
    try:
        await scheduler.run_scheduler()
    except KeyboardInterrupt:
        logger.info("Shutdown signal received")
        scheduler.stop()
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Application terminated")
    except Exception as e:
        logger.error(f"Failed to start application: {e}")
        sys.exit(1)
