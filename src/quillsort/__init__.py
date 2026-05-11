"""Python client for the Quillsort API."""

from ._version import __version__
from .client import DEFAULT_BASE_URL, Client
from .errors import APIError, AuthenticationError, NotFoundError, RateLimitError

__all__ = [
    "Client",
    "DEFAULT_BASE_URL",
    "APIError",
    "AuthenticationError",
    "NotFoundError",
    "RateLimitError",
    "__version__",
]
