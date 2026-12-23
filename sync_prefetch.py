"""⚡ Start slow, independent Notion reads early and in parallel; collect them later.

The sync that runs after the page is drawn (new task rows, journal days, the Admin queue) used to make its Notion
reads one after another while the loading cover stayed up. Each read is now started in its own thread at the top of
the run, so they overlap with each other and with drawing the page. `take` gives back exactly what calling the reader
inline would have (its result, or its exception), and falls back to calling it inline when nothing was started.

No Streamlit imports: testable on its own.
"""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable

_POOL: ThreadPoolExecutor | None = None


def pool() -> ThreadPoolExecutor:
    """One small pool per process (a few sessions' worth of reads at once)."""
    global _POOL
    if _POOL is None:
        _POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="dod-prefetch")
    return _POOL


class Prefetch:
    def __init__(self, executor: ThreadPoolExecutor | None = None):
        self._ex = executor or pool()
        self._futs: dict[str, Future] = {}

    def start(self, name: str, fn: Callable, *args: Any) -> None:
        self._futs[name] = self._ex.submit(fn, *args)

    def started(self, name: str) -> bool:
        return name in self._futs

    def take(self, name: str, fn: Callable | None = None, *args: Any, timeout: float | None = 180):
        """The prefetched result (re-raising its error, like an inline call would), else fn(*args) inline."""
        fut = self._futs.pop(name, None)
        if fut is not None:
            return fut.result(timeout=timeout)
        return fn(*args) if fn is not None else None
