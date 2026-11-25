"""HTTP client for the Quillsort API (v2)."""

from __future__ import annotations

import os
import time
from typing import Any, Iterator, Optional

import httpx

from ._version import __version__
from .errors import APIError, raise_for_error
from .pagination import iterate_pages

DEFAULT_BASE_URL = "https://api.quillsort.com/v2"
MAX_RETRY_AFTER = 120.0


class Client:
    """A client bound to one API key (and so to one firm).

    >>> qs = Client()  # reads QUILLSORT_API_KEY
    >>> qs.me()["firm"]["name"]
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        max_retries: int = 3,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        api_key = api_key or os.environ.get("QUILLSORT_API_KEY")
        if not api_key:
            raise ValueError("Pass api_key or set QUILLSORT_API_KEY.")
        self.base_url = (base_url or os.environ.get("QUILLSORT_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.max_retries = max_retries
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {api_key}",
                "User-Agent": f"quillsort-python/{__version__}",
                "Accept": "application/json",
            },
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- transport ---------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        attempt = 0
        while True:
            response = self._http.request(method, path, **kwargs)
            if response.status_code == 429 and attempt < self.max_retries:
                attempt += 1
                time.sleep(_retry_after(response, attempt))
                continue
            raise_for_error(response)
            return response.json()

    def _get(self, path: str, **params: Any) -> Any:
        return self._request("GET", path, params={k: v for k, v in params.items() if v is not None})

    # -- key and firm ------------------------------------------------------

    def me(self) -> dict:
        """The key in use and the firm it belongs to."""
        return self._get("/me")

    def firm(self, firm_id: str) -> dict:
        return self._get(f"/firms/{firm_id}")

    # -- matters -----------------------------------------------------------

    def matters(self, *, limit: int = 25) -> Iterator[dict]:
        """Every matter, newest first. Pages are fetched as you iterate."""
        return iterate_pages(lambda cursor: self._get("/matters", limit=limit, cursor=cursor))

    def matter(self, matter_id: int) -> dict:
        return self._get(f"/matters/{matter_id}")

    def custodians(self, matter_id: int) -> list:
        return self._get(f"/matters/{matter_id}/custodians")["data"]

    def productions(self, matter_id: int) -> list:
        return self._get(f"/matters/{matter_id}/productions")["data"]

    def holds(self, matter_id: int) -> list:
        return self._get(f"/matters/{matter_id}/holds")["data"]

    def privilege_log(self, matter_id: int, *, limit: int = 50) -> Iterator[dict]:
        return iterate_pages(lambda cursor: self._get(f"/matters/{matter_id}/privilege-log", limit=limit, cursor=cursor))

    # -- documents ---------------------------------------------------------

    def documents(self, matter_id: int, *, limit: int = 50) -> Iterator[dict]:
        return iterate_pages(lambda cursor: self._get(f"/matters/{matter_id}/documents", limit=limit, cursor=cursor))

    def document(self, document_id: int) -> dict:
        return self._get(f"/documents/{document_id}")

    def document_text(self, document_id: int) -> str:
        """Extracted text, or an empty string when the document has none."""
        return self._get(f"/documents/{document_id}/text").get("text") or ""

    def search(self, matter_id: int, query: str, *, limit: int = 25) -> Iterator[dict]:
        """Boolean search within one matter, for example ``(delay* OR late) AND shipment*``."""
        body = {"query": query, "limit": limit}
        return iterate_pages(
            lambda cursor: self._request(
                "POST",
                f"/matters/{matter_id}/search",
                json=body,
                params={"cursor": cursor} if cursor else None,
            )
        )

    # -- exports and jobs --------------------------------------------------

    def create_export(
        self,
        matter_id: int,
        *,
        format: str = "production",
        include: Optional[list] = None,
        slip_sheet_template: Optional[str] = None,
    ) -> dict:
        """Start an export. Returns the job; poll it with :meth:`job` or :meth:`wait`."""
        body: dict = {"format": format}
        if include:
            body["include"] = list(include)
        if slip_sheet_template is not None:
            body["slip_sheet_template"] = slip_sheet_template
        return self._request("POST", f"/matters/{matter_id}/exports", json=body)

    def job(self, job_id: str) -> dict:
        return self._get(f"/jobs/{job_id}")

    def wait(self, job_id: str, *, interval: float = 15.0, timeout: float = 3600.0) -> dict:
        """Poll a job until it completes or fails. Polling faster than every few seconds is rate limited."""
        deadline = time.monotonic() + timeout
        while True:
            job = self.job(job_id)
            if job["status"] in ("completed", "failed"):
                return job
            if time.monotonic() >= deadline:
                raise TimeoutError(f"job {job_id} still {job['status']} after {timeout:.0f}s")
            time.sleep(max(interval, 5.0))

    # -- collections and imports (beta) ------------------------------------

    def collect(self, matter_id: int, source_url: str, *, custodian: Optional[str] = None) -> dict:
        """Collect from a shared link (file, folder or archive) into a matter."""
        body = {"source_url": source_url}
        if custodian:
            body["custodian"] = custodian
        return self._request("POST", f"/matters/{matter_id}/collections", json=body)

    def import_load_file(self, matter_id: int, xml: bytes) -> dict:
        """Import an EDRM XML 1.2 load file."""
        return self._request(
            "POST",
            f"/matters/{matter_id}/imports",
            content=xml,
            headers={"Content-Type": "application/xml"},
        )


def _retry_after(response: httpx.Response, attempt: int) -> float:
    try:
        seconds = float(response.headers.get("Retry-After", ""))
    except ValueError:
        seconds = 2.0 ** attempt
    return min(max(seconds, 0.0), MAX_RETRY_AFTER)


__all__ = ["Client", "APIError", "DEFAULT_BASE_URL"]
