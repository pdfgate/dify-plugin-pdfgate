from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import flag, process_pdf


class CompressPdfTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        fields = {"linearize": True} if flag(tool_parameters, "linearize") else {}
        yield from process_pdf(self, tool_parameters, "/compress/pdf", fields, "The PDF was compressed.")
