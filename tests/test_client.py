import json

import httpx
import pytest

import quillsort
from quillsort import Client, NotFoundError
from quillsort import RateLimitError


def make_client(handler, **kwargs):
    return Client("qs_live_testkey", transport=httpx.MockTransport(handler), **kwargs)


def test_requires_a_key(monkeypatch):
    monkeypatch.delenv("QUILLSORT_API_KEY", raising=False)
    with pytest.raises(ValueError):
        Client()


def test_sends_bearer_key_and_user_agent():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["Authorization"]
        seen["ua"] = request.headers["User-Agent"]
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"key": {"type": "live"}, "firm": {"name": "Example LLP"}})

    me = make_client(handler).me()
    assert me["firm"]["name"] == "Example LLP"
    assert seen["auth"] == "Bearer qs_live_testkey"
    assert seen["ua"] == f"quillsort-python/{quillsort.__version__}"
    assert seen["url"] == "https://api.quillsort.com/v2/me"


def test_follows_cursors_until_has_more_is_false():
    pages = {
        None: {"data": [{"id": 3}, {"id": 2}], "total": 3, "has_more": True, "next_cursor": "c1"},
        "c1": {"data": [{"id": 1}], "total": 3, "has_more": False, "next_cursor": None},
    }

    def handler(request):
        return httpx.Response(200, json=pages[request.url.params.get("cursor")])

    assert [m["id"] for m in make_client(handler).matters(limit=2)] == [3, 2, 1]


def test_errors_carry_code_and_request_id():
    def handler(request):
        return httpx.Response(404, json={"error": {"code": "not_found", "message": "Matter not found.", "request_id": "r1"}})

    with pytest.raises(NotFoundError) as e:
        make_client(handler).matter(1)
    assert e.value.code == "not_found"
    assert e.value.request_id == "r1"


def test_search_posts_the_query_and_pages_by_cursor():
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path, json.loads(request.content), request.url.params.get("cursor")))
        if len(calls) == 1:
            return httpx.Response(200, json={"data": [{"id": 9}], "has_more": True, "next_cursor": "n"})
        return httpx.Response(200, json={"data": [{"id": 8}], "has_more": False})

    hits = list(make_client(handler).search(12, "late AND shipment*", limit=1))
    assert [h["id"] for h in hits] == [9, 8]
    assert calls[0] == ("POST", "/v2/matters/12/search", {"query": "late AND shipment*", "limit": 1}, None)
    assert calls[1][3] == "n"


def test_retries_429_after_retry_after(monkeypatch):
    slept = []
    monkeypatch.setattr("quillsort.client.time.sleep", slept.append)
    responses = iter([
        httpx.Response(429, headers={"Retry-After": "7"}, json={"error": {"code": "rate_limited", "message": "slow down"}}),
        httpx.Response(200, json={"id": 1}),
    ])
    assert make_client(lambda r: next(responses)).matter(1) == {"id": 1}
    assert slept == [7.0]


def test_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setattr("quillsort.client.time.sleep", lambda s: None)

    def handler(request):
        return httpx.Response(429, headers={"Retry-After": "1"}, json={"error": {"code": "rate_limited", "message": "x"}})

    with pytest.raises(RateLimitError):
        make_client(handler, max_retries=2).matter(1)


def test_wait_polls_until_the_job_completes(monkeypatch):
    monkeypatch.setattr("quillsort.client.time.sleep", lambda s: None)
    states = iter(["queued", "processing", "completed"])

    def handler(request):
        return httpx.Response(200, json={"id": "job_x", "status": next(states)})

    assert make_client(handler).wait("job_x")["status"] == "completed"


def test_import_sends_the_load_file_as_xml():
    seen = {}

    def handler(request):
        seen["type"] = request.headers["Content-Type"]
        seen["body"] = request.content
        return httpx.Response(202, json={"job_id": "job_y", "type": "import", "status": "queued"})

    job = make_client(handler).import_load_file(4, b"<Root/>")
    assert job["job_id"] == "job_y"
    assert seen == {"type": "application/xml", "body": b"<Root/>"}
