"""
main.py — Entry point for the Global Traveler Advisor & Planner

Run modes:
  1. ADK Dev UI:   uv run adk web
  2. Terminal CLI: uv run python main.py
  3. API Server:   uv run adk api_server

The `root_agent` exported here is automatically discovered by `adk web` and `adk api_server`.
"""

import asyncio
import os
import sys

from dotenv import load_dotenv
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.rule import Rule

load_dotenv()

from travel_advisor.agents.orchestrator import root_agent  # noqa: E402  (after dotenv load)
from travel_advisor.middleware.session_middleware import (  # noqa: E402
    create_session,
    session_service,
)
from travel_advisor.utils.logger import logger  # noqa: E402

console = Console()

# ─────────────────────────────────────────────
# ADK web / api_server entry point
# (The variable MUST be named `root_agent` for ADK discovery)
# ─────────────────────────────────────────────
__all__ = ["root_agent"]


async def _run_cli() -> None:
    """Interactive terminal CLI for development and demo purposes."""
    from google.adk.runners import Runner  # type: ignore[import]
    from google.genai.types import Content, Part  # type: ignore[import]

    console.print(
        Panel.fit(
            "[bold cyan]🌏 Global Traveler Advisor & Planner[/bold cyan]\n"
            "[dim]Powered by Google ADK + Gemini[/dim]",
            border_style="cyan",
        )
    )
    console.print()
    console.print("[bold]Example:[/bold] Plan a 5-day luxury trip to Tokyo in November for a vegan")
    console.print("[dim]Type 'exit' to quit[/dim]")
    console.print(Rule(style="dim"))

    # Create session
    session_id, user_id = create_session()

    runner = Runner(
        agent=root_agent,
        app_name="global_travel_advisor",
        session_service=session_service,
    )

    while True:
        console.print()
        user_input = Prompt.ask("[bold green]You[/bold green]")
        if user_input.strip().lower() in ("exit", "quit", "q"):
            console.print("[dim]Goodbye! Safe travels! ✈️[/dim]")
            break

        console.print(Rule(style="dim cyan"))
        console.print("[dim cyan]🤖 Orchestrating...[/dim cyan]")
        console.print()

        message = Content(role="user", parts=[Part(text=user_input)])
        full_response = ""

        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=message,
        ):
            if event.is_final_response() and event.content:
                for part in event.content.parts:
                    if part.text:
                        full_response += part.text

        if full_response:
            console.print(Markdown(full_response))
        else:
            console.print("[yellow]No response received from the orchestrator.[/yellow]")

        console.print(Rule(style="dim"))


def main() -> None:
    """Synchronous entry-point wrapper."""
    try:
        asyncio.run(_run_cli())
    except KeyboardInterrupt:
        console.print("\n[dim]Interrupted. Safe travels! ✈️[/dim]")
        sys.exit(0)


if __name__ == "__main__":
    # Validate API key is set
    if not os.environ.get("GOOGLE_API_KEY"):
        logger.warning(
            "GOOGLE_API_KEY is not set. Copy .env.example to .env and add your key.\n"
            "Running in mock/demo mode."
        )
    main()
