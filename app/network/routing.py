"""Network route discovery and per-host route selection.

A *route* is one way of reaching a server:

* ``system``  – the operating system's default path. When a full-tunnel VPN
  (WireGuard, OpenVPN, a TUN-mode v2ray client, ...) is connected this goes
  through the VPN.
* ``proxy``   – the Windows/environment proxy (v2rayN, Clash, ... in system-proxy
  mode) or the manual proxy from settings.
* ``bypass``  – bound to the physical adapter's address, so traffic leaves
  through the real Internet connection even while a full-tunnel VPN is up.
  Windows uses the strong host model, so binding the source address selects
  the interface. A VPN kill switch blocks it, which simply makes it fail over.
* ``local``   – a proxy port found on 127.0.0.1 (VPN clients that are running
  but not set as the system proxy).

In automatic mode SDM tries the routes in an order that suits the host (Iranian
hosts first without the VPN, foreign hosts first through it) and remembers the
one that worked, so Iranian CDNs that reject foreign IPs and foreign sites that
are filtered both download whether or not a VPN is switched on.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from urllib.request import getproxies, proxy_bypass

LOGGER = logging.getLogger(__name__)

# Ports used by common VPN/proxy clients: v2rayN, Clash/Mihomo, Nekoray/Hiddify,
# generic SOCKS. Only loopback is probed.
LOCAL_PROXY_PORTS: tuple[tuple[int, str], ...] = (
    (10808, "socks5h"), (10809, "http"), (7890, "http"), (7891, "socks5h"),
    (2080, "socks5h"), (2081, "http"), (12334, "http"), (1080, "socks5h"), (8086, "http"),
)
IRANIAN_SUFFIXES = (".ir", ".ایران")
ENVIRONMENT_TTL = 20.0
ROUTE_MEMORY_TTL = 15 * 60.0


@dataclass(frozen=True, slots=True)
class Route:
    name: str
    proxy: str | None = None
    local_address: str | None = None

    @property
    def label(self) -> str:
        if self.name == "bypass":
            return f"direct, bypassing VPN ({self.local_address})"
        if self.proxy:
            return f"{self.name} proxy {self.proxy}"
        return "system connection"


@dataclass(slots=True)
class NetworkEnvironment:
    physical_address: str | None = None
    default_address: str | None = None
    system_proxies: dict[str, str] = field(default_factory=dict)
    local_proxies: list[str] = field(default_factory=list)

    @property
    def vpn_active(self) -> bool:
        """True when the OS sends Internet traffic somewhere other than the physical adapter."""
        return bool(self.physical_address and self.default_address and self.physical_address != self.default_address)

    def as_dict(self) -> dict[str, object]:
        return {
            "vpn_active": self.vpn_active,
            "physical_address": self.physical_address,
            "default_address": self.default_address,
            "system_proxy": self.system_proxies.get("https") or self.system_proxies.get("http") or None,
            "local_proxies": list(self.local_proxies),
        }


def _physical_default_address() -> str | None:
    """Address of the adapter that owns a real (gateway) default route."""
    if sys.platform != "win32":
        return None
    try:
        output = subprocess.run(
            ["route", "print", "-4", "0.0.0.0"], capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    candidates: list[tuple[int, str]] = []
    for line in output.splitlines():
        parts = line.split()
        # destination netmask gateway interface metric; "On-link" is localized
        # but a real gateway is always an IPv4 address.
        if len(parts) == 5 and parts[0] == "0.0.0.0" and parts[1] == "0.0.0.0" and parts[4].isdigit():
            try:
                ipaddress.IPv4Address(parts[2])
                address = ipaddress.IPv4Address(parts[3])
            except ValueError:
                continue
            if not address.is_loopback and not address.is_link_local:
                candidates.append((int(parts[4]), str(address)))
    return min(candidates)[1] if candidates else None


def _default_source_address() -> str | None:
    """Source address the OS picks for Internet traffic; a UDP connect sends nothing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("1.1.1.1", 53))
            return str(probe.getsockname()[0])
    except OSError:
        return None


def _normalize_proxy(value: str) -> str:
    value = value.strip()
    if "://" not in value:
        value = "http://" + value
    # socks5h resolves names at the proxy, which matters for filtered DNS.
    return re.sub(r"^socks5://", "socks5h://", value)


