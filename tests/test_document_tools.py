import json

import pytest

from tests.conftest import (
    DOC_ID,
    JPEG,
    PDF,
    PNG,
    SANDBOX,
    FakeFile,
    blob_messages,
    document,
    json_messages,
    run_tool,
    text_messages,
)
from tools.add_form_fields import AddFormFieldsTool
from tools.compress_pdf import CompressPdfTool
from tools.extract_form_data import ExtractFormDataTool
from tools.flatten_pdf import FlattenPdfTool
from tools.generate_pdf import GeneratePdfTool
from tools.get_document import GetDocumentTool
from tools.pdfgate_api import PdfGateError
from tools.protect_pdf import ProtectPdfTool
from tools.watermark_pdf import WatermarkPdfTool

# ---------------------------------------------------------------- generate


def test_generate_from_html_returns_the_file(api):
    api.pdf()
    messages = run_tool(GeneratePdfTool, {"html": "<h1>Hi</h1>", "file_name": "invoice"})
    assert api.last["method"] == "POST" and api.last["url"] == f"{SANDBOX}/v1/generate/pdf"
    assert api.last["json"] == {"html": "<h1>Hi</h1>", "pageSizeType": "a4"}
    assert api.last["timeout"] == 540
    (blob,) = blob_messages(messages)
    assert blob.message.blob == PDF
    assert blob.meta == {"mime_type": "application/pdf", "filename": "invoice.pdf"}
    assert "invoice.pdf" in text_messages(messages)[0]


def test_generate_sends_every_option(api):
    api.pdf()
    run_tool(
        GeneratePdfTool,
        {
            "url": "https://example.com/report",
            "page_size": "Letter",
            "orientation": "landscape",
            "margin": "20mm 15mm",
            "header": "<b>Top</b>",
            "footer": "<i>Bottom</i>",
            "print_background": False,
            "wait_for_images": True,
            "enable_form_fields": True,
        },
    )
    assert api.last["json"] == {
        "url": "https://example.com/report",
        "pageSizeType": "letter",
        "orientation": "landscape",
        "margin": {"top": "20mm", "right": "15mm", "bottom": "20mm", "left": "15mm"},
        "header": "<b>Top</b>",
        "footer": "<i>Bottom</i>",
        "printBackground": False,
        "loadImages": True,
        "enableFormFields": True,
    }


def test_generate_as_a_stored_document(api):
    api.json(document())
    messages = run_tool(GeneratePdfTool, {"html": "<p>x</p>", "output": "document"})
    assert api.last["json"]["jsonResponse"] is True and api.last["json"]["preSignedUrlExpiresIn"] == 3600
    assert json_messages(messages) == [document()]
    assert blob_messages(messages) == []
    summary = text_messages(messages)[0]
    assert DOC_ID in summary and "/file/open/token" in summary


def test_a_document_that_was_not_kept_says_how_to_turn_storage_on(api):
    api.json(document(status="expired", fileUrl=None))
    summary = text_messages(run_tool(GeneratePdfTool, {"html": "<p>x</p>", "output": "document"}))[0]
    assert "file storage is turned off" in summary and "Settings > Storage" in summary


@pytest.mark.parametrize(
    "params, message",
    [
        ({}, "HTML or a URL is required"),
        ({"html": "<p>x</p>", "url": "https://example.com"}, "not both"),
        ({"url": "ftp://example.com"}, "must start with http"),
        ({"url": "example.com"}, "must start with http"),
        ({"html": "x", "page_size": "b5"}, "page size"),
        ({"html": "x", "orientation": "sideways"}, "orientation"),
        ({"html": "x", "margin": "big"}, "margin"),
        ({"html": "x", "output": "link"}, "output"),
    ],
)
def test_generate_refuses_bad_input_before_any_request(api, params, message):
    with pytest.raises(PdfGateError, match=message):
        run_tool(GeneratePdfTool, params)
    assert api.calls == []


# ------------------------------------------------- the PDF input of every tool


def test_a_file_is_uploaded_under_its_own_name(api):
    api.pdf(b"%PDF-small")
    messages = run_tool(CompressPdfTool, {"file": FakeFile(filename="q3 report.pdf")})
    assert api.last["url"] == f"{SANDBOX}/compress/pdf"
    assert api.uploads() == {"file": ("q3 report.pdf", PDF, "application/pdf")}
    assert api.form() == {}
    assert blob_messages(messages)[0].meta["filename"] == "q3 report.pdf"


