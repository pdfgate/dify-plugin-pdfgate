from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from tools.pdfgate_api import PdfGateError, client_for


class PdfGateProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        try:
            # GET /auth answers 200 for a valid key and does nothing else.
            client_for(credentials).request("GET", "/auth")
        except PdfGateError as exc:
            if exc.status in (401, 403):
                raise ToolProviderCredentialValidationError("PDFGate did not accept this API key.") from None
            raise ToolProviderCredentialValidationError(str(exc)) from None
