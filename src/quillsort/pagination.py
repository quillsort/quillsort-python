"""Cursor pagination: lists return ``data``, ``has_more`` and ``next_cursor``."""

from __future__ import annotations

from typing import Callable, Iterator, Optional


def iterate_pages(fetch: Callable[[Optional[str]], dict]) -> Iterator[dict]:
    """Yield every item, fetching the next page only when the current one is used up.

    Cursors expire; if a long loop gets ``invalid_cursor``, start again without one.
    """
    cursor: Optional[str] = None
    while True:
        page = fetch(cursor)
        yield from page.get("data", [])
        cursor = page.get("next_cursor")
        if not page.get("has_more") or not cursor:
            return
