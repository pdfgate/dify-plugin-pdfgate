import json

import pytest

from tests.conftest import (
    DOC_ID,
    ENVELOPE_ID,
    PDF,
    SANDBOX,
    blob_messages,
    envelope,
    json_messages,
    run_tool,
    text_messages,
)
from tools.create_envelope import CreateEnvelopeTool
from tools.create_recipient import CreateRecipientTool
from tools.download_signed_documents import DownloadSignedDocumentsTool
from tools.get_envelope import GetEnvelopeTool
from tools.pdfgate_api import PdfGateError
from tools.send_envelope import SendEnvelopeTool
from tools.void_envelope import VoidEnvelopeTool

ONE_SIGNER = {
    "document_id": DOC_ID,
    "requester_name": "Acme Ltd",
    "signer_email": "ana@example.com",
    "signer_name": "Ana Ruiz",
}

# ----------------------------------------------------------- create envelope


def test_one_signer_is_created_and_sent(api):
    api.json(envelope("created"), 201).json(envelope("in_progress", status="sent_for_signing"))
    messages = run_tool(CreateEnvelopeTool, {**ONE_SIGNER, "document_name": "Service Agreement", "expires_in_days": 14})

    create, send = api.calls
    assert create["method"] == "POST" and create["url"] == f"{SANDBOX}/envelope"
    assert create["json"] == {
        "requesterName": "Acme Ltd",
        "documents": [
            {
                "sourceDocumentId": DOC_ID,
                "name": "Service Agreement",
                "recipients": [{"email": "ana@example.com", "name": "Ana Ruiz"}],
            }
        ],
        "expiresInDays": 14,
    }
    assert send["method"] == "POST" and send["url"] == f"{SANDBOX}/envelope/{ENVELOPE_ID}/send"
    assert json_messages(messages)[0]["status"] == "in_progress"
    summary = text_messages(messages)[0]
    assert "created and sent" in summary and ENVELOPE_ID in summary and "ana@example.com (pending)" in summary


def test_send_can_be_turned_off(api):
    api.json(envelope("created"), 201)
    messages = run_tool(CreateEnvelopeTool, {**ONE_SIGNER, "signer_role": "client", "send": False})
    assert len(api.calls) == 1
    assert api.last["json"]["documents"][0]["recipients"] == [
        {"email": "ana@example.com", "name": "Ana Ruiz", "role": "client"}
    ]
    assert api.last["json"]["documents"][0]["name"] == "Document"
    assert "has not been sent yet" in text_messages(messages)[0]


def test_several_recipients_with_roles_and_order(api):
    api.json(envelope("created"), 201).json(envelope("in_progress"))
    recipients = [
        {"email": "ana@example.com", "name": "Ana Ruiz", "role": "client", "signingOrder": 1},
        {"recipientId": "6750a1b2c3d4e5f6000000aa", "role": "manager", "signingOrder": 2, "autoSign": True},
    ]
    run_tool(
        CreateEnvelopeTool,
        {"document_id": DOC_ID, "requester_name": "Acme Ltd", "recipients": json.dumps(recipients)},
    )
    assert api.calls[0]["json"]["documents"][0]["recipients"] == recipients


@pytest.mark.parametrize(
    "params, message",
    [
        ({"signer_email": None}, "signer's email and name, or a list of recipients"),
        ({"signer_name": ""}, "signer's email and name, or a list of recipients"),
        ({"recipients": '[{"email": "b@example.com", "name": "B"}]'}, "not both"),
        ({"requester_name": " "}, "requester name is required"),
        ({"document_id": None}, "document ID is required"),
        ({"expires_in_days": 120}, "at most 90"),
        ({"expires_in_days": 1.5}, "whole number"),
    ],
)
def test_create_refuses_bad_input(api, params, message):
    with pytest.raises(PdfGateError, match=message):
        run_tool(CreateEnvelopeTool, {**ONE_SIGNER, **params})
    assert api.calls == []


@pytest.mark.parametrize(
    "recipients, message",
    [
        ("[]", "list is empty"),
        ('{"email": "a@example.com"}', "JSON array"),
        ('["ana@example.com"]', "Recipient 1 must be a JSON object"),
        ('[{"email": "a@example.com"}]', 'either a "recipientId" or an "email" and a "name"'),
        ('[{"recipientId": "1", "email": "a@example.com", "name": "A"}]', "either"),
        ('[{"email": "a@example.com", "name": "A", "embedded": true}]', "unknown keys: embedded"),
        ('[{"email": "a@example.com", "name": "A"}, {"name": "B"}]', "Recipient 2"),
    ],
)
def test_the_recipients_list_is_checked(api, recipients, message):
    with pytest.raises(PdfGateError, match=message):
        run_tool(CreateEnvelopeTool, {"document_id": DOC_ID, "requester_name": "Acme", "recipients": recipients})
    assert api.calls == []


def test_a_failed_send_names_the_envelope_that_was_created(api):
    api.json(envelope("created"), 201).error(400, "Envelope cannot be sent")
    with pytest.raises(PdfGateError) as caught:
        run_tool(CreateEnvelopeTool, ONE_SIGNER)
    assert caught.value.status == 400
    assert str(caught.value) == (
        f"PDFGate API error 400: Envelope {ENVELOPE_ID} was created but could not be sent. Envelope cannot be sent"
    )


