from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import choice, flag, invalid, process_pdf, text


class ProtectPdfTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        fields: dict[str, Any] = {
            "userPassword": text(tool_parameters, "user_password"),
            "ownerPassword": text(tool_parameters, "owner_password"),
        }
        for parameter, field in (
            ("disable_print", "disablePrint"),
            ("disable_copy", "disableCopy"),
            ("disable_editing", "disableEditing"),
        ):
            if flag(tool_parameters, parameter):
                fields[field] = True
        if not any(fields.values()):
            raise invalid("Give a password or turn on at least one restriction.")
        fields["algorithm"] = choice(tool_parameters, "algorithm", "The algorithm", ("AES256", "AES128"), None)
        if flag(tool_parameters, "encrypt_metadata"):
            fields["encryptMetadata"] = True
        yield from process_pdf(self, tool_parameters, "/protect/pdf", fields, "The PDF was protected.")
