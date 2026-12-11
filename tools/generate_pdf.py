from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import (
    GENERATE_TIMEOUT,
    choice,
    client_for,
    compact,
    emit_pdf,
    flag,
    invalid,
    margins,
    output_fields,
    output_mode,
    pdf_name,
    text,
)

PAGE_SIZES = ("a0", "a1", "a2", "a3", "a4", "a5", "a6", "ledger", "tabloid", "legal", "letter")


class GeneratePdfTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        html = text(tool_parameters, "html")
        url = text(tool_parameters, "url")
        if html and url:
            raise invalid("Give either HTML or a URL, not both.")
        if not html and not url:
            raise invalid("HTML or a URL is required.")
        if url and not url.lower().startswith(("http://", "https://")):
            raise invalid("The URL must start with http:// or https://.")

        body = compact(
            {
                "html": html,
                "url": url,
                "pageSizeType": choice(tool_parameters, "page_size", "The page size", PAGE_SIZES, "a4"),
                "orientation": choice(tool_parameters, "orientation", "The orientation", ("portrait", "landscape"), None),
                "margin": margins(tool_parameters),
                "header": text(tool_parameters, "header"),
                "footer": text(tool_parameters, "footer"),
            }
        )
        if not flag(tool_parameters, "print_background", True):
            body["printBackground"] = False
        if flag(tool_parameters, "wait_for_images"):
            body["loadImages"] = True
        if flag(tool_parameters, "enable_form_fields"):
            body["enableFormFields"] = True
        body.update(output_fields(output_mode(tool_parameters)))

        client = client_for(self.runtime.credentials)
        result = client.request("POST", "/v1/generate/pdf", json_body=body, timeout=GENERATE_TIMEOUT)
        name = pdf_name(text(tool_parameters, "file_name") or "document.pdf")
        yield from emit_pdf(self, result, name, "The PDF was generated.")
