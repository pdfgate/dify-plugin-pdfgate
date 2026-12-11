"""The named outputs a Dify workflow can pick from a PDFGate node, such as document_id or envelope_id."""

import pytest
import yaml

from tests.conftest import DOC_ID, ENVELOPE_ID, PDF, ROOT, SANDBOX, FakeFile, document, envelope, run_tool
from tools.compress_pdf import CompressPdfTool
from tools.create_envelope import CreateEnvelopeTool
from tools.create_recipient import CreateRecipientTool
from tools.download_signed_documents import DownloadSignedDocumentsTool
from tools.extract_form_data import ExtractFormDataTool
from tools.generate_pdf import GeneratePdfTool
from tools.get_document import GetDocumentTool
from tools.get_envelope import GetEnvelopeTool
from tools.send_envelope import SendEnvelopeTool
from tools.void_envelope import VoidEnvelopeTool

RESERVED = {"text", "json", "files"}


def variables(messages):
    return {m.message.variable_name: m.message.variable_value for m in messages if m.type.value == "variable"}


def declared(tool_name):
    data = yaml.safe_load((ROOT / "tools" / f"{tool_name}.yaml").read_text())
    return data["output_schema"]["properties"]


def test_a_stored_document_gives_its_id_status_and_link(api):
    api.json(document())
    messages = run_tool(GeneratePdfTool, {"html": "<p>x</p>", "output": "document"})
    assert variables(messages) == {
        "document_id": DOC_ID,
        "document_status": "completed",
        "file_url": f"{SANDBOX}/file/open/token",
    }


def test_a_file_result_leaves_the_document_outputs_empty(api):
    api.pdf()
    messages = run_tool(CompressPdfTool, {"file": FakeFile()})
    assert variables(messages) == {"document_id": "", "document_status": "", "file_url": ""}


def test_get_document_gives_the_same_outputs(api):
    api.json(document(status="expired", fileUrl=None))
    messages = run_tool(GetDocumentTool, {"document_id": DOC_ID})
    assert variables(messages) == {"document_id": DOC_ID, "document_status": "expired", "file_url": ""}


@pytest.mark.parametrize(
    ("tool", "params", "status"),
    [
        (GetEnvelopeTool, {"envelope_id": ENVELOPE_ID}, "in_progress"),
        (SendEnvelopeTool, {"envelope_id": ENVELOPE_ID}, "in_progress"),
        (VoidEnvelopeTool, {"envelope_id": ENVELOPE_ID}, "voided"),
    ],
)
def test_envelope_tools_give_the_envelope_id_and_status(api, tool, params, status):
    api.json(envelope(status))
    assert variables(run_tool(tool, params)) == {"envelope_id": ENVELOPE_ID, "envelope_status": status}


def test_create_envelope_gives_the_status_after_sending(api):
    api.json(envelope("created"), 201).json(envelope("in_progress"))
    messages = run_tool(
        CreateEnvelopeTool,
        {"document_id": DOC_ID, "requester_name": "Acme Ltd", "signer_email": "ana@example.com", "signer_name": "Ana"},
    )
    assert variables(messages) == {"envelope_id": ENVELOPE_ID, "envelope_status": "in_progress"}


def test_download_signed_documents_gives_the_envelope_outputs(api):
    api.json(envelope("completed", status="completed", signedDocumentId="aaa111")).pdf(PDF)
    messages = run_tool(DownloadSignedDocumentsTool, {"envelope_id": ENVELOPE_ID})
    assert variables(messages) == {"envelope_id": ENVELOPE_ID, "envelope_status": "completed"}


def test_create_recipient_gives_the_recipient_id(api):
    api.json({"id": "6750a1b2c3d4e5f6000000aa", "email": "ana@example.com"}, 201)
    messages = run_tool(CreateRecipientTool, {"email": "ana@example.com"})
    assert variables(messages) == {"recipient_id": "6750a1b2c3d4e5f6000000aa"}


def test_extract_form_data_gives_the_values_as_an_object(api):
    values = {"full_name": "Ana Ruiz", "agree": True}
    api.json(values)
    messages = run_tool(ExtractFormDataTool, {"file": FakeFile()})
    assert variables(messages) == {"form_data": values}


@pytest.mark.parametrize(
    ("tool_name", "names"),
    [
        *[
            (name, {"document_id", "document_status", "file_url"})
            for name in (
                "generate_pdf",
                "compress_pdf",
                "watermark_pdf",
                "protect_pdf",
                "flatten_pdf",
                "add_form_fields",
                "get_document",
            )
        ],
        *[
            (name, {"envelope_id", "envelope_status"})
            for name in (
                "create_envelope",
                "send_envelope",
                "get_envelope",
                "void_envelope",
                "download_signed_documents",
            )
        ],
        ("create_recipient", {"recipient_id"}),
        ("extract_form_data", {"form_data"}),
    ],
)
def test_every_tool_declares_the_outputs_it_gives(tool_name, names):
    properties = declared(tool_name)
    assert set(properties) == names
    assert not set(properties) & RESERVED
    assert all(prop.get("type") and prop.get("description") for prop in properties.values())
