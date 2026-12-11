from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import PROCESS_TIMEOUT, PdfGateError, client_for, pdf_input


class ExtractFormDataTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        source = pdf_input(tool_parameters)
        fields: dict[str, Any] = {}
        files: list[tuple] = []
        source.apply(fields, files)
        client = client_for(self.runtime.credentials)
        data = client.request("POST", "/forms/extract-data", fields=fields, files=files, timeout=PROCESS_TIMEOUT)
        if not isinstance(data, dict):
            raise PdfGateError("PDFGate returned an unexpected response.")
        yield self.create_json_message(data)
        yield self.create_variable_message("form_data", data)
        if data:
            values = ", ".join(
                f"{name}: {'(empty)' if value is None or value == '' else value}" for name, value in data.items()
            )
            yield self.create_text_message(f"The PDF form holds {len(data)} fields. {values}")
        else:
            yield self.create_text_message("The PDF has no form fields.")
