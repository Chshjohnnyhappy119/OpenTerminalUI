from __future__ import annotations

import asyncio
import ipaddress
import os
import socket
from typing import Any
from urllib.parse import urlparse

import aiohttp
from sqlalchemy.orm import Session

from backend.api.routes.notifications import create_notification


def _is_unsafe_address(raw: str) -> bool:
    address = ipaddress.ip_address(raw)
    return any((
        address.is_private,
        address.is_loopback,
        address.is_link_local,
        address.is_multicast,
        address.is_reserved,
        address.is_unspecified,
    ))


def _resolve_public_addresses(hostname: str, port: int) -> set[str]:
    addresses = {item[4][0] for item in socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)}
    if not addresses or any(_is_unsafe_address(item) for item in addresses):
        raise ValueError("Webhook destination resolves to a non-public address")
    return addresses


class _PinnedResolver(aiohttp.abc.AbstractResolver):
    """Resolve a validated hostname only to the addresses checked above."""

    def __init__(self, hostname: str, addresses: set[str]) -> None:
        self._hostname = hostname
        self._addresses = addresses

    async def resolve(self, host: str, port: int = 0, family: int = socket.AF_INET) -> list[dict[str, Any]]:
        if host.lower() != self._hostname.lower():
            raise OSError("Unexpected webhook hostname")
        return [
            {
                "hostname": host,
                "host": address,
                "port": port,
                "family": socket.AF_INET6 if ipaddress.ip_address(address).version == 6 else socket.AF_INET,
                "proto": socket.IPPROTO_TCP,
                "flags": socket.AI_NUMERICHOST,
            }
            for address in sorted(self._addresses)
        ]

    async def close(self) -> None:
        return None


async def validate_webhook_url(url: str) -> tuple[str, set[str]]:
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Webhook URL must be credential-free HTTPS")
    if parsed.port not in (None, 443):
        raise ValueError("Webhook URL must use port 443")
    allowed = {item.strip().lower() for item in os.getenv("OPENTERMINALUI_WEBHOOK_ALLOWED_HOSTS", "").split(",") if item.strip()}
    env = os.getenv("OPENTERMINALUI_ENV", "development").strip().lower()
    if env not in {"dev", "development", "local", "test", "testing"} and not allowed:
        raise ValueError("Production webhooks require OPENTERMINALUI_WEBHOOK_ALLOWED_HOSTS")
    if allowed and parsed.hostname.lower() not in allowed:
        raise ValueError("Webhook hostname is not allowlisted")
    addresses = await asyncio.to_thread(_resolve_public_addresses, parsed.hostname, 443)
    return parsed.hostname, addresses


async def _post_json(url: str, payload: dict[str, Any], timeout_seconds: float = 10.0) -> None:
    hostname, addresses = await validate_webhook_url(url)
    resolver = _PinnedResolver(hostname, addresses)
    connector = aiohttp.TCPConnector(resolver=resolver)
    async with aiohttp.ClientSession(connector=connector, trust_env=False) as session:
        async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=timeout_seconds), allow_redirects=False) as response:
            response.raise_for_status()


async def deliver_in_app(db: Session, alert: Any, message: str) -> None:
    create_notification(
        db=db,
        user_id=str(getattr(alert, "user_id", "1")),
        type="alert",
        title=f"Alert: {getattr(alert, 'symbol', 'UNKNOWN')}",
        body=message,
        ticker=str(getattr(alert, "symbol", "")).split(":")[-1] or None,
        action_url="/equity/alerts",
        priority="high",
    )


async def deliver_webhook(url: str, payload: dict[str, Any]) -> None:
    await _post_json(url, payload, timeout_seconds=10.0)


async def deliver_telegram(token: str, chat_id: str, message: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    await _post_json(url, {"chat_id": chat_id, "text": message, "parse_mode": "HTML"}, timeout_seconds=10.0)


async def deliver_discord(webhook_url: str, message: str) -> None:
    await _post_json(webhook_url, {"content": message}, timeout_seconds=10.0)


async def deliver_alert(alert: Any, message: str, db: Session | None = None) -> None:
    config = getattr(alert, "delivery_config", None) or {}
    channels = getattr(alert, "delivery_channels", None) or ["in_app"]

    for channel in channels:
        try:
            if channel == "in_app" and db is not None:
                await deliver_in_app(db, alert, message)
            elif channel == "webhook" and config.get("webhook_url"):
                await deliver_webhook(
                    str(config["webhook_url"]),
                    {
                        "alert_id": getattr(alert, "id", None),
                        "symbol": getattr(alert, "symbol", None),
                        "message": message,
                    },
                )
            elif channel == "telegram" and config.get("telegram_token") and config.get("telegram_chat_id"):
                await deliver_telegram(str(config["telegram_token"]), str(config["telegram_chat_id"]), message)
            elif channel == "discord" and config.get("discord_webhook_url"):
                await deliver_discord(str(config["discord_webhook_url"]), message)
        except Exception as exc:  # pragma: no cover
            print(f"Delivery failed for {channel}: {exc}")
