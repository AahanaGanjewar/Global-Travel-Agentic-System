"""
travel_advisor/utils/logger.py

Structured logger using loguru — imported by all agents and tools.
"""

import sys
from loguru import logger
from travel_advisor.config.settings import settings

# Remove default handler
logger.remove()

# Add a pretty console handler
logger.add(
    sys.stderr,
    level=settings.log_level.upper(),
    format=(
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> — "
        "<level>{message}</level>"
    ),
    colorize=True,
)

# Optional: file sink for production
logger.add(
    "logs/travel_advisor.log",
    rotation="10 MB",
    retention="7 days",
    level="DEBUG",
    serialize=True,   # JSON lines for log aggregation
)

__all__ = ["logger"]