def _system_proxies() -> dict[str, str]:
    try:
        return {scheme: _normalize_proxy(url) for scheme, url in getproxies().items() if scheme in {"http", "https", "all"} and url}
    except Exception:  # registry/environment parsing must never break downloads
        return {}


def _listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.15):
            return True
    except OSError:
        return False


def discover_environment() -> NetworkEnvironment:
    environment = NetworkEnvironment(
        physical_address=_physical_default_address(),
        default_address=_default_source_address(),
        system_proxies=_system_proxies(),
    )
    known = set(environment.system_proxies.values())
    for port, scheme in LOCAL_PROXY_PORTS:
        url = f"{scheme}://127.0.0.1:{port}"
        if url not in known and _listening(port):
            environment.local_proxies.append(url)
    return environment


def is_iranian_host(host: str) -> bool:
    host = host.lower().rstrip(".")
    return host.endswith(IRANIAN_SUFFIXES)


def _is_local_host(host: str) -> bool:
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_private or address.is_loopback or address.is_link_local


class RoutePlanner:
    """Process-wide cache of the environment and of the route that last worked per host."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._environment: NetworkEnvironment | None = None
        self._environment_at = 0.0
        self._refreshing = False
        self._memory: dict[tuple[str, str], tuple[Route, float]] = {}

    def environment(self, refresh: bool = False) -> NetworkEnvironment:
        with self._lock:
            current = self._environment
            stale = time.monotonic() - self._environment_at > ENVIRONMENT_TTL
            if current is not None and not refresh:
                # Never block a request (or the event loop) on discovery: serve
                # the cached view and refresh it in the background.
                if stale and not self._refreshing:
                    self._refreshing = True
                    threading.Thread(target=self._refresh, name="sdm-netenv", daemon=True).start()
                return current
        return self._refresh()

    def _refresh(self) -> NetworkEnvironment:
        try:
            environment = discover_environment()
        finally:
            with self._lock:
                self._refreshing = False
        with self._lock:
            changed = self._environment is None or self._environment.as_dict() != environment.as_dict()
            self._environment = environment
            self._environment_at = time.monotonic()
        if changed:
            LOGGER.info("Network environment: %s", environment.as_dict())
        return environment

    def plan(self, mode: str, host: str, scheme: str, manual_proxy: str = "") -> list[Route]:
        if mode == "manual":
            if not manual_proxy:
                raise ValueError("Enter a proxy address, or choose automatic/direct connection.")
            return [Route("proxy", proxy=_normalize_proxy(manual_proxy))]
        if _is_local_host(host):
            return [Route("system")]
        env = self.environment()
        system = Route("system")
        bypass = Route("bypass", local_address=env.physical_address) if env.vpn_active else None
        proxy_url = None if proxy_bypass(host) else (env.system_proxies.get(scheme) or env.system_proxies.get("all"))
        proxy = Route("proxy", proxy=proxy_url) if proxy_url else None
        local = [Route("local", proxy=url) for url in env.local_proxies]
        ordered: list[Route | None]
        if mode == "direct":
            # Without a proxy, and around a full-tunnel VPN when one is up; if
            # the VPN blocks untunneled traffic, fall back to the tunnel.
            ordered = [bypass, system]
        elif mode == "vpn":
            ordered = [proxy, system, *local]
        elif is_iranian_host(host):
            # Automatic: Iranian servers often refuse foreign (VPN) addresses.
            ordered = [bypass, system, proxy, *local]
        else:
            ordered = [proxy, system, *local, bypass]
        routes: list[Route] = []
        for route in ordered:
            if route and route not in routes:
                routes.append(route)
        remembered = self.remembered(mode, host)
        if remembered in routes:
            routes.remove(remembered)
            routes.insert(0, remembered)
        return routes

    def remembered(self, mode: str, host: str) -> Route | None:
        with self._lock:
            entry = self._memory.get((mode, host))
            if entry and time.monotonic() - entry[1] < ROUTE_MEMORY_TTL:
                return entry[0]
            return None

    def remember(self, mode: str, host: str, route: Route) -> None:
        with self._lock:
            previous = self._memory.get((mode, host))
            self._memory[(mode, host)] = (route, time.monotonic())
        if not previous or previous[0] != route:
            LOGGER.info("Using %s for %s", route.label, host)

    def forget(self, mode: str, host: str) -> None:
        with self._lock:
            self._memory.pop((mode, host), None)

    def reset(self) -> None:
        with self._lock:
            self._memory.clear()
            self._environment = None


PLANNER = RoutePlanner()
