from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import PdfGateError, client_for, compact, required_text, text


class CreateRecipientTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        body = compact(
            {
                "email": required_text(tool_parameters, "email", "The email"),
                "name": text(tool_parameters, "name"),
            }
        )
        client = client_for(self.runtime.credentials)
        recipient = client.request("POST", "/recipient", json_body=body)
        if not isinstance(recipient, dict):
            raise PdfGateError("PDFGate returned an unexpected response.")
        yield self.create_json_message(recipient)
        yield self.create_variable_message("recipient_id", str(recipient.get("id") or ""))
        yield self.create_text_message(f"The recipient was stored. Recipient ID: {recipient.get('id')}.")
