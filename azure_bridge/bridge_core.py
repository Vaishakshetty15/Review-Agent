from __future__ import annotations

import hmac
import threading
import time

import requests

_TOKEN_CACHE: dict = {}
_TOKEN_LOCK = threading.Lock()


def validate_ado_secret(provided: str | None, expected: str | None) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided, expected)


def _reset_token_cache() -> None:
    _TOKEN_CACHE.clear()


def get_databricks_token(host: str, client_id: str, client_secret: str,
                         *, now: float | None = None) -> str:
    now = time.time() if now is None else now
    with _TOKEN_LOCK:
        token = _TOKEN_CACHE.get("access_token")
        if token and now < _TOKEN_CACHE.get("expires_at", 0) - 60:
            return token
        resp = requests.post(
            f"{host.rstrip('/')}/oidc/v1/token",
            data={"grant_type": "client_credentials", "scope": "all-apis"},
            auth=(client_id, client_secret),
            timeout=(5, 15),
        )
        resp.raise_for_status()
        body = resp.json()
        _TOKEN_CACHE["access_token"] = body["access_token"]
        _TOKEN_CACHE["expires_at"] = now + int(body.get("expires_in", 3600))
        return _TOKEN_CACHE["access_token"]


def forward_to_app(app_url: str, token: str, review_secret: str,
                   body: bytes) -> tuple[int, str]:
    resp = requests.post(
        app_url,
        headers={
            "Authorization": f"Bearer {token}",
            "X-Review-Secret": review_secret,
            "Content-Type": "application/json",
        },
        data=body,
        timeout=(5, 30),
    )
    return resp.status_code, resp.text
