"""The actual checks. Each one is small, has a short timeout, and returns a Result.

  gateway   -> ping your router (system `ping`, 1 packet). Is the wifi link alive?
  dns       -> send one DNS question straight to your DNS server. Can names resolve?
  internet  -> open a TCP connection to 1.1.1.1 and 8.8.8.8 on port 443. Real internet?
  web       -> fetch Apple's captive-portal page. Is a "log in to wifi" page in the way?
  public ip -> ask api.ipify.org what IP the internet sees us as.
"""

from __future__ import annotations

import os
import re
import socket
import struct
import subprocess
import time
import urllib.request
from dataclasses import dataclass

from .netinfo import IS_MAC

LOGIN_PAGE = "login page"  # Result.detail value meaning "a captive portal answered instead"


@dataclass
class Result:
    ok: bool
    ms: float | None = None  # how long it took, when that's meaningful
    detail: str = ""


def _ms_since(start: float) -> float:
    return (time.perf_counter() - start) * 1000


# ---------- gateway: ICMP ping via the system `ping` ----------
# Raw ICMP needs root in Python, but the `ping` binary is allowed to send it,
# so we just run it once and read the time out of its output.

def parse_ping_ms(out: str) -> float | None:
    m = re.search(r"time[=<]\s*([\d.]+)\s*ms", out)
    return float(m.group(1)) if m else None


def icmp_ping(host: str, timeout: float = 1.0) -> Result:
    wait = str(max(1, round(timeout)))
    flag = "-t" if IS_MAC else "-W"  # same meaning ("give up after N seconds"), different letter
    try:
        out = subprocess.run(
            ["ping", "-c", "1", flag, wait, host],
            capture_output=True, text=True, timeout=timeout + 1,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return Result(False, detail="no reply")
    ms = parse_ping_ms(out)
    return Result(True, ms) if ms is not None else Result(False, detail="no reply")


# ---------- internet: TCP connect time ----------
# A TCP handshake is one round trip, so its time is about the same as a ping.
# Port 443 (HTTPS) is almost never blocked, unlike ICMP on some networks.

def tcp_ping(host: str, port: int = 443, timeout: float = 1.0) -> Result:
    start = time.perf_counter()
    try:
        socket.create_connection((host, port), timeout=timeout).close()
    except socket.timeout:
        return Result(False, detail="timed out")
    except OSError as e:
        return Result(False, detail=(e.strerror or "failed").lower())
    return Result(True, _ms_since(start), f"{host}:{port}")


# ---------- dns: one hand-built DNS question over UDP ----------
# We talk to the DNS server ourselves instead of using socket.getaddrinfo(),
# because the OS caches answers: getaddrinfo can "work" while you're offline.

def build_dns_query(name: str, query_id: int) -> bytes:
    # Header: id, flags (0x0100 = "please recurse"), 1 question, 0 answers/authority/extra.
    header = struct.pack("!HHHHHH", query_id, 0x0100, 1, 0, 0, 0)
    # Name as length-prefixed labels: 6 "google" 3 "com" 0
    qname = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"
    return header + qname + struct.pack("!HH", 1, 1)  # type A, class IN


def dns_reply_ok(reply: bytes, query_id: int) -> bool:
    if len(reply) < 12:
        return False
    rid, flags, _, ancount = struct.unpack("!HHHH", reply[:8])
    rcode = flags & 0x000F  # 0 = no error
    return rid == query_id and rcode == 0 and ancount > 0


def dns_query(server: str, name: str = "google.com", timeout: float = 1.0) -> Result:
    query_id = int.from_bytes(os.urandom(2), "big")
    family = socket.AF_INET6 if ":" in server else socket.AF_INET
    start = time.perf_counter()
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            s.sendto(build_dns_query(name, query_id), (server, 53))
            reply, _ = s.recvfrom(512)
    except socket.timeout:
        return Result(False, detail="timed out")
    except OSError as e:
        return Result(False, detail=(e.strerror or "failed").lower())
    if not dns_reply_ok(reply, query_id):
        return Result(False, detail="bad answer")
    return Result(True, _ms_since(start), name)


# ---------- web: captive portal check ----------
# Apple's page always says "Success". A train/hotel/cafe wifi that wants you to
# log in intercepts the request and sends its own login page instead.

CAPTIVE_URL = "http://captive.apple.com/hotspot-detect.html"


def captive_check(timeout: float = 3.0) -> Result:
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(CAPTIVE_URL, timeout=timeout) as r:
            body = r.read(2048).decode(errors="replace")
    except Exception:
        return Result(False, detail="no response")
    if "Success" in body:
        return Result(True, _ms_since(start), "no login needed")
    return Result(False, detail=LOGIN_PAGE)


def public_ip(timeout: float = 3.0) -> str | None:
    try:
        with urllib.request.urlopen("https://api.ipify.org", timeout=timeout) as r:
            return r.read(64).decode().strip() or None
    except Exception:
        return None