def test_a_document_id_is_sent_instead_of_a_file(api):
    api.json(document(type="compressed"))
    messages = run_tool(CompressPdfTool, {"document_id": DOC_ID, "linearize": True, "output": "document"})
    assert api.uploads() == {}
    assert api.form() == {
        "documentId": DOC_ID,
        "linearize": "true",
        "jsonResponse": "true",
        "preSignedUrlExpiresIn": "3600",
    }
    assert json_messages(messages)[0]["type"] == "compressed"


@pytest.mark.parametrize(
    "params, message",
    [
        ({}, "A PDF file or a document ID is required"),
        ({"file": FakeFile(), "document_id": DOC_ID}, "not both"),
        ({"file": FakeFile(blob=b"<html>")}, "not a PDF"),
        ({"file": FakeFile(blob=b"")}, "is empty"),
        ({"file": "contract.pdf"}, "must be a file"),
        ({"file": FakeFile(blob=ValueError("Invalid file URL"))}, "could not be read from Dify"),
        ({"document_id": "../auth"}, "not a valid ID"),
    ],
)
def test_the_pdf_input_is_checked_before_any_request(api, params, message):
    with pytest.raises(PdfGateError, match=message):
        run_tool(CompressPdfTool, params)
    assert api.calls == []


def test_an_api_error_reaches_the_user(api):
    api.error(404, "Document not found for the provided ID.")
    with pytest.raises(PdfGateError, match="404: Document not found"):
        run_tool(CompressPdfTool, {"document_id": DOC_ID})


# --------------------------------------------------------------- watermark


def test_text_watermark(api):
    api.pdf()
    run_tool(
        WatermarkPdfTool,
        {
            "file": FakeFile(),
            "watermark_type": "text",
            "text": "CONFIDENTIAL",
            "opacity": 0.3,
            "rotate": 45,
            "font": "helvetica-bold",
            "font_size": 48,
            "font_color": "#FF0000",
        },
    )
    assert api.last["url"] == f"{SANDBOX}/watermark/pdf"
    assert api.form() == {
        "type": "text",
        "text": "CONFIDENTIAL",
        "opacity": "0.3",
        "rotate": "45",
        "font": "helvetica-bold",
        "fontSize": "48",
        "fontColor": "#FF0000",
    }
    assert set(api.uploads()) == {"file"}


@pytest.mark.parametrize("data, name, kind", [(PNG, "watermark.png", "image/png"), (JPEG, "watermark.jpg", "image/jpeg")])
def test_image_watermark(api, data, name, kind):
    api.pdf()
    image = FakeFile(blob=data, filename="", mime_type=kind)
    run_tool(WatermarkPdfTool, {"document_id": DOC_ID, "watermark_type": "image", "image": image, "image_width": 120})
    assert api.form() == {"documentId": DOC_ID, "type": "image", "imageWidth": "120"}
    assert api.uploads() == {"watermark": (name, data, kind)}


def test_the_watermark_type_follows_what_was_given(api):
    api.pdf()
    run_tool(WatermarkPdfTool, {"document_id": DOC_ID, "image": FakeFile(blob=PNG, filename="logo.png")})
    assert api.form()["type"] == "image" and api.uploads()["watermark"][0] == "logo.png"


@pytest.mark.parametrize(
    "params, message",
    [
        ({"watermark_type": "text"}, "text is required"),
        ({"watermark_type": "image"}, "watermark image must be a file"),
        ({"watermark_type": "image", "image": FakeFile(blob=b"GIF89a")}, "PNG or JPEG"),
        ({"text": "x", "opacity": 2}, "at most 1"),
        ({"text": "x", "rotate": 400}, "at most 360"),
        ({"text": "x", "watermark_type": "stamp"}, "watermark type"),
    ],
)
def test_watermark_refuses_bad_input(api, params, message):
    with pytest.raises(PdfGateError, match=message):
        run_tool(WatermarkPdfTool, {"document_id": DOC_ID, **params})
    assert api.calls == []


# ----------------------------------------------------------------- protect


def test_protect_with_passwords_and_restrictions(api):
    api.pdf()
    run_tool(
        ProtectPdfTool,
        {
            "file": FakeFile(),
            "user_password": "open-me",
            "owner_password": "own-me",
            "disable_print": True,
            "disable_copy": True,
            "disable_editing": False,
            "algorithm": "AES128",
            "encrypt_metadata": True,
        },
    )
    assert api.last["url"] == f"{SANDBOX}/protect/pdf"
    assert api.form() == {
        "userPassword": "open-me",
        "ownerPassword": "own-me",
        "disablePrint": "true",
        "disableCopy": "true",
        "algorithm": "AES128",
        "encryptMetadata": "true",
    }


