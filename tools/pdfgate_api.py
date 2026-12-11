"""HTTP client and shared helpers for the PDFGate Dify tools.

Every request goes to the PDFGate API. A key that starts with ``test_`` is sent
to the sandbox (api-sandbox.pdfgate.com) and a key that starts with ``live_``
to production (api.pdfgate.com).
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Generator
from pathlib import PurePath
from typing import Any
from urllib.parse import quote

import requests

SANDBOX_URL = "https://api-sandbox.pdfgate.com"
LIVE_URL = "https://api.pdfgate.com"
USER_AGENT = "dify-plugin-pdfgate/1.0.0"

# Seconds. A render waits for the page to load, so it gets the longest limit.
GENERATE_TIMEOUT = 540
PROCESS_TIMEOUT = 180
REQUEST_TIMEOUT = 60

# A request refused with 429 (too many requests) is sent again after the wait
# the API asks for.
MAX_RATE_LIMIT_RETRIES = 2
MAX_RATE_LIMIT_WAIT = 30

# Lifetime of the download link returned with a stored document.
DOWNLOAD_LINK_SECONDS = 3600

PDF_TYPE = "application/pdf"
OUTPUT_FILE = "file"
OUTPUT_DOCUMENT = "document"

STORAGE_OFF_NOTE = (
    "The file was not kept, because file storage is turned off for this PDFGate account. "
    "Turn it on in the PDFGate dashboard under Settings > Storage to use document IDs."
)

_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_MARGIN_PATTERN = re.compile(r"^\d+(\.\d+)?(px|mm|cm|in)?$")


class PdfGateError(Exception):
    """An error shown to the Dify user."""

    def __init__(self, message: str, status: int | None = None, retry_after: float | None = None) -> None:
        self.message = message
        self.status = status
        self.retry_after = retry_after
        super().__init__(f"PDFGate API error {status}: {message}" if status else message)


def invalid(message: str) -> PdfGateError:
    return PdfGateError(message)


# ---------------------------------------------------------------------------
# Reading tool parameters
# ---------------------------------------------------------------------------


def text(parameters: dict[str, Any], name: str) -> str | None:
    """A trimmed string, or None when the parameter is missing or empty."""
    value = parameters.get(name)
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def required_text(parameters: dict[str, Any], name: str, label: str) -> str:
    value = text(parameters, name)
    if value is None:
        raise invalid(f"{label} is required.")
    return value


def flag(parameters: dict[str, Any], name: str, default: bool = False) -> bool:
    value = parameters.get(name)
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value).strip().lower() in {"true", "1", "yes", "on"}


def number(
    parameters: dict[str, Any],
    name: str,
    label: str,
    minimum: float | None = None,
    maximum: float | None = None,
    whole: bool = False,
) -> float | int | None:
    value = parameters.get(name)
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise invalid(f"{label} must be a number.") from None
    if result != result or result in (float("inf"), float("-inf")):
        raise invalid(f"{label} must be a number.")
    if whole and result != int(result):
        raise invalid(f"{label} must be a whole number.")
    if minimum is not None and result < minimum:
        raise invalid(f"{label} must be at least {minimum:g}.")
    if maximum is not None and result > maximum:
        raise invalid(f"{label} must be at most {maximum:g}.")
    return int(result) if result == int(result) else result


def choice(parameters: dict[str, Any], name: str, label: str, allowed: tuple[str, ...], default: str | None) -> str | None:
    value = text(parameters, name)
    if value is None:
        return default
    for option in allowed:
        if option.lower() == value.lower():
            return option
    raise invalid(f"{label} must be one of {', '.join(allowed)}.")


def json_value(parameters: dict[str, Any], name: str, label: str, kind: type) -> Any:
    """A JSON object or array given as text (or already parsed), or None."""
    value = parameters.get(name)
    if value is None or value == "":
        return None
    if isinstance(value, str):
        if not value.strip():
            return None
        try:
            value = json.loads(value)
        except ValueError:
            raise invalid(f"{label} must be valid JSON.") from None
    if not isinstance(value, kind):
        expected = "a JSON array" if kind is list else "a JSON object"
        raise invalid(f"{label} must be {expected}.")
    return value


def path_id(value: str, label: str) -> str:
    """An ID that is safe to place in a URL path."""
    if not _ID_PATTERN.match(value):
        raise invalid(f"{label} is not a valid ID.")
    return quote(value, safe="")


def margins(parameters: dict[str, Any], name: str = "margin") -> dict[str, str] | None:
    """Reads a margin like "20mm", "20mm 15mm" or "10mm 15mm 20mm 15mm" (top, right, bottom, left)."""
    value = text(parameters, name)
    if value is None:
        return None
    parts = value.replace(",", " ").split()
    if len(parts) not in (1, 2, 3, 4) or not all(_MARGIN_PATTERN.match(part) for part in parts):
        raise invalid(
            "The margin must be one to four sizes such as 20mm, 0.5in or 40px, separated by spaces "
            "(all sides, or top/bottom and left/right, or top, right, bottom and left)."
        )
    if len(parts) == 1:
        top = right = bottom = left = parts[0]
    elif len(parts) == 2:
        top = bottom = parts[0]
        right = left = parts[1]
    elif len(parts) == 3:
        top, right, bottom = parts
        left = right
    else:
        top, right, bottom, left = parts
    return {"top": top, "right": right, "bottom": bottom, "left": left}


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------


def file_bytes(file: Any, label: str) -> bytes:
    """Reads the content of a Dify file."""
    if file is None or isinstance(file, (str, bytes, dict, list)):
        raise invalid(f"{label} must be a file.")
    try:
        # Reading the content downloads the file from the Dify server.
        data = file.blob
    except AttributeError:
        raise invalid(f"{label} must be a file.") from None
    except Exception as exc:
        raise invalid(f"{label} could not be read from Dify: {exc}") from None
    if not data:
        raise invalid(f"{label} is empty.")
    return data


def file_name(file: Any, fallback: str) -> str:
    name = str(getattr(file, "filename", None) or "").strip()
    name = PurePath(name).name if name else fallback
    return re.sub(r'[\r\n"\\]', "_", name) or fallback


def pdf_name(name: str) -> str:
    return name if name.lower().endswith(".pdf") else f"{name}.pdf"


class PdfInput:
    """The PDF a processing tool works on: an uploaded file or a stored document."""

    def __init__(self, data: bytes | None, document_id: str | None, name: str) -> None:
        self.data = data
        self.document_id = document_id
        self.name = name

    def apply(self, fields: dict[str, Any], files: list[tuple]) -> None:
        if self.data is not None:
            files.append(("file", (self.name, self.data, PDF_TYPE)))
        else:
            fields["documentId"] = self.document_id


def pdf_input(parameters: dict[str, Any]) -> PdfInput:
    """Reads the "file" or "document_id" parameter. Exactly one must be given."""
    file = parameters.get("file")
    document_id = text(parameters, "document_id")
    if file is not None and document_id:
        raise invalid("Give either a PDF file or a document ID, not both.")
    if file is not None:
        data = file_bytes(file, "The PDF file")
        if not data.lstrip()[:5].startswith(b"%PDF-"):
            raise invalid("The file is not a PDF.")
        return PdfInput(data, None, pdf_name(file_name(file, "document.pdf")))
    if document_id:
        path_id(document_id, "The document ID")
        return PdfInput(None, document_id, f"{document_id}.pdf")
    raise invalid("A PDF file or a document ID is required.")


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


def api_key_from(credentials: dict[str, Any] | None) -> str:
    key = str((credentials or {}).get("api_key") or "").strip()
    if not key:
        raise invalid("The PDFGate API key is missing. Add it in the plugin credentials.")
    if not key.startswith(("test_", "live_")):
        raise invalid("The PDFGate API key must start with test_ (sandbox) or live_ (production).")
    return key


def base_url_for(api_key: str) -> str:
    return SANDBOX_URL if api_key.startswith("test_") else LIVE_URL


def _form_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return str(value)


def compact(values: dict[str, Any]) -> dict[str, Any]:
    """Drops None and empty string values."""
    return {key: value for key, value in values.items() if value is not None and value != ""}


class PdfGateClient:
    def __init__(
        self,
        api_key: str,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url_for(api_key)
        self.session = session or requests.Session()
        self.sleep = sleep or time.sleep

    def _error(self, response: requests.Response) -> PdfGateError:
        message = ""
        try:
            body = response.json()
        except ValueError:
            body = None
        if isinstance(body, dict):
            detail = body.get("message")
            if isinstance(detail, list):
                message = "; ".join(str(item) for item in detail)
            elif detail:
                message = str(detail)
            elif body.get("error"):
                message = str(body["error"])
        if not message:
            message = (response.text or "").strip()[:300] or response.reason or "No response body"
        retry_after = None
        try:
            retry_after = float(response.headers.get("Retry-After", ""))
        except ValueError:
            pass
        return PdfGateError(message.replace(self.api_key, "[redacted]"), response.status_code, retry_after)

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        fields: dict[str, Any] | None = None,
        files: list[tuple] | None = None,
        timeout: int = REQUEST_TIMEOUT,
    ) -> Any:
        """Sends one request. Returns the parsed JSON, or bytes for a file response."""
        headers = {"Authorization": f"Bearer {self.api_key}", "User-Agent": USER_AGENT}
        multipart = None
        if fields is not None or files is not None:
            # Text parts travel as (None, value) so the body is multipart even without a file.
            multipart = [(name, (None, _form_value(value))) for name, value in compact(fields or {}).items()]
            multipart.extend(files or [])
        for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
            try:
                response = self.session.request(
                    method,
                    self.base_url + path,
                    params=params,
                    json=json_body,
                    files=multipart,
                    headers=headers,
                    timeout=timeout,
                )
            except requests.Timeout:
                raise PdfGateError(f"The PDFGate request timed out after {timeout} seconds.") from None
            except requests.RequestException as exc:
                reason = str(exc).replace(self.api_key, "[redacted]")
                raise PdfGateError(f"The PDFGate request failed: {reason}") from None

            if response.status_code == 429 and attempt < MAX_RATE_LIMIT_RETRIES:
                error = self._error(response)
                self.sleep(min(error.retry_after or 2**attempt, MAX_RATE_LIMIT_WAIT))
                continue
            if not response.ok:
                raise self._error(response)
            if "application/json" in response.headers.get("Content-Type", ""):
                try:
                    return response.json()
                except ValueError:
                    raise PdfGateError("PDFGate returned a response that is not valid JSON.") from None
            return response.content
        raise PdfGateError("PDFGate refused the request too many times.", 429)  # pragma: no cover

    def get_file(self, document_id: str) -> bytes:
        data = self.request("GET", f"/file/{path_id(document_id, 'The document ID')}", timeout=PROCESS_TIMEOUT)
        if not isinstance(data, bytes):
            raise PdfGateError("PDFGate did not return a file for this document.")
        return data


def client_for(credentials: dict[str, Any] | None) -> PdfGateClient:
    return PdfGateClient(api_key_from(credentials))


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------


def output_mode(parameters: dict[str, Any]) -> str:
    return choice(parameters, "output", "The output", (OUTPUT_FILE, OUTPUT_DOCUMENT), OUTPUT_FILE)


def output_fields(mode: str) -> dict[str, Any]:
    """The request fields that make the API return a stored document instead of the file."""
    if mode == OUTPUT_DOCUMENT:
        return {"jsonResponse": True, "preSignedUrlExpiresIn": DOWNLOAD_LINK_SECONDS}
    return {}


def document_summary(document: dict[str, Any], action: str) -> str:
    """One paragraph that tells a person or a model what a stored document is."""
    parts = [f"{action} Document ID: {document.get('id')}."]
    if document.get("status") == "expired":
        parts.append(STORAGE_OFF_NOTE)
    else:
        if document.get("size") is not None:
            parts.append(f"Size: {document['size']} bytes.")
        if document.get("fileUrl"):
            parts.append(f"Download link, valid for one hour: {document['fileUrl']}")
    return " ".join(parts)


def document_variables(tool: Any, document: dict[str, Any] | None = None) -> Generator[Any, None, None]:
    """Yields the named outputs a workflow can pick. They are empty when the result is a file."""
    document = document or {}
    yield tool.create_variable_message("document_id", str(document.get("id") or ""))
    yield tool.create_variable_message("document_status", str(document.get("status") or ""))
    yield tool.create_variable_message("file_url", str(document.get("fileUrl") or ""))


def emit_pdf(tool: Any, result: Any, name: str, action: str) -> Generator[Any, None, None]:
    """Yields the messages for a PDF result: the file, or the stored document as JSON."""
    if isinstance(result, bytes):
        yield tool.create_blob_message(result, meta={"mime_type": PDF_TYPE, "filename": name})
        yield tool.create_text_message(f"{action} File: {name} ({len(result)} bytes).")
        yield from document_variables(tool)
        return
    if not isinstance(result, dict) or not result.get("id"):
        raise PdfGateError("PDFGate returned an unexpected response.")
    yield tool.create_json_message(result)
    yield tool.create_text_message(document_summary(result, action))
    yield from document_variables(tool, result)


def process_pdf(
    tool: Any,
    parameters: dict[str, Any],
    path: str,
    fields: dict[str, Any],
    action: str,
    extra_files: list[tuple] | None = None,
) -> Generator[Any, None, None]:
    """Runs a processing endpoint on the tool's PDF input and yields the result."""
    source = pdf_input(parameters)
    mode = output_mode(parameters)
    all_fields = {**fields, **output_fields(mode)}
    files: list[tuple] = []
    source.apply(all_fields, files)
    files.extend(extra_files or [])
    client = client_for(tool.runtime.credentials)
    result = client.request("POST", path, fields=all_fields, files=files, timeout=PROCESS_TIMEOUT)
    yield from emit_pdf(tool, result, source.name, action)


