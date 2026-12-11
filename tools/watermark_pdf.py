from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import choice, file_bytes, file_name, invalid, number, process_pdf, text


class WatermarkPdfTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        kind = choice(tool_parameters, "watermark_type", "The watermark type", ("text", "image"), None)
        image = tool_parameters.get("image")
        if kind is None:
            kind = "image" if image is not None and not text(tool_parameters, "text") else "text"

        fields: dict[str, Any] = {
            "type": kind,
            "opacity": number(tool_parameters, "opacity", "The opacity", 0, 1),
            "rotate": number(tool_parameters, "rotate", "The rotation", 0, 360),
            "xPosition": number(tool_parameters, "x_position", "The X position", 0),
            "yPosition": number(tool_parameters, "y_position", "The Y position", 0),
        }
        files: list[tuple] = []
        if kind == "image":
            data = file_bytes(image, "The watermark image")
            if data.startswith(b"\x89PNG"):
                content_type, default_name = "image/png", "watermark.png"
            elif data.startswith(b"\xff\xd8"):
                content_type, default_name = "image/jpeg", "watermark.jpg"
            else:
                raise invalid("The watermark image must be a PNG or JPEG file.")
            fields["imageWidth"] = number(tool_parameters, "image_width", "The image width", 0)
            fields["imageHeight"] = number(tool_parameters, "image_height", "The image height", 0)
            files.append(("watermark", (file_name(image, default_name), data, content_type)))
        else:
            fields["text"] = text(tool_parameters, "text")
            if not fields["text"]:
                raise invalid("The watermark text is required for a text watermark.")
            fields["font"] = text(tool_parameters, "font")
            fields["fontSize"] = number(tool_parameters, "font_size", "The font size", 1)
            fields["fontColor"] = text(tool_parameters, "font_color")
        yield from process_pdf(self, tool_parameters, "/watermark/pdf", fields, "The watermark was added.", files)
