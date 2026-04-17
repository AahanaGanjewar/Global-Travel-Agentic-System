"""
travel_advisor/utils/async_helpers.py

Thread-safe coroutine runner for calling async code from synchronous tool
functions invoked inside a running event loop (ADK web server / FastAPI).

Problem
-------
ADK runs agents inside an asyncio event loop (uvicorn/FastAPI). When a
synchronous tool function calls `asyncio.get_event_loop().run_until_complete()`
it raises:

    RuntimeError: This event loop is already running.

Solution
--------
`run_async()` spins up a *fresh* event loop in a dedicated ThreadPoolExecutor
worker thread, completely isolated from the running loop. The result is
returned synchronously to the caller, with no deadlocks or re-entrancy issues.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
from typing import Any, Coroutine, TypeVar

T = TypeVar("T")


def run_async(coro: Coroutine[Any, Any, T]) -> T:
    """
    Run an async coroutine safely from synchronous code, even when called
    from inside a running asyncio event loop (e.g. ADK / uvicorn).

    Uses a single-worker ThreadPoolExecutor so that each call gets its own
    clean event loop and never interferes with the caller's loop.

    Args:
        coro: An awaitable coroutine object.

    Returns:
        The coroutine's return value.

    Raises:
        Any exception raised by the coroutine.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(asyncio.run, coro)
        return future.result()
