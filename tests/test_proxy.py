import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from app.core.config import AppSettings
from app.network import routing
from app.network.client import RoutingTransport, create_client
from app.network.routing import NetworkEnvironment, Route, RoutePlanner


def serve(status: int, body: bytes, seen: list[str] | None = None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if seen is not None:
                seen.append(self.path)
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class FixedPlanner(RoutePlanner):
    def __init__(self, routes):
        super().__init__()
        self.routes = routes

    def plan(self, mode, host, scheme, manual_proxy=""):
        routes = list(self.routes)
        remembered = self.remembered(mode, host)
        if remembered in routes:
            routes.remove(remembered)
            routes.insert(0, remembered)
        return routes


def client_with(planner: RoutePlanner) -> httpx.AsyncClient:
    transport = RoutingTransport(AppSettings(proxy_mode="auto"), planner)
    return httpx.AsyncClient(transport=transport, trust_env=False)


@pytest.mark.asyncio
async def test_manual_proxy_reaches_target_without_direct_dns():
    seen: list[str] = []
    server = serve(200, b"proxy-ok", seen)
    try:
        settings = AppSettings(proxy_mode="manual", proxy_url=f"http://127.0.0.1:{server.server_port}")
        async with create_client(settings) as client:
            response = await client.get("http://unresolvable.invalid/file")
        assert response.content == b"proxy-ok"
        assert seen == ["http://unresolvable.invalid/file"]
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.asyncio
async def test_direct_ignores_broken_environment_proxy(monkeypatch, http_server):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    async with create_client(AppSettings(proxy_mode="direct")) as client:
        response = await client.head(http_server + "/file")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_dead_proxy_fails_over_to_next_route_and_is_remembered(http_server):
    planner = FixedPlanner([Route("proxy", proxy="http://127.0.0.1:1"), Route("system")])
    async with client_with(planner) as client:
        response = await client.get(http_server + "/file")
    assert response.status_code == 200
    assert response.extensions["sdm_route"] == "system"
    assert planner.remembered("auto", "127.0.0.1") == Route("system")


@pytest.mark.asyncio
async def test_blocked_route_answer_fails_over(http_server):
    blocker = serve(403, b"filtered")
    try:
        planner = FixedPlanner([Route("proxy", proxy=f"http://127.0.0.1:{blocker.server_port}"), Route("system")])
        async with client_with(planner) as client:
            response = await client.get(http_server + "/file")
        assert response.status_code == 200
    finally:
        blocker.shutdown()
        blocker.server_close()


@pytest.mark.asyncio
async def test_every_route_refused_reports_first_answer():
    first, second = serve(403, b"first"), serve(451, b"second")
    try:
        planner = FixedPlanner([Route("proxy", proxy=f"http://127.0.0.1:{first.server_port}"),
                                Route("local", proxy=f"http://127.0.0.1:{second.server_port}")])
        async with client_with(planner) as client:
            response = await client.get("http://example.invalid/file")
        assert response.status_code == 403
        assert response.content == b"first"
    finally:
        for server in (first, second):
            server.shutdown()
            server.server_close()


def test_route_order_depends_on_host_and_vpn(monkeypatch):
    env = NetworkEnvironment(physical_address="192.168.1.5", default_address="10.8.0.2",
                             system_proxies={"https": "http://127.0.0.1:10809"}, local_proxies=["socks5h://127.0.0.1:7891"])
    monkeypatch.setattr(routing, "discover_environment", lambda: env)
    monkeypatch.setattr(routing, "proxy_bypass", lambda host: False)
    planner = RoutePlanner()
    iranian = planner.plan("auto", "edge17.82.ir.cdn.ir", "https")
    foreign = planner.plan("auto", "download.example.com", "https")
    assert [r.name for r in iranian] == ["bypass", "system", "proxy", "local"]
    assert iranian[0].local_address == "192.168.1.5"
    assert [r.name for r in foreign] == ["proxy", "system", "local", "bypass"]
    assert [r.name for r in planner.plan("direct", "example.com", "https")] == ["bypass", "system"]
    assert [r.name for r in planner.plan("auto", "127.0.0.1", "http")] == ["system"]


def test_no_vpn_means_no_bypass_route(monkeypatch):
    env = NetworkEnvironment(physical_address="192.168.1.5", default_address="192.168.1.5")
    monkeypatch.setattr(routing, "discover_environment", lambda: env)
    assert [r.name for r in RoutePlanner().plan("auto", "x.ir", "https")] == ["system"]


def test_manual_proxy_requires_address():
    with pytest.raises(ValueError):
        create_client(AppSettings(proxy_mode="manual"))


@pytest.mark.asyncio
async def test_stalled_server_fails_fast_instead_of_hanging():
    import socket
    import time

    from app.core.exceptions import MetadataError
    from app.network.metadata import MetadataResolver

    # Accepts TCP connections and never answers, like a filtered or dead host.
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(16)
    try:
        started = time.monotonic()
        async with create_client(AppSettings(proxy_mode="direct")) as client:
            with pytest.raises(MetadataError, match="did not answer within 2"):
                await MetadataResolver(client, deadline=2).resolve(f"http://127.0.0.1:{listener.getsockname()[1]}/file")
        assert time.monotonic() - started < 6
    finally:
        listener.close()


def test_stale_environment_never_blocks_requests(monkeypatch):
    import time

    planner = RoutePlanner()
    monkeypatch.setattr(routing, "discover_environment", lambda: NetworkEnvironment())
    planner.environment()
    planner._environment_at = 0  # make it stale

    def slow():
        time.sleep(1.5)
        return NetworkEnvironment()

    monkeypatch.setattr(routing, "discover_environment", slow)
    started = time.monotonic()
    planner.plan("auto", "example.com", "https")
    assert time.monotonic() - started < 0.3


def test_tls_context_works_without_certifi_bundle(monkeypatch):
    from app.network import client

    client.bundled_ssl_context.cache_clear()
    monkeypatch.setattr(client.certifi, "where", lambda: "Z:/missing/cacert.pem")
    try:
        context = client.bundled_ssl_context()
        assert context.cert_store_stats()["x509_ca"] > 0
    finally:
        client.bundled_ssl_context.cache_clear()


@pytest.mark.asyncio
async def test_link_check_retries_once_when_connecting_stalls():
    from app.network.metadata import MetadataResolver

    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "HEAD":
            return httpx.Response(405)
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectTimeout("stalled TLS handshake", request=request)
        return httpx.Response(206, headers={"Content-Range": "bytes 0-0/1000", "Content-Type": "audio/mpeg"}, content=b"x")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        metadata = await MetadataResolver(client).resolve("https://slow.example/song.mp3")
    assert metadata.total_size == 1000 and metadata.supports_ranges
    assert calls["n"] == 2


def test_old_default_connect_timeout_is_migrated(tmp_path):
    from app.database.engine import Database
    from app.database.repositories.settings import SettingsRepository
    from app.services.settings_service import SettingsService

    database = Database(tmp_path / "s.db")
    database.initialize()
    repository = SettingsRepository(database)
    repository.save(AppSettings(connect_timeout=15.0))
    assert SettingsService(repository).settings.connect_timeout == 30.0
    assert repository.load().connect_timeout == 30.0
    database.close()
