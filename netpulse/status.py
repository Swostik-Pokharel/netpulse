"""Everything we know right now (State), and the one-word answer (verdict).

Pure logic, no printing and no network, so it's easy to test.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from .netinfo import NetInfo
from .probes import LOGIN_PAGE, Result

HISTORY = 120  # internet samples kept for the dot graph (2 per column; the graph is at most ~30 columns)
SLOW_MS = 300
FLAKY_LOSS = 0.3

# verdict colours, used by ui.py
GOOD, WARN, BAD, WAIT = "good", "warn", "bad", "wait"


@dataclass
class State:
    net: NetInfo = field(default_factory=NetInfo)
    gateway: Result | None = None
    dns: Result | None = None
    internet: Result | None = None
    web: Result | None = None  # captive-portal check, refreshed in the background
    public_ip: str | None = None
    history: deque = field(default_factory=lambda: deque(maxlen=HISTORY))  # ms or None (lost)
    sent: int = 0
    lost: int = 0
    all_ms: list = field(default_factory=list)
    stable_since: float | None = None  # monotonic time of the first reply since the last lost packet

    def record(self, r: Result, now: float | None = None) -> None:
        """Add one internet sample to the stats."""
        now = time.monotonic() if now is None else now
        self.internet = r
        self.sent += 1
        if r.ok and r.ms is not None:
            self.history.append(r.ms)
            self.all_ms.append(r.ms)
            if self.stable_since is None:
                self.stable_since = now
        else:
            self.lost += 1
            self.history.append(None)
            self.stable_since = None  # streak broken

    @property
    def recent_loss(self) -> float:
        recent = list(self.history)[-10:]
        return sum(x is None for x in recent) / len(recent) if recent else 0.0


@dataclass
class Verdict:
    label: str
    tone: str  # GOOD / WARN / BAD / WAIT
    hint: str

    @property
    def online(self) -> bool:
        return self.tone == GOOD or self.label == "SLOW"


def verdict(s: State) -> Verdict:
    """Read the checks top to bottom like a person would and say what's wrong first."""
    if not s.net.local_ip or not s.net.gateway:
        return Verdict("NO NETWORK", BAD, "not connected to any wifi or cable")
    if s.internet is None:
        return Verdict("CHECKING", WAIT, "sowing the first checks…")

    portal = s.web is not None and not s.web.ok and s.web.detail == LOGIN_PAGE
    if portal:
        return Verdict("LOGIN NEEDED", WARN, "wifi wants you to sign in: open a browser")

    if not s.internet.ok:
        if s.gateway is not None and not s.gateway.ok:
            return Verdict("OFFLINE", BAD, "can't reach the router: weak signal or hotspot asleep")
        return Verdict("OFFLINE", BAD, "wifi is up, but no internet behind it")

    if s.dns is not None and not s.dns.ok:
        return Verdict("DNS BROKEN", WARN, "internet is up, but names won't resolve")

    if s.recent_loss >= FLAKY_LOSS:
        return Verdict("SLOW", WARN, f"losing {s.recent_loss:.0%} of packets: patchy signal")
    if s.internet.ms is not None and s.internet.ms >= SLOW_MS:
        return Verdict("SLOW", WARN, "connected, but replies are slow")

    if s.internet.ms is not None and s.internet.ms >= 150:
        return Verdict("ONLINE", GOOD, "online, a bit sluggish")
    return Verdict("ONLINE", GOOD, "all green, go")
