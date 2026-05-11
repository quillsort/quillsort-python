"""Errors raised by the client."""

from __future__ import annotations

from typing import Optional

import httpx


class APIError(Exception):
    """The API answered with an error.

    ``code`` is the API's machine-readable error code (``unauthorized``, ``not_found``,
    ``rate_limited`` and so on) and ``request_id`` is the value to quote to support.
    """

    def __init__(self, status: int, code: str, message: str, request_id: Optional[str] = None) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message
        self.request_id = request_id


class AuthenticationError(APIError):
    pass


class NotFoundError(APIError):
    pass


class RateLimitError(APIError):
    pass


_BY_STATUS = {401: AuthenticationError, 403: AuthenticationError, 404: NotFoundError, 429: RateLimitError}


def raise_for_error(response: httpx.Response) -> None:
    if response.status_code < 400:
        return
    try:
        err = response.json().get("error", {})
    except ValueError:
        err = {}
    cls = _BY_STATUS.get(response.status_code, APIError)
    raise cls(
        response.status_code,
        err.get("code", "http_error"),
        err.get("message", response.reason_phrase),
        err.get("request_id"),
    )
