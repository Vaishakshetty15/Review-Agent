import pytest
import responses

import bridge_core
from bridge_core import validate_ado_secret, get_databricks_token

TOKEN_URL = "https://wk.example.net/oidc/v1/token"


@pytest.fixture(autouse=True)
def _clear_cache():
    bridge_core._reset_token_cache()
    yield
    bridge_core._reset_token_cache()


def test_validate_ado_secret_accepts_match():
    assert validate_ado_secret("abc", "abc") is True


def test_validate_ado_secret_rejects_mismatch_and_missing():
    assert validate_ado_secret("abc", "xyz") is False
    assert validate_ado_secret(None, "abc") is False
    assert validate_ado_secret("abc", None) is False


@responses.activate
def test_get_token_mints_via_client_credentials():
    responses.add(responses.POST, TOKEN_URL,
                  json={"access_token": "tok1", "expires_in": 3600}, status=200)
    tok = get_databricks_token("https://wk.example.net", "cid", "csec", now=1000)
    assert tok == "tok1"
    req = responses.calls[0].request
    assert "grant_type=client_credentials" in req.body
    assert "scope=all-apis" in req.body
    assert req.headers["Authorization"].startswith("Basic ")  # client_id:secret


@responses.activate
def test_get_token_caches_within_validity():
    responses.add(responses.POST, TOKEN_URL,
                  json={"access_token": "tok1", "expires_in": 3600}, status=200)
    get_databricks_token("https://wk.example.net", "cid", "csec", now=1000)
    tok2 = get_databricks_token("https://wk.example.net", "cid", "csec", now=1500)
    assert tok2 == "tok1"
    assert len(responses.calls) == 1   # cached: no second mint


@responses.activate
def test_get_token_refreshes_after_expiry():
    responses.add(responses.POST, TOKEN_URL,
                  json={"access_token": "tok1", "expires_in": 3600}, status=200)
    responses.add(responses.POST, TOKEN_URL,
                  json={"access_token": "tok2", "expires_in": 3600}, status=200)
    get_databricks_token("https://wk.example.net", "cid", "csec", now=1000)
    tok2 = get_databricks_token("https://wk.example.net", "cid", "csec", now=1000 + 3600)
    assert tok2 == "tok2"
    assert len(responses.calls) == 2


@responses.activate
def test_get_token_raises_on_oidc_error():
    responses.add(responses.POST, TOKEN_URL, status=401, json={"error": "bad"})
    with pytest.raises(Exception):
        get_databricks_token("https://wk.example.net", "cid", "csec", now=1000)


from bridge_core import forward_to_app

APP_URL = "https://app.example.net/api/webhook"


@responses.activate
def test_forward_attaches_auth_and_secret_and_passes_body():
    responses.add(responses.POST, APP_URL, json={"status": "accepted"}, status=202)
    status, text = forward_to_app(APP_URL, "tok1", "rev-secret", b'{"resource":{}}')
    assert status == 202
    req = responses.calls[0].request
    assert req.headers["Authorization"] == "Bearer tok1"
    assert req.headers["X-Review-Secret"] == "rev-secret"
    assert req.body == b'{"resource":{}}'   # body passed through unchanged


@responses.activate
def test_forward_returns_app_status_verbatim():
    responses.add(responses.POST, APP_URL, body="bad request", status=400)
    status, text = forward_to_app(APP_URL, "tok1", "rev-secret", b"{}")
    assert status == 400
    assert text == "bad request"
