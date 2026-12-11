"""Runs every tool once against the PDFGate sandbox.

    PDFGATE_API_KEY=test_... .venv/bin/python scripts/live_smoke.py

Only a sandbox key (test_...) is accepted. The envelope is created without
sending and then voided, so no email leaves PDFGate. Pass --send-to with your
own address to also send one real signing email.
"""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from provider.pdfgate import PdfGateProvider  # noqa: E402
from tools.add_form_fields import AddFormFieldsTool  # noqa: E402
from tools.compress_pdf import CompressPdfTool  # noqa: E402
from tools.create_envelope import CreateEnvelopeTool  # noqa: E402
from tools.create_recipient import CreateRecipientTool  # noqa: E402
from tools.download_signed_documents import DownloadSignedDocumentsTool  # noqa: E402
from tools.extract_form_data import ExtractFormDataTool  # noqa: E402
from tools.flatten_pdf import FlattenPdfTool  # noqa: E402
from tools.generate_pdf import GeneratePdfTool  # noqa: E402
from tools.get_document import GetDocumentTool  # noqa: E402
from tools.get_envelope import GetEnvelopeTool  # noqa: E402
from tools.pdfgate_api import PdfGateError  # noqa: E402
from tools.protect_pdf import ProtectPdfTool  # noqa: E402
from tools.send_envelope import SendEnvelopeTool  # noqa: E402
from tools.void_envelope import VoidEnvelopeTool  # noqa: E402
from tools.watermark_pdf import WatermarkPdfTool  # noqa: E402

FORM_HTML = """<html><body style="font-family: Arial; padding: 40px">
<h1>Service Agreement</h1>
<p>Name <input type="text" name="full_name" value="Ana Ruiz" pdfgate-role="client"></p>
<p>Signed by the client</p>
<pdfgate-signature-field name="client_signature" pdfgate-role="client"
  style="width: 220px; height: 70px"></pdfgate-signature-field>
</body></html>"""

TAG_HTML = """<html><body style="font-family: Arial; padding: 40px">
<h1>Uploaded contract</h1><p>Sign here {signature;r:client}</p></body></html>"""

# A 1x1 PNG.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360f8cfc0f01f0005000201a5f645400000000049454e44ae426082"
)