def test_an_error_on_create_reaches_the_user(api):
    api.error(400, f'The document "{DOC_ID}" does not contain any fields.')
    with pytest.raises(PdfGateError, match="does not contain any fields"):
        run_tool(CreateEnvelopeTool, ONE_SIGNER)
    assert len(api.calls) == 1


# ------------------------------------------------------ send, get and void


def test_send_envelope(api):
    api.json(envelope("in_progress"))
    messages = run_tool(SendEnvelopeTool, {"envelope_id": ENVELOPE_ID})
    assert api.last["method"] == "POST" and api.last["url"] == f"{SANDBOX}/envelope/{ENVELOPE_ID}/send"
    assert "was sent to its recipients" in text_messages(messages)[0]


def test_get_envelope_reports_links_and_signed_documents(api):
    data = envelope("completed", status="completed", signedDocumentId="6750a1b2c3d4e5f6000000ff")
    data["documents"][0]["recipients"][0].update(status="signed", signingLink="https://sign.pdfgate.com/x")
    api.json(data)
    messages = run_tool(GetEnvelopeTool, {"envelope_id": ENVELOPE_ID})
    assert api.last["method"] == "GET" and api.last["url"] == f"{SANDBOX}/envelope/{ENVELOPE_ID}"
    assert json_messages(messages) == [data]
    summary = text_messages(messages)[0]
    assert "Status: completed" in summary and "Signed document ID: 6750a1b2c3d4e5f6000000ff" in summary
    assert "ana@example.com (signed) signing link https://sign.pdfgate.com/x" in summary


def test_void_envelope_with_a_reason(api):
    api.json(envelope("voided"))
    messages = run_tool(VoidEnvelopeTool, {"envelope_id": ENVELOPE_ID, "reason": "Wrong price"})
    assert api.last["url"] == f"{SANDBOX}/envelope/{ENVELOPE_ID}/void" and api.last["json"] == {"reason": "Wrong price"}
    assert "was voided" in text_messages(messages)[0]


def test_void_envelope_without_a_reason(api):
    api.json(envelope("voided"))
    run_tool(VoidEnvelopeTool, {"envelope_id": ENVELOPE_ID})
    assert api.last["json"] == {}


def test_void_refuses_a_reason_that_is_too_long(api):
    with pytest.raises(PdfGateError, match="at most 500 characters"):
        run_tool(VoidEnvelopeTool, {"envelope_id": ENVELOPE_ID, "reason": "x" * 501})
    assert api.calls == []


@pytest.mark.parametrize("tool", [SendEnvelopeTool, GetEnvelopeTool, VoidEnvelopeTool, DownloadSignedDocumentsTool])
@pytest.mark.parametrize("value, message", [(None, "envelope ID is required"), ("../recipient", "not a valid ID")])
def test_envelope_tools_check_the_id(api, tool, value, message):
    with pytest.raises(PdfGateError, match=message):
        run_tool(tool, {"envelope_id": value})
    assert api.calls == []


# ------------------------------------------------- download signed documents


def test_download_signed_documents(api):
    data = envelope("completed", status="completed", signedDocumentId="aaa111", auditLogDocumentId="bbb222")
    api.json(data).pdf(PDF + b"signed")
    messages = run_tool(DownloadSignedDocumentsTool, {"envelope_id": ENVELOPE_ID})
    assert [call["url"] for call in api.calls] == [f"{SANDBOX}/envelope/{ENVELOPE_ID}", f"{SANDBOX}/file/aaa111"]
    (blob,) = blob_messages(messages)
    assert blob.message.blob == PDF + b"signed" and blob.meta["filename"] == "signed-aaa111.pdf"
    assert json_messages(messages) == [
        {
            "envelopeId": ENVELOPE_ID,
            "status": "completed",
            "documents": [{"sourceDocumentId": DOC_ID, "signedDocumentId": "aaa111"}],
        }
    ]


def test_download_with_the_audit_log(api):
    data = envelope("completed", status="completed", signedDocumentId="aaa111", auditLogDocumentId="bbb222")
    api.json(data).pdf().pdf()
    messages = run_tool(DownloadSignedDocumentsTool, {"envelope_id": ENVELOPE_ID, "include_audit_log": True})
    assert api.calls[2]["url"] == f"{SANDBOX}/file/bbb222"
    assert [b.meta["filename"] for b in blob_messages(messages)] == ["signed-aaa111.pdf", "audit-log-bbb222.pdf"]
    assert json_messages(messages)[0]["documents"][0]["auditLogDocumentId"] == "bbb222"


def test_download_before_anything_is_signed_fails_clearly(api):
    api.json(envelope("in_progress"))
    with pytest.raises(PdfGateError, match="No document of envelope .* is fully signed yet.*in_progress"):
        run_tool(DownloadSignedDocumentsTool, {"envelope_id": ENVELOPE_ID})


# ------------------------------------------------------------- recipients


def test_create_recipient(api):
    api.json({"id": "6750a1b2c3d4e5f6000000aa", "email": "ana@example.com", "name": "Ana Ruiz"}, 201)
    messages = run_tool(CreateRecipientTool, {"email": " ana@example.com ", "name": "Ana Ruiz"})
    assert api.last["url"] == f"{SANDBOX}/recipient"
    assert api.last["json"] == {"email": "ana@example.com", "name": "Ana Ruiz"}
    assert "6750a1b2c3d4e5f6000000aa" in text_messages(messages)[0]


def test_create_recipient_needs_an_email(api):
    with pytest.raises(PdfGateError, match="email is required"):
        run_tool(CreateRecipientTool, {"name": "Ana"})
    assert api.calls == []
