from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import client_for, envelope_summary, envelope_variables, path_id, PdfGateError, required_text


class SendEnvelopeTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        envelope_id = required_text(tool_parameters, "envelope_id", "The envelope ID")
        client = client_for(self.runtime.credentials)
        envelope = client.request("POST", f"/envelope/{path_id(envelope_id, 'The envelope ID')}/send")
        if not isinstance(envelope, dict):
            raise PdfGateError("PDFGate returned an unexpected response.")
        yield self.create_json_message(envelope)
        yield from envelope_variables(self, envelope)
        yield self.create_text_message(envelope_summary(envelope, "The envelope was sent to its recipients."))
