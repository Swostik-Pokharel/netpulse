"""Facts about the network you're on: interface, IPs, gateway, wifi name, DNS servers.

Everything here asks the OS (macOS or Linux) by running its own small commands
(`route`, `scutil`, `ip`...) and parsing the text. Every lookup is best effort:
if something can't be found it is None, never a crash.
"""

from __future__ import annotations

import re
import socket
import subprocess
import sys
from dataclasses import dataclass, field

IS_MAC = sys.platform == "darwin"
IPHONE_HOTSPOT_GATEWAY = "172.20.10.1"  # every iPhone Personal Hotspot uses this


@dataclass
class NetInfo:
    interface: str | None = None  # e.g. en0
    kind: str | None = None  # e.g. Wi-Fi, Ethernet
    ssid: str | None = None  # wifi network name
    local_ip: str | None = None
    gateway: str | None = None  # your router (or phone, on a hotspot)
    dns: list[str] = field(default_factory=list)

    @property
    def is_iphone_hotspot(self) -> bool:
        return self.gateway == IPHONE_HOTSPOT_GATEWAY


def run(cmd: list[str], timeout: float = 2.0) -> str:
    """Run a command and return its stdout, or "" if anything goes wrong."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


# ---------- parsers (pure functions, so they're easy to unit test) ----------

def parse_route_get(out: str) -> tuple[str | None, str | None]:
    """macOS `route -n get default` -> (gateway, interface)."""
    gw = re.search(r"^\s*gateway:\s*(\S+)", out, re.M)
    iface = re.search(r"^\s*interface:\s*(\S+)", out, re.M)
    return (gw.group(1) if gw else None, iface.group(1) if iface else None)


def parse_ip_route(out: str) -> tuple[str | None, str | None]:
    """Linux `ip route show default` -> (gateway, interface)."""
    m = re.search(r"default via (\S+) dev (\S+)", out)
    return (m.group(1), m.group(2)) if m else (None, None)


def parse_nameservers(out: str) -> list[str]:
    """Works for both `scutil --dns` and /etc/resolv.conf. Keeps order, drops repeats."""
    seen: list[str] = []
    for ip in re.findall(r"nameserver(?:\[\d+\])?\s*:?\s*([0-9a-fA-F.:]+)", out):
        if ip not in seen:
            seen.append(ip)
    return seen


def parse_hardware_ports(out: str, iface: str) -> str | None:
    """macOS `networksetup -listallhardwareports` -> the port name for iface ("Wi-Fi")."""
    for block in out.split("\n\n"):
        port = re.search(r"Hardware Port:\s*(.+)", block)
        dev = re.search(r"Device:\s*(\S+)", block)
        if port and dev and dev.group(1) == iface:
            return port.group(1).strip()
    return None


def parse_ssid(out: str) -> str | None:
    """macOS `ipconfig getsummary <iface>` -> SSID. Newer macOS hides it as <redacted>."""
    m = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.M)
    if not m or "redacted" in m.group(1):
        return None
    return m.group(1).strip()


# ---------- lookups ----------

def default_route() -> tuple[str | None, str | None]:
    if IS_MAC:
        return parse_route_get(run(["route", "-n", "get", "default"]))
    return parse_ip_route(run(["ip", "route", "show", "default"]))


def local_ip() -> str | None:
    # Trick: "connecting" a UDP socket sends no packet, but makes the OS pick
    # which of our IPs it would use to reach the internet. Then we just read it.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 53))
            return s.getsockname()[0]
    except OSError:
        return None


def dns_servers() -> list[str]:
    if IS_MAC:
        return parse_nameservers(run(["scutil", "--dns"]))
    try:
        with open("/etc/resolv.conf") as f:
            return parse_nameservers(f.read())
    except OSError:
        return []


def interface_kind(iface: str) -> str | None:
    if IS_MAC:
        return parse_hardware_ports(run(["networksetup", "-listallhardwareports"]), iface)
    if iface.startswith("wl"):
        return "Wi-Fi"
    if iface.startswith(("en", "eth")):
        return "Ethernet"
    return None


def wifi_ssid(iface: str) -> str | None:
    if IS_MAC:
        return parse_ssid(run(["ipconfig", "getsummary", iface]))
    return run(["iwgetid", "-r"]).strip() or None


def gather() -> NetInfo:
    gateway, iface = default_route()
    info = NetInfo(interface=iface, gateway=gateway, local_ip=local_ip(), dns=dns_servers())
    if iface:
        info.kind = interface_kind(iface)
        if info.kind == "Wi-Fi":
            info.ssid = wifi_ssid(iface)
    return info
