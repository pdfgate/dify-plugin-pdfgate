from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import (
    client_for,
    envelope_summary,
    envelope_variables,
    invalid,
    path_id,
    PdfGateError,
    required_text,
    text,
)


class VoidEnvelopeTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        envelope_id = required_text(tool_parameters, "envelope_id", "The envelope ID")
        reason = text(tool_parameters, "reason")
        if reason and len(reason) > 500:
            raise invalid("The reason can be at most 500 characters long.")
        client = client_for(self.runtime.credentials)
        envelope = client.request(
            "POST",
            f"/envelope/{path_id(envelope_id, 'The envelope ID')}/void",
            json_body={"reason": reason} if reason else {},
        )
        if not isinstance(envelope, dict):
            raise PdfGateError("PDFGate returned an unexpected response.")
        yield self.create_json_message(envelope)
        yield from envelope_variables(self, envelope)
        yield self.create_text_message(envelope_summary(envelope, "The envelope was voided."))