# ---------------------------------------------------------------------------
# Envelopes
# ---------------------------------------------------------------------------


def envelope_variables(tool: Any, envelope: dict[str, Any]) -> Generator[Any, None, None]:
    """Yields the named outputs a workflow can pick from an envelope result."""
    yield tool.create_variable_message("envelope_id", str(envelope.get("id") or ""))
    yield tool.create_variable_message("envelope_status", str(envelope.get("status") or ""))


def envelope_summary(envelope: dict[str, Any], lead: str) -> str:
    lines = [f"{lead} Envelope ID: {envelope.get('id')}. Status: {envelope.get('status')}."]
    if envelope.get("expiresAt"):
        lines.append(f"Expires at {envelope['expiresAt']}.")
    for document in envelope.get("documents") or []:
        line = f"Document {document.get('sourceDocumentId')}: {document.get('status')}."
        if document.get("signedDocumentId"):
            line += f" Signed document ID: {document['signedDocumentId']}."
        people = []
        for recipient in document.get("recipients") or []:
            entry = f"{recipient.get('email')} ({recipient.get('status')})"
            if recipient.get("signingLink"):
                entry += f" signing link {recipient['signingLink']}"
            people.append(entry)
        if people:
            line += " Recipients: " + ", ".join(people) + "."
        lines.append(line)
    return "\n".join(lines)