class LocalFile:
    def __init__(self, blob, filename):
        self.blob = blob
        self.filename = filename


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--send-to", help="your own email address, to send one real signing email")
    args = parser.parse_args()

    key = os.environ.get("PDFGATE_API_KEY", "")
    if not key.startswith("test_"):
        print("Set PDFGATE_API_KEY to a sandbox key (test_...).")
        return 2
    credentials = {"api_key": key}
    failures = []

    def run(label, tool_cls, params, expect_error=None):
        try:
            messages = list(tool_cls.from_credentials(credentials)._invoke(params))
        except PdfGateError as exc:
            if expect_error and expect_error in str(exc):
                print(f"ok    {label}: refused as expected ({str(exc)[:110]})")
                return {}, None
            failures.append(label)
            print(f"FAIL  {label}: {exc}")
            return {}, None
        if expect_error:
            failures.append(label)
            print(f"FAIL  {label}: expected an error with '{expect_error}'")
            return {}, None
        data = next((m.message.json_object for m in messages if m.type.value == "json"), {})
        blob = next((m.message.blob for m in messages if m.type.value == "blob"), None)
        text = next((m.message.text for m in messages if m.type.value == "text"), "")
        size = f", file {len(blob)} bytes" if blob else ""
        print(f"ok    {label}{size}: {text.splitlines()[0][:120]}")
        return data, blob

    def check(label, condition, detail=""):
        if condition:
            print(f"ok    {label}")
        else:
            failures.append(label)
            print(f"FAIL  {label} {detail}")

    PdfGateProvider()._validate_credentials(credentials)
    print("ok    the key was accepted")

    _, pdf = run("generate from HTML as a file", GeneratePdfTool, {"html": "<h1>Hello</h1>", "margin": "20mm 15mm"})
    check("the result is a PDF", bool(pdf) and pdf.startswith(b"%PDF-"))
    run("generate from a URL", GeneratePdfTool, {"url": "https://example.com", "page_size": "letter",
                                                 "orientation": "landscape", "wait_for_images": True})

    stored, _ = run("generate a form as a stored document", GeneratePdfTool,
                    {"html": FORM_HTML, "enable_form_fields": True, "output": "document"})
    document_id = stored.get("id")
    check("the stored document is kept", stored.get("status") == "completed", json.dumps(stored)[:200])

    upload = LocalFile(pdf, "hello.pdf")
    run("compress a file", CompressPdfTool, {"file": upload, "linearize": True})
    run("compress a stored document", CompressPdfTool, {"document_id": document_id, "output": "document"})
    run("text watermark", WatermarkPdfTool, {"file": upload, "text": "DRAFT", "opacity": 0.3, "rotate": 45,
                                             "font": "helvetica-bold", "font_size": 48, "font_color": "#FF0000"})
    run("image watermark", WatermarkPdfTool, {"file": upload, "watermark_type": "image",
                                              "image": LocalFile(PNG, "dot.png"), "image_width": 40, "image_height": 40})
    _, protected = run("protect", ProtectPdfTool, {"file": upload, "user_password": "open-me",
                                                   "owner_password": "own-me", "disable_print": True})
    check("the protected PDF is encrypted", bool(protected) and b"/Encrypt" in protected)

    values, _ = run("extract form data", ExtractFormDataTool, {"document_id": document_id})
    check("the form value is read", "Ana Ruiz" in json.dumps(values), json.dumps(values)[:200])
    _, flat = run("flatten", FlattenPdfTool, {"document_id": document_id})
    after, _ = run("extract after flatten", ExtractFormDataTool, {"file": LocalFile(flat, "flat.pdf")})
    check("no fields are left after flatten", not after, json.dumps(after)[:200])

    _, tagged = run("generate a PDF with a tag", GeneratePdfTool, {"html": TAG_HTML})
    fields = [{"name": "date_signed", "type": "date", "page": 1, "x": 72, "y": 96, "width": 160, "height": 24,
               "role": "client", "optional": True}]
    with_fields, _ = run("add form fields from a tag and a position", AddFormFieldsTool,
                         {"file": LocalFile(tagged, "tagged.pdf"), "fields": json.dumps(fields), "output": "document"})
    names, _ = run("extract the added fields", ExtractFormDataTool, {"document_id": with_fields.get("id")})
    check("both fields were added", len(names) == 2, json.dumps(names)[:200])

    details, file = run("get document", GetDocumentTool, {"document_id": document_id})
    check("get document returns the file and a link", bool(file) and bool(details.get("fileUrl")))
    run("get a document that does not exist", GetDocumentTool, {"document_id": "0" * 24}, expect_error="404")

    recipient, _ = run("create recipient", CreateRecipientTool, {"email": "dify-smoke@example.com", "name": "Smoke Test"})
    check("the recipient has an ID", bool(recipient.get("id")))

    run("an envelope for a document without fields", CreateEnvelopeTool,
        {"document_id": run("generate a plain stored document", GeneratePdfTool,
                            {"html": "<p>No fields</p>", "output": "document"})[0].get("id"),
         "requester_name": "Smoke", "signer_email": "dify-smoke@example.com", "signer_name": "Smoke Test",
         "send": False}, expect_error="does not contain any fields")

    recipients = [{"recipientId": recipient.get("id"), "role": "client"}]
    envelope, _ = run("create envelope without sending", CreateEnvelopeTool,
                      {"document_id": with_fields.get("id"), "requester_name": "Smoke Test Ltd",
                       "document_name": "Uploaded contract", "recipients": json.dumps(recipients),
                       "expires_in_days": 1, "send": False})
    envelope_id = envelope.get("id")
    check("the envelope is created and not sent", envelope.get("status") == "created", json.dumps(envelope)[:200])
    fetched, _ = run("get envelope", GetEnvelopeTool, {"envelope_id": envelope_id})
    check("get envelope returns the same envelope", fetched.get("id") == envelope_id)
    run("download before signing", DownloadSignedDocumentsTool, {"envelope_id": envelope_id},
        expect_error="is fully signed yet")
    voided, _ = run("void envelope", VoidEnvelopeTool, {"envelope_id": envelope_id, "reason": "Smoke test"})
    check("the envelope is voided", voided.get("status") == "voided")
    run("send a voided envelope", SendEnvelopeTool, {"envelope_id": envelope_id}, expect_error="voided")

    if args.send_to:
        sent, _ = run("create and send one envelope", CreateEnvelopeTool,
                      {"document_id": document_id, "requester_name": "Smoke Test Ltd",
                       "document_name": "Service Agreement", "signer_email": args.send_to,
                       "signer_name": "Smoke Test", "signer_role": "client"})
        check("the sent envelope is in progress", sent.get("status") == "in_progress", json.dumps(sent)[:200])
        print(f"      envelope {sent.get('id')}: sign it from the email, then run Download signed documents")

    print(f"\n{len(failures)} failure(s)" + (": " + ", ".join(failures) if failures else ""))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
