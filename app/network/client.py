"""Configured asynchronous HTTP client factory with automatic route failover."""

from __future__ import annotations

import functools
import logging
import ssl
import time
from pathlib import Path

import certifi
import httpx

from app.core.config import AppSettings
from app.network.routing import PLANNER, Route, RoutePlanner

LOGGER = logging.getLogger(__name__)

# Answers that usually mean "this path is blocked", not "this file is gone":
# filtering pages, geo-blocks from Iranian CDNs seen through a VPN, rate limits
# per exit IP and edge errors.
FAILOVER_STATUSES = {403, 429, 451, 500, 502, 503, 504, 520, 521, 522, 523, 524, 525, 526}
FAILOVER_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, httpx.ProxyError, httpx.ReadTimeout,
                   httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError)
PROBE_CONNECT_TIMEOUT = 15.0
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)


@functools.cache
def bundled_ssl_context() -> ssl.SSLContext:
    """Root CAs from the Windows store (loaded offline by Python's ssl) plus the
    Mozilla bundle. Verification is pure CPU and never waits on the network."""
    context = ssl.create_default_context()
    bundle = Path(certifi.where())
    if bundle.is_file():
        context.load_verify_locations(cafile=str(bundle))
    return context


@functools.cache
def system_ssl_context() -> ssl.SSLContext:
    """Windows certificate store, for hosts signed by a CA only Windows knows
    (antivirus/corporate TLS inspection). Windows checks revocation online, which
    is slow or unreachable on filtered networks and runs on the event loop, so
    it is only a fallback."""
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


# Hosts whose certificate only verifies against the Windows store.
SYSTEM_TRUST_HOSTS: set[str] = set()


def is_certificate_error(error: BaseException) -> bool:
    return "CERTIFICATE_VERIFY_FAILED" in str(error) or isinstance(error.__cause__, ssl.SSLCertVerificationError)


class RoutingTransport(httpx.AsyncBaseTransport):
    """Sends each request over the best route and fails over to the next one."""

    def __init__(self, settings: AppSettings, planner: RoutePlanner = PLANNER) -> None:
        self.mode = settings.proxy_mode
        self.manual = settings.proxy_url
        self.planner = planner
        if self.mode == "manual" and not self.manual:
            raise ValueError("Enter a proxy address, or choose automatic/direct connection.")
        self._transports: dict[tuple[Route, bool], httpx.AsyncHTTPTransport] = {}

    def _transport(self, route: Route, system_trust: bool) -> httpx.AsyncHTTPTransport:
        key = (route, system_trust)
        if key not in self._transports:
            self._transports[key] = httpx.AsyncHTTPTransport(
                proxy=route.proxy, local_address=route.local_address, trust_env=False,
                verify=system_ssl_context() if system_trust else bundled_ssl_context(),
            )
        return self._transports[key]

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        routes = self.planner.plan(self.mode, host, request.url.scheme, self.manual)
        idempotent = request.method in {"GET", "HEAD", "OPTIONS"}
        if len(routes) == 1 or not idempotent:
            return await self._send(routes[0], request, host)

        fallback: httpx.Response | None = None
        last_error: Exception | None = None
        for position, route in enumerate(routes):
            final = position == len(routes) - 1
            attempt = request
            if not final:
                # Fail over quickly instead of waiting the full timeout on a dead path.
                timeout = dict(request.extensions.get("timeout", {}))
                if timeout.get("connect") is None or timeout["connect"] > PROBE_CONNECT_TIMEOUT:
                    timeout["connect"] = PROBE_CONNECT_TIMEOUT
                attempt = httpx.Request(request.method, request.url, headers=request.headers,
                                        extensions={**request.extensions, "timeout": timeout})
            try:
                response = await self._send(route, attempt, host)
            except FAILOVER_ERRORS as error:
                self.planner.forget(self.mode, host)
                last_error = error
                continue
            if response.status_code in FAILOVER_STATUSES and not final:
                LOGGER.info("%s via %s answered HTTP %s; trying another route", host, route.label, response.status_code)
                if fallback is None:
                    fallback = response
                else:
                    await response.aclose()
                continue
            if response.status_code in FAILOVER_STATUSES and fallback is not None:
                # Every route was refused; report what the preferred route said.
                await response.aclose()
                return fallback
            if fallback is not None:
                await fallback.aclose()
            return response
        if fallback is not None:
            return fallback
        assert last_error is not None
        raise last_error

    async def _send(self, route: Route, request: httpx.Request, host: str) -> httpx.Response:
        started = time.monotonic()
        system_trust = host in SYSTEM_TRUST_HOSTS
        try:
            try:
                response = await self._transport(route, system_trust).handle_async_request(request)
            except httpx.ConnectError as error:
                if system_trust or request.url.scheme != "https" or not is_certificate_error(error):
                    raise
                response = await self._transport(route, True).handle_async_request(request)
                SYSTEM_TRUST_HOSTS.add(host)
                LOGGER.info("%s is trusted only through the Windows certificate store", host)
        except Exception as error:
            # Always log: with a single route nothing else records why a request died.
            LOGGER.warning("%s %s via %s failed after %.1fs: %s: %s", request.method, host, route.label,
                           time.monotonic() - started, type(error).__name__, error,
                           exc_info=not isinstance(error, httpx.HTTPError))
            raise
        if response.status_code < 400:
            self.planner.remember(self.mode, host, route)
        response.extensions["sdm_route"] = route.name
        return response

    async def aclose(self) -> None:
        for transport in self._transports.values():
            await transport.aclose()


def create_client(settings: AppSettings, headers: dict[str, str] | None = None) -> httpx.AsyncClient:
    user_agent = settings.user_agent if settings.user_agent and not settings.user_agent.startswith("SDM/") else DEFAULT_USER_AGENT
    safe_headers = {"User-Agent": user_agent, "Accept": "*/*", "Accept-Encoding": "identity"}
    safe_headers.update(headers or {})
    timeout = httpx.Timeout(settings.read_timeout, connect=settings.connect_timeout)
    return httpx.AsyncClient(headers=safe_headers, timeout=timeout, follow_redirects=True,
                             max_redirects=15, transport=RoutingTransport(settings), trust_env=False)
