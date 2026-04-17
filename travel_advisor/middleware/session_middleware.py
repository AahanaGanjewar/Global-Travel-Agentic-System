"""
travel_advisor/middleware/session_middleware.py

ADK session management middleware.

Provides:
- InMemorySessionService (development)
- Persistent session helpers (production-ready extension point)
- Session context initialization
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from google.adk.sessions import InMemorySessionService  # type: ignore[import]

from travel_advisor.schemas.travel_context import TravelContext, UserPreferences
from travel_advisor.utils.logger import logger

# Default session service (swap for DatabaseSessionService in production)
session_service = InMemorySessionService()

_APP_NAME = "global_travel_advisor"


def create_session(
    user_id: str | None = None,
    initial_preferences: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """
    Create a new ADK session and initialize TravelContext in state.

    Returns:
        Tuple of (session_id, user_id)
    """
    user_id = user_id or f"user_{uuid.uuid4().hex[:8]}"
    prefs = UserPreferences(**(initial_preferences or {}))
    ctx = TravelContext(
        session_id=str(uuid.uuid4()),
        created_at=datetime.utcnow(),
        preferences=prefs,
    )

    session = session_service.create_session(
        app_name=_APP_NAME,
        user_id=user_id,
        state={"travel_context": ctx.to_state_dict()},
    )
    logger.info(f"[Session] Created session {session.id} for user {user_id}")
    return session.id, user_id


def get_session(session_id: str, user_id: str):
    """Retrieve an existing session."""
    return session_service.get_session(
        app_name=_APP_NAME,
        user_id=user_id,
        session_id=session_id,
    )


def get_travel_context_from_session(session_id: str, user_id: str) -> TravelContext:
    """Load TravelContext from a session's state dict."""
    session = get_session(session_id, user_id)
    if session is None:
        raise ValueError(f"Session {session_id} not found for user {user_id}")
    raw = session.state.get("travel_context", {})
    return TravelContext.from_state_dict(raw)
