from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.pdfgate_api import PDF_TYPE, client_for, envelope_variables, flag, path_id, PdfGateError, required_text


class DownloadSignedDocumentsTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        envelope_id = required_text(tool_parameters, "envelope_id", "The envelope ID")
        with_audit_log = flag(tool_parameters, "include_audit_log")
        client = client_for(self.runtime.credentials)
        envelope = client.request("GET", f"/envelope/{path_id(envelope_id, 'The envelope ID')}")
        if not isinstance(envelope, dict):
            raise PdfGateError("PDFGate returned an unexpected response.")

        signed = [d for d in envelope.get("documents") or [] if d.get("signedDocumentId")]
        if not signed:
            raise PdfGateError(
                f"No document of envelope {envelope_id} is fully signed yet. "
                f"The envelope status is {envelope.get('status')}."
            )

        results = []
        for document in signed:
            signed_id = str(document["signedDocumentId"])
            entry = {"sourceDocumentId": document.get("sourceDocumentId"), "signedDocumentId": signed_id}
            pdf = client.get_file(signed_id)
            yield self.create_blob_message(pdf, meta={"mime_type": PDF_TYPE, "filename": f"signed-{signed_id}.pdf"})
            audit_id = document.get("auditLogDocumentId")
            if with_audit_log and audit_id:
                entry["auditLogDocumentId"] = str(audit_id)
                log = client.get_file(str(audit_id))
                yield self.create_blob_message(log, meta={"mime_type": PDF_TYPE, "filename": f"audit-log-{audit_id}.pdf"})
            results.append(entry)

        yield self.create_json_message({"envelopeId": envelope_id, "status": envelope.get("status"), "documents": results})
        yield from envelope_variables(self, envelope)
        ids = ", ".join(entry["signedDocumentId"] for entry in results)
        yield self.create_text_message(
            f"Downloaded {len(results)} signed document(s) of envelope {envelope_id}. Signed document IDs: {ids}."
        )
