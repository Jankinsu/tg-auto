"""Explicit proxy configuration for Telethon."""
from __future__ import annotations
from urllib.parse import urlparse

def parse_proxy(url: str | None):
    if not url:
        return None
    try:
        import python_socks
        import socks
    except ImportError as exc:
        raise RuntimeError("Configured proxy requires python-socks[asyncio] and PySocks; run scripts/install.sh") from exc
    parsed = urlparse(url)
    types = {"socks5": socks.SOCKS5, "socks4": socks.SOCKS4, "http": socks.HTTP}
    if parsed.scheme not in types or not parsed.hostname or parsed.port is None:
        raise ValueError("TG_AUTO_PROXY must be socks5://host:port, socks4://host:port, or http://host:port")
    return (types[parsed.scheme], parsed.hostname, parsed.port, True,
            parsed.username, parsed.password)
