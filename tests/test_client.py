import pytest
import requests

from tests.conftest import API_KEY, LIVE, PDF, SANDBOX, FakeResponse
from tools.pdfgate_api import (
    PdfGateClient,
    PdfGateError,
    api_key_from,
    flag,
    json_value,
    margins,
    number,
    path_id,
)


def test_the_key_prefix_picks_the_server(api):
    assert PdfGateClient("test_x").base_url == SANDBOX
    assert PdfGateClient("live_x").base_url == LIVE


def test_json_and_file_answers(api):
    api.json({"id": "1"}).pdf()
    client = PdfGateClient(API_KEY)
    assert client.request("GET", "/document/1") == {"id": "1"}
    assert client.request("GET", "/file/1") == PDF
    assert api.last["headers"]["User-Agent"].startswith("dify-plugin-pdfgate/")


def test_an_error_carries_the_status_and_the_api_message(api):
    api.error(400, ["html must be a string", "url must be a URL address"])
    with pytest.raises(PdfGateError) as caught:
        PdfGateClient(API_KEY).request("POST", "/v1/generate/pdf", json_body={})
    assert caught.value.status == 400
    assert str(caught.value) == "PDFGate API error 400: html must be a string; url must be a URL address"


def test_an_error_without_json_uses_the_body_text(api):
    api.queue.append(FakeResponse(502, b"Bad Gateway", "text/html"))
    with pytest.raises(PdfGateError, match="502: Bad Gateway"):
        PdfGateClient(API_KEY).request("GET", "/auth")


def test_the_api_key_never_appears_in_an_error(api):
    api.error(401, f"Invalid key {API_KEY}")
    with pytest.raises(PdfGateError) as caught:
        PdfGateClient(API_KEY).request("GET", "/auth")
    assert API_KEY not in str(caught.value) and "[redacted]" in str(caught.value)

    api.fail(requests.ConnectionError(f"cannot connect with {API_KEY}"))
    with pytest.raises(PdfGateError) as caught:
        PdfGateClient(API_KEY).request("GET", "/auth")
    assert API_KEY not in str(caught.value)


def test_a_429_is_sent_again_after_the_wait_the_api_asks_for(api):
    api.error(429, "Too many requests", {"Retry-After": "3"}).error(429, "Too many requests").json({"ok": True})
    assert PdfGateClient(API_KEY).request("GET", "/auth") == {"ok": True}
    assert api.waits == [3, 2]
    assert len(api.calls) == 3


def test_a_long_retry_after_is_capped(api):
    api.error(429, "Too many requests", {"Retry-After": "600"}).json({"ok": True})
    PdfGateClient(API_KEY).request("GET", "/auth")
    assert api.waits == [30]


def test_a_429_that_does_not_stop_is_raised(api):
    for _ in range(3):
        api.error(429, "Too many requests")
    with pytest.raises(PdfGateError) as caught:
        PdfGateClient(API_KEY).request("GET", "/auth")
    assert caught.value.status == 429 and len(api.calls) == 3


def test_a_timeout_is_reported_in_plain_words(api):
    api.fail(requests.Timeout())
    with pytest.raises(PdfGateError, match="timed out after 60 seconds"):
        PdfGateClient(API_KEY).request("GET", "/auth")


def test_multipart_text_parts_are_written_as_the_api_expects(api):
    api.pdf()
    PdfGateClient(API_KEY).request(
        "POST", "/x", fields={"flag": True, "names": ["a", "b"], "n": 0.5, "skip": None, "empty": ""}, files=[]
    )
    assert api.form() == {"flag": "true", "names": '["a", "b"]', "n": "0.5"}


@pytest.mark.parametrize("key", ["", "abc", "Bearer test_x"])
def test_api_key_from_refuses_bad_keys(key):
    with pytest.raises(PdfGateError):
        api_key_from({"api_key": key})


def test_margin_shorthand():
    assert margins({"margin": "20mm"}) == {"top": "20mm", "right": "20mm", "bottom": "20mm", "left": "20mm"}
    assert margins({"margin": "20mm 15mm"}) == {"top": "20mm", "right": "15mm", "bottom": "20mm", "left": "15mm"}
    assert margins({"margin": "1in, 2in, 3in, 4in"}) == {"top": "1in", "right": "2in", "bottom": "3in", "left": "4in"}
    assert margins({"margin": "10px 20px 30px"}) == {"top": "10px", "right": "20px", "bottom": "30px", "left": "20px"}
    assert margins({}) is None and margins({"margin": " "}) is None
    for bad in ("wide", "10em", "1 2 3 4 5", "-5mm"):
        with pytest.raises(PdfGateError):
            margins({"margin": bad})


def test_parameter_readers():
    assert flag({"a": "true"}, "a") and flag({"a": 1}, "a") and not flag({"a": "false"}, "a")
    assert flag({}, "a", True) is True and flag({"a": None}, "a", True) is True
    assert number({"n": "0.3"}, "n", "N", 0, 1) == 0.3 and number({"n": 7.0}, "n", "N") == 7
    assert number({}, "n", "N") is None and number({"n": ""}, "n", "N") is None
    for bad, kwargs in (("x", {}), (2, {"maximum": 1}), (-1, {"minimum": 0}), (1.5, {"whole": True}), ("nan", {})):
        with pytest.raises(PdfGateError):
            number({"n": bad}, "n", "N", **kwargs)
    assert json_value({"j": '[{"a": 1}]'}, "j", "J", list) == [{"a": 1}]
    assert json_value({"j": {"a": 1}}, "j", "J", dict) == {"a": 1}
    assert json_value({"j": ""}, "j", "J", list) is None
    for bad in ("{not json", '{"a": 1}'):
        with pytest.raises(PdfGateError):
            json_value({"j": bad}, "j", "J", list)


def test_ids_cannot_change_the_request_path():
    assert path_id("6750a1b2c3d4e5f601234567", "The ID") == "6750a1b2c3d4e5f601234567"
    for bad in ("../auth", "a/b", "a?b=1", "a b", ""):
        with pytest.raises(PdfGateError):
            path_id(bad, "The ID")