def test_protect_needs_a_password_or_a_restriction(api):
    with pytest.raises(PdfGateError, match="password or turn on at least one restriction"):
        run_tool(ProtectPdfTool, {"file": FakeFile(), "algorithm": "AES256"})
    assert api.calls == []


def test_protect_with_a_restriction_only(api):
    api.pdf()
    run_tool(ProtectPdfTool, {"document_id": DOC_ID, "disable_editing": True})
    assert api.form() == {"documentId": DOC_ID, "disableEditing": "true"}


# ------------------------------------------------------------ form tools


def test_flatten_every_field(api):
    api.pdf()
    run_tool(FlattenPdfTool, {"file": FakeFile()})
    assert api.last["url"] == f"{SANDBOX}/forms/flatten" and api.form() == {}


def test_flatten_named_fields(api):
    api.pdf()
    run_tool(FlattenPdfTool, {"document_id": DOC_ID, "field_names": "name, signature ,, date"})
    assert json.loads(api.form()["fieldNames"]) == ["name", "signature", "date"]


def test_extract_form_data(api):
    values = {"full_name": "Ana Ruiz", "agree": True, "client_signature": None, "date_signed": ""}
    api.json(values)
    messages = run_tool(ExtractFormDataTool, {"file": FakeFile()})
    assert api.last["url"] == f"{SANDBOX}/forms/extract-data"
    assert json_messages(messages) == [values]
    summary = text_messages(messages)[0]
    assert "4 fields" in summary and "full_name: Ana Ruiz" in summary
    assert "client_signature: (empty)" in summary and "date_signed: (empty)" in summary


def test_extract_from_a_pdf_without_fields(api):
    api.json({})
    assert text_messages(run_tool(ExtractFormDataTool, {"document_id": DOC_ID})) == ["The PDF has no form fields."]


def test_add_form_fields_from_tags_and_positions(api):
    api.json(document(type="document_fields_added"))
    fields = [{"name": "client_signature", "type": "signature", "page": 1, "x": 72, "y": 96, "width": 200, "height": 60}]
    run_tool(
        AddFormFieldsTool,
        {
            "file": FakeFile(),
            "fields": json.dumps(fields),
            "field_overrides": '{"country": {"options": ["Greece", "Cyprus"]}}',
            "output": "document",
        },
    )
    assert api.last["url"] == f"{SANDBOX}/forms/fields"
    form = api.form()
    assert json.loads(form["fields"]) == fields
    assert json.loads(form["fieldOverrides"]) == {"country": {"options": ["Greece", "Cyprus"]}}
    assert form["jsonResponse"] == "true"


def test_add_form_fields_with_tags_only(api):
    api.pdf()
    run_tool(AddFormFieldsTool, {"document_id": DOC_ID})
    assert api.form() == {"documentId": DOC_ID}


@pytest.mark.parametrize("params", [{"fields": "{not json"}, {"fields": '{"name": "x"}'}, {"field_overrides": "[1]"}])
def test_add_form_fields_refuses_bad_json(api, params):
    with pytest.raises(PdfGateError, match="JSON"):
        run_tool(AddFormFieldsTool, {"document_id": DOC_ID, **params})
    assert api.calls == []


# ------------------------------------------------------------ get document


def test_get_document_returns_details_and_the_file(api):
    api.json(document()).pdf()
    messages = run_tool(GetDocumentTool, {"document_id": DOC_ID})
    assert api.calls[0]["url"] == f"{SANDBOX}/document/{DOC_ID}"
    assert api.calls[0]["params"] == {"preSignedUrlExpiresIn": 3600}
    assert api.calls[1]["method"] == "GET" and api.calls[1]["url"] == f"{SANDBOX}/file/{DOC_ID}"
    assert json_messages(messages) == [document()]
    assert blob_messages(messages)[0].meta["filename"] == f"{DOC_ID}.pdf"


def test_get_document_without_the_file(api):
    api.json(document())
    messages = run_tool(GetDocumentTool, {"document_id": DOC_ID, "include_file": False})
    assert len(api.calls) == 1 and blob_messages(messages) == []


def test_get_document_that_was_not_kept_downloads_nothing(api):
    api.json(document(status="expired", fileUrl=None))
    messages = run_tool(GetDocumentTool, {"document_id": DOC_ID})
    assert len(api.calls) == 1 and blob_messages(messages) == []
    assert "file storage is turned off" in text_messages(messages)[0]


def test_get_document_needs_an_id(api):
    with pytest.raises(PdfGateError, match="document ID is required"):
        run_tool(GetDocumentTool, {})
