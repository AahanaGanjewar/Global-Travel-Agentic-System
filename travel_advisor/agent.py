"""
travel_advisor/agent.py

ADK entry point — re-exports root_agent so the ADK web server can discover it.

ADK searches for root_agent in exactly these locations (in order):
  1. travel_advisor.agent.root_agent       ← this file satisfies it
  2. travel_advisor.root_agent
  3. travel_advisor/root_agent.yaml

The actual agent definition lives in travel_advisor/agents/orchestrator.py.
This file is intentionally thin — just a re-export.
"""

from travel_advisor.agents.orchestrator import root_agent  # noqa: F401

__all__ = ["root_agent"]
