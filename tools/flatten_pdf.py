from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import process_pdf, text


class FlattenPdfTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        fields: dict[str, Any] = {}
        names = text(tool_parameters, "field_names")
        if names:
            # Only the named fields are flattened. The other fields stay fillable.
            fields["fieldNames"] = [name.strip() for name in names.split(",") if name.strip()]
        yield from process_pdf(self, tool_parameters, "/forms/flatten", fields, "The form fields were flattened.")
