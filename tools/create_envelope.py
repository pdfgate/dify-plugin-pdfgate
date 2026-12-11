from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import (
    client_for,
    envelope_summary,
    envelope_variables,
    flag,
    invalid,
    json_value,
    number,
    path_id,
    PdfGateError,
    required_text,
    text,
)

# Embedded signing needs an embed link, which this plugin does not create, so
# "embedded" is not accepted here.
RECIPIENT_KEYS = {
    "recipientId",
    "email",
    "name",
    "role",
    "signingOrder",
    "reminderIntervalDays",
    "reminderAttempts",
    "autoSign",
    "sendSignedCopy",
}


def build_recipients(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    """Reads the recipients list, or the single signer given by the signer_* parameters."""
    recipients = json_value(parameters, "recipients", "The recipients", list)
    email = text(parameters, "signer_email")
    name = text(parameters, "signer_name")
    role = text(parameters, "signer_role")

    if recipients is None:
        if not email or not name:
            raise invalid("Give the signer's email and name, or a list of recipients.")
        signer = {"email": email, "name": name}
        if role:
            signer["role"] = role
        return [signer]

    if email or name or role:
        raise invalid("Give either one signer or a list of recipients, not both.")
    if not recipients:
        raise invalid("The recipients list is empty.")

    result = []
    for position, recipient in enumerate(recipients, start=1):
        if not isinstance(recipient, dict):
            raise invalid(f"Recipient {position} must be a JSON object.")
        unknown = sorted(set(recipient) - RECIPIENT_KEYS)
        if unknown:
            raise invalid(
                f"Recipient {position} has unknown keys: {', '.join(unknown)}. "
                f"Allowed keys: {', '.join(sorted(RECIPIENT_KEYS))}."
            )
        has_id = bool(recipient.get("recipientId"))
        has_contact = bool(recipient.get("email")) and bool(recipient.get("name"))
        if has_id == has_contact or (has_id and (recipient.get("email") or recipient.get("name"))):
            raise invalid(f'Recipient {position} needs either a "recipientId" or an "email" and a "name".')
        result.append({key: value for key, value in recipient.items() if value is not None and value != ""})
    return result


class CreateEnvelopeTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        document_id = required_text(tool_parameters, "document_id", "The document ID")
        path_id(document_id, "The document ID")
        body: dict[str, Any] = {
            "requesterName": required_text(tool_parameters, "requester_name", "The requester name"),
            "documents": [
                {
                    "sourceDocumentId": document_id,
                    "name": text(tool_parameters, "document_name") or "Document",
                    "recipients": build_recipients(tool_parameters),
                }
            ],
        }
        expires = number(tool_parameters, "expires_in_days", "The expiration", 1, 90, whole=True)
        if expires is not None:
            body["expiresInDays"] = expires

        client = client_for(self.runtime.credentials)
        envelope = client.request("POST", "/envelope", json_body=body)
        if not isinstance(envelope, dict) or not envelope.get("id"):
            raise PdfGateError("PDFGate returned an unexpected response.")

        lead = "The envelope was created. It has not been sent yet."
        if flag(tool_parameters, "send", True):
            envelope_id = str(envelope["id"])
            try:
                envelope = client.request("POST", f"/envelope/{path_id(envelope_id, 'The envelope ID')}/send")
            except PdfGateError as exc:
                # The envelope exists, so name it. Sending can be tried again with the send tool.
                raise PdfGateError(
                    f"Envelope {envelope_id} was created but could not be sent. {exc.message}", exc.status
                ) from None
            if not isinstance(envelope, dict):
                raise PdfGateError("PDFGate returned an unexpected response.")
            lead = "The envelope was created and sent to its recipients."

        yield self.create_json_message(envelope)
        yield from envelope_variables(self, envelope)
        yield self.create_text_message(envelope_summary(envelope, lead))
