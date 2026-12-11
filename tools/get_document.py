from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import (
    DOWNLOAD_LINK_SECONDS,
    PDF_TYPE,
    client_for,
    document_summary,
    document_variables,
    flag,
    path_id,
    PdfGateError,
    required_text,
)


class GetDocumentTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        document_id = required_text(tool_parameters, "document_id", "The document ID")
        client = client_for(self.runtime.credentials)
        document = client.request(
            "GET",
            f"/document/{path_id(document_id, 'The document ID')}",
            params={"preSignedUrlExpiresIn": DOWNLOAD_LINK_SECONDS},
        )
        if not isinstance(document, dict):
            raise PdfGateError("PDFGate returned an unexpected response.")
        yield self.create_json_message(document)
        yield self.create_text_message(document_summary(document, "The document was found."))
        yield from document_variables(self, document)
        if flag(tool_parameters, "include_file", True) and document.get("status") == "completed":
            pdf = client.get_file(document_id)
            yield self.create_blob_message(pdf, meta={"mime_type": PDF_TYPE, "filename": f"{document_id}.pdf"})
