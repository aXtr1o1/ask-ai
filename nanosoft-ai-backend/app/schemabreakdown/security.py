"""Security helpers for Schema Breakdown request and response handling."""
from __future__ import annotations

import ipaddress
import socket
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


_SENSITIVE_PARTS = (
    "auth", "token", "secret", "password", "credential", "api_key",
    "apikey", "cookie",
)


def _is_sensitive_key(key: Any) -> bool:
    normalized = str(key).lower().replace("-", "_")
    return any(part in normalized for part in _SENSITIVE_PARTS)


def redact_secrets(value: Any) -> Any:
    """Return a JSON-safe copy with values under secret-like keys masked."""
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if _is_sensitive_key(key) else redact_secrets(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    return value


def sanitize_source(source: dict[str, Any] | None) -> dict[str, Any] | None:
    """Mask credentials in source configs before returning them to clients."""
    if source is None:
        return None

    safe = dict(source)
    config = source.get("connection_config")
    if isinstance(config, dict):
        safe_config = redact_secrets(config)
        if "path" in safe_config:
            safe_config["path"] = "[uploaded file]"
        url = safe_config.get("url")
        if isinstance(url, str):
            try:
                parts = urlsplit(url)
                query = [
                    (key, "[REDACTED]" if _is_sensitive_key(key) else value)
                    for key, value in parse_qsl(parts.query, keep_blank_values=True)
                ]
                safe_config["url"] = urlunsplit(
                    (
                        parts.scheme,
                        parts.netloc.rsplit("@", 1)[-1],
                        parts.path,
                        urlencode(query),
                        "",
                    )
                )
            except ValueError:
                safe_config["url"] = "[REDACTED]"
        safe["connection_config"] = safe_config
    return safe


def ensure_public_http_url(url: str) -> None:
    """Reject non-HTTP(S), credential-bearing, or non-public API destinations."""
    try:
        parts = urlsplit(url)
        hostname = parts.hostname
        port = parts.port  # Forces validation of malformed ports.
    except ValueError as exc:
        raise ValueError("API URL is invalid") from exc

    if parts.scheme.lower() not in {"http", "https"} or not hostname:
        raise ValueError("API URL must use http or https and include a hostname")
    if parts.username is not None or parts.password is not None:
        raise ValueError("API URL must not include embedded credentials")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("API URL port is invalid")

    try:
        literal = ipaddress.ip_address(hostname)
        addresses = [literal]
    except ValueError:
        try:
            results = socket.getaddrinfo(hostname, port or (443 if parts.scheme == "https" else 80))
        except socket.gaierror as exc:
            raise ValueError("API hostname could not be resolved") from exc
        addresses = [ipaddress.ip_address(result[4][0]) for result in results]

    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("API URL must resolve only to public IP addresses")
