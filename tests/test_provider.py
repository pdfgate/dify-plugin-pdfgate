import pytest
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from provider.pdfgate import PdfGateProvider
from tests.conftest import API_KEY, LIVE, SANDBOX


def test_a_valid_sandbox_key_is_checked_against_the_sandbox(api):
    api.json({"authenticated": True})
    PdfGateProvider()._validate_credentials({"api_key": API_KEY})
    assert api.last["method"] == "GET" and api.last["url"] == f"{SANDBOX}/auth"
    assert api.last["headers"]["Authorization"] == f"Bearer {API_KEY}"


def test_a_live_key_is_checked_against_production(api):
    api.json({"authenticated": True})
    PdfGateProvider()._validate_credentials({"api_key": "live_abc"})
    assert api.last["url"] == f"{LIVE}/auth"


def test_a_refused_key_gives_a_plain_message(api):
    api.error(401, "Unauthorized")
    with pytest.raises(ToolProviderCredentialValidationError, match="did not accept this API key"):
        PdfGateProvider()._validate_credentials({"api_key": API_KEY})


@pytest.mark.parametrize("key", ["", "   ", "sk-123", None])
def test_a_missing_or_malformed_key_is_refused_without_a_request(api, key):
    with pytest.raises(ToolProviderCredentialValidationError):
        PdfGateProvider()._validate_credentials({"api_key": key})
    assert api.calls == []


def test_other_failures_are_reported(api):
    api.error(500, "Internal server error")
    with pytest.raises(ToolProviderCredentialValidationError, match="500"):
        PdfGateProvider()._validate_credentials({"api_key": API_KEY})
