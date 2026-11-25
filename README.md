# quillsort-python

Python client for the [Quillsort API](https://docs.quillsort.com/) (v2).

```bash
pip install "git+https://github.com/quillsort/quillsort-python"
```

## Usage

Keys are created by a firm administrator under **Settings → API keys** and are bound to one firm.

```python
from quillsort import Client

qs = Client()  # reads QUILLSORT_API_KEY

print(qs.me()["firm"]["name"])

for matter in qs.matters():
    print(matter["number"], matter["caption"])

for hit in qs.search(10482, "(delay* OR late) AND shipment*"):
    print(hit["control_number"], hit["title"])
```

### Exports

```python
job = qs.create_export(10482, format="production", include=["natives", "text", "loadfiles"])
job = qs.wait(job["job_id"])
for part in job["result"]["parts"]:
    print(part["file_name"], part["url"])
```

Transfer links expire; download them soon after the job completes.

### Collections and imports (beta)

```python
qs.collect(10482, "https://files.example.com/s/q3c9", custodian="J. Doe")

with open("VOL001.xml", "rb") as f:
    qs.import_load_file(10482, f.read())
```

## Errors and rate limits

Errors raise `quillsort.APIError` (or `AuthenticationError`, `NotFoundError`, `RateLimitError`) with the
API's `code`, `message` and `request_id`. Quote the request ID when you contact support.

A `429` is retried up to `max_retries` times (default 3), waiting for the time in `Retry-After`.

## Configuration

| Setting | Argument | Environment |
|---|---|---|
| API key | `api_key` | `QUILLSORT_API_KEY` |
| Base URL | `base_url` | `QUILLSORT_BASE_URL` (default `https://api.quillsort.com/v2`) |
| Timeout | `timeout` | |

API v1 is deprecated and not supported by this client.

## License

MIT
