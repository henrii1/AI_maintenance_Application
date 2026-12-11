"""Read-only access to customer systems.

The extraction agent never gets a raw HTTP client. It gets this wrapper, which only sends GET or
HEAD requests to the hosts configured for that tenant's connection. Credentials should also be
read-only on the customer side (a display-only SAP technical user, a read-only Maximo API key);
this guard is a second line of defence, not the first.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

ALLOWED_METHODS = frozenset({"GET", "HEAD"})


class WriteRefused(Exception):
    pass


class ReadOnlyHttp:
    def __init__(self, tenant_id: str, allowed_hosts: set[str], send: Callable[..., Any]):
        if not allowed_hosts:
            raise ValueError("a connection needs at least one allowed host")
        self.tenant_id = tenant_id
        self.allowed_hosts = {h.lower() for h in allowed_hosts}
        self._send = send    # e.g. httpx.Client.request, with the tenant's credentials already set

    def request(self, method: str, url: str, **kwargs: Any) -> Any:
        m = method.upper()
        if m not in ALLOWED_METHODS:
            raise WriteRefused(f"{m} refused: extraction is read-only")
        host = (urlsplit(url).hostname or "").lower()
        if host not in self.allowed_hosts:
            raise WriteRefused(f"host {host or '?'} is not part of this tenant's connection")
        return self._send(m, url, **kwargs)

    def get(self, url: str, **kwargs: Any) -> Any:
        return self.request("GET", url, **kwargs)
