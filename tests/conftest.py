import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import pdfgate_api  # noqa: E402

SANDBOX = "https://api-sandbox.pdfgate.com"
LIVE = "https://api.pdfgate.com"
API_KEY = "test_0123456789abcdef"
PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
DOC_ID = "6750a1b2c3d4e5f601234567"
ENVELOPE_ID = "6750a1b2c3d4e5f6089abcde"


class FakeResponse:
    def __init__(self, status=200, body=None, content_type="application/json", headers=None):
        self.status_code = status
        self.ok = 200 <= status < 300
        self.reason = "reason"
        self.headers = {"Content-Type": content_type, **(headers or {})}
        if isinstance(body, bytes):
            self.content = body
        elif body is None:
            self.content = b""
        else:
            self.content = json.dumps(body).encode()
        self.text = self.content.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.content)


class FakeApi:
    """Stands in for requests.Session: records every request and answers from a queue."""

    def __init__(self):
        self.calls = []
        self.queue = []
        self.waits = []

    # queueing answers
    def json(self, body, status=200, headers=None):
        self.queue.append(FakeResponse(status, body, headers=headers))
        return self

    def pdf(self, data=PDF):
        self.queue.append(FakeResponse(200, data, content_type="application/pdf"))
        return self

    def error(self, status, message, headers=None):
        return self.json({"statusCode": status, "message": message}, status, headers)

    def fail(self, exception):
        self.queue.append(exception)
        return self

    # the requests.Session interface the client uses
    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        if not self.queue:
            raise AssertionError(f"Unexpected request {method} {url}")
        answer = self.queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    # reading what was sent
    @property
    def last(self):
        return self.calls[-1]

    def form(self, index=-1):
        """The text parts of a multipart request, as a dict."""
        return {name: part[1] for name, part in self.calls[index]["files"] if part[0] is None}

    def uploads(self, index=-1):
        """The file parts of a multipart request, as {field: (filename, data, content type)}."""
        return {name: part for name, part in self.calls[index]["files"] if part[0] is not None}


@pytest.fixture
def api(monkeypatch):
    fake = FakeApi()
    monkeypatch.setattr(pdfgate_api.requests, "Session", lambda: fake)
    monkeypatch.setattr(pdfgate_api.time, "sleep", fake.waits.append)
    yield fake
    assert not fake.queue, "Some queued answers were never requested"


class FakeFile:
    """Duck-typed stand-in for dify_plugin.file.file.File."""

    def __init__(self, blob=PDF, filename="contract.pdf", mime_type="application/pdf"):
        self._blob = blob
        self.filename = filename
        self.mime_type = mime_type

    @property
    def blob(self):
        if isinstance(self._blob, Exception):
            raise self._blob
        return self._blob


def run_tool(tool_cls, params, credentials=None):
    """Builds a Dify tool with credentials and collects every message it yields."""
    tool = tool_cls.from_credentials(credentials or {"api_key": API_KEY})
    return list(tool._invoke(params))


def json_messages(messages):
    return [m.message.json_object for m in messages if m.type.value == "json"]


def text_messages(messages):
    return [m.message.text for m in messages if m.type.value == "text"]


def blob_messages(messages):
    return [m for m in messages if m.type.value == "blob"]


def document(**overrides):
    data = {
        "id": DOC_ID,
        "status": "completed",
        "type": "from_html",
        "size": 1234,
        "fileUrl": f"{SANDBOX}/file/open/token",
        "createdAt": "2026-12-09T10:00:00.000Z",
    }
    data.update(overrides)
    return data


def envelope(envelope_status="created", /, **document_overrides):
    doc = {
        "sourceDocumentId": DOC_ID,
        "status": "pending",
        "recipients": [
            {
                "email": "ana@example.com",
                "embedded": False,
                "autoSign": False,
                "sendSignedCopy": True,
                "status": "pending",
                "fields": [{"name": "client_signature", "type": "signature"}],
            }
        ],
    }
    doc.update(document_overrides)
    return {"id": ENVELOPE_ID, "status": envelope_status, "documents": [doc], "createdAt": "2026-12-09T10:00:00.000Z"}

