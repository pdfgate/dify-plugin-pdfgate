from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import json_value, process_pdf


class AddFormFieldsTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        fields: dict[str, Any] = {
            "fields": json_value(tool_parameters, "fields", "The fields", list),
            "fieldOverrides": json_value(tool_parameters, "field_overrides", "The field overrides", dict),
        }
        yield from process_pdf(self, tool_parameters, "/forms/fields", fields, "The form fields were added.")
