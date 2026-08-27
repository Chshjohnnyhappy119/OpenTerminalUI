from __future__ import annotations

import socket

import pytest
from fastapi.testclient import TestClient

from backend.alerts.delivery import validate_webhook_url
from backend.auth.deps import auth_exempt_path
from backend.main import app
from backend.shared.db import init_db


def test_api_v1_scripting_is_not_auth_exempt() -> None:
    assert auth_exempt_path("/api/v1/execute/python") is False
    assert auth_exempt_path("/api/v1/quote/AAPL") is True
    assert auth_exempt_path("/api/v1/portfolio-evil") is False


@pytest.mark.asyncio
async def test_webhook_rejects_private_dns_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENTERMINALUI_ENV", "development")
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))],
    )

    with pytest.raises(ValueError, match="non-public"):
        await validate_webhook_url("https://hooks.example.com/notify")


@pytest.mark.asyncio
async def test_production_webhook_requires_exact_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENTERMINALUI_ENV", "production")
    monkeypatch.setenv("OPENTERMINALUI_WEBHOOK_ALLOWED_HOSTS", "hooks.example.com")
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )

    await validate_webhook_url("https://hooks.example.com/notify")
    with pytest.raises(ValueError, match="allowlisted"):
        await validate_webhook_url("https://attacker.example/notify")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "http://hooks.example.com/notify",
        "https://user:pass@hooks.example.com/notify",
        "https://hooks.example.com:8443/notify",
    ],
)
async def test_webhook_rejects_unsafe_url_forms(url: str) -> None:
    with pytest.raises(ValueError):
        await validate_webhook_url(url)


def test_viewer_cannot_mutate_plugins() -> None:
    init_db()
    client = TestClient(app)
    email = "plugin-viewer-security@example.com"
    password = "StrongPass123!"
    client.post("/api/auth/register", json={"email": email, "password": password})
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.post("/api/plugins/does-not-exist/enable", headers=headers)
    assert response.status_code == 403
