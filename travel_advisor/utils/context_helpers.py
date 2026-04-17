"""
travel_advisor/utils/context_helpers.py

Helpers for reading and writing TravelContext from/to ADK session state.

ADK stores session state as a plain dict under tool_context.state.
These helpers abstract the serialization so agents never touch raw dicts.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from travel_advisor.schemas.travel_context import TravelContext

if TYPE_CHECKING:
    from google.adk.tools import ToolContext  # type: ignore[import]

_CTX_KEY = "travel_context"


def load_context(tool_context: "ToolContext") -> TravelContext:
    """Load TravelContext from session state, creating a fresh one if absent."""
    raw = tool_context.state.get(_CTX_KEY)
    if raw is None:
        return TravelContext()
    return TravelContext.from_state_dict(raw)


def save_context(tool_context: "ToolContext", ctx: TravelContext) -> None:
    """Persist TravelContext back into session state."""
    tool_context.state[_CTX_KEY] = ctx.to_state_dict()


def get_arrival_city(tool_context: "ToolContext") -> str:
    """Convenience: return arrival city (set by Flight Agent) or destination."""
    ctx = load_context(tool_context)
    return ctx.preferences.arrival_city or ctx.preferences.destination_city
