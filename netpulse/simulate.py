"""Fake network situations, so you can see what the UI looks like without breaking your wifi.

`netpulse --simulate` plays every scenario in turn; `netpulse --simulate lost` plays one.
Nothing here touches the network: each scenario builds a State by hand and, on every tick,
records one made-up internet sample, exactly like a real check would.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Callable

from .netinfo import IPHONE_HOTSPOT_GATEWAY, NetInfo
from .probes import LOGIN_PAGE, Result
from .status import State

HOME = NetInfo(interface="en0", kind="Wi-Fi", ssid="home", local_ip="192.168.1.42",
               gateway="192.168.1.1", dns=["1.1.1.1"])
HOTSPOT = NetInfo(interface="en0", kind="Wi-Fi", ssid="My iPhone", local_ip="172.20.10.4",
                  gateway=IPHONE_HOTSPOT_GATEWAY, dns=[IPHONE_HOTSPOT_GATEWAY])
CAFE = NetInfo(interface="en0", kind="Wi-Fi", ssid="Cafe_Free_WiFi", local_ip="10.0.4.17",
               gateway="10.0.4.1", dns=["10.0.4.1"])
NOTHING = NetInfo()  # no interface, no IP: wifi off

# A sample is ms (a reply) or None (lost). A pattern turns (tick number, rng) into one sample.
Pattern = Callable[[int, random.Random], "float | None"]


def around(lo: float, hi: float, loss: float = 0.0) -> Pattern:
    """Replies between lo and hi ms, losing `loss` of them."""
    return lambda i, rng: None if rng.random() < loss else rng.uniform(lo, hi)


def dropout(i: int, rng: random.Random) -> float | None:
    """Healthy, then a few seconds of nothing, then healthy again (a tunnel on the train)."""
    return None if 8 <= i % 20 < 13 else rng.uniform(15, 35)


def worsening(i: int, rng: random.Random) -> float | None:
    """Starts fast and slowly gets worse: walking away from the router."""
    base = 15 * 1.15 ** i
    return None if rng.random() < min(0.4, i / 50) else rng.uniform(base, base * 1.5)


@dataclass
class Scenario:
    name: str
    title: str
    net: NetInfo
    pattern: Pattern
    gateway: Result | None = None  # None = keep in step with the internet sample
    dns: Result | None = None
    web: Result | None = field(default_factory=lambda: Result(True))  # captive check passes
    public_ip: str | None = "203.0.113.7"
    history: int = 200  # samples recorded before the first frame, so the graph starts full

    def start(self, rng: random.Random, now: float) -> State:
        s = State(net=self.net, public_ip=self.public_ip, web=self.web)
        for i in range(-self.history, 0):  # pretend we've been running for a while
            self.tick(s, i, rng, now + i)
        return s

    def tick(self, s: State, i: int, rng: random.Random, now: float) -> None:
        if not self.net.gateway:  # no network: nothing to measure
            s.internet = Result(False, detail="no route")
            return
        ms = self.pattern(i, rng)
        s.record(Result(True, ms) if ms is not None else Result(False, detail="timed out"), now=now)
        s.gateway = self.gateway or (Result(True, rng.uniform(2, 6)) if ms is not None else Result(True, 4.1))
        s.dns = self.dns or Result(True, rng.uniform(8, 25))


SCENARIOS = [
    Scenario("fast", "fast home wifi", HOME, around(9, 28)),
    Scenario("sluggish", "online, but a bit sluggish", HOME, around(150, 210)),
    Scenario("slow", "slow: replies take 300+ ms", HOME, around(300, 520)),
    Scenario("patchy", "patchy signal: 35% of packets lost", CAFE, around(40, 140, loss=0.35)),
    Scenario("worsening", "walking away from the router", HOME, worsening, history=0),
    Scenario("dropout", "a tunnel: drops out, comes back", HOTSPOT, dropout),
    Scenario("hotspot", "iPhone hotspot on 4G", HOTSPOT, around(35, 95)),
    Scenario("lost", "wifi up, internet gone (router still answers)", HOME, around(0, 0, loss=1)),
    Scenario("router", "weak signal: even the router is gone", HOTSPOT, around(0, 0, loss=1),
             gateway=Result(False, detail="no reply"), dns=Result(False, detail="timed out"), public_ip=None),
    Scenario("login", "café wifi wants you to log in", CAFE, around(20, 45),
             web=Result(False, detail=LOGIN_PAGE)),
    Scenario("dns", "internet up, DNS broken", HOME, around(15, 30), dns=Result(False, detail="timed out")),
    Scenario("nonet", "no network: wifi off", NOTHING, around(0, 0), web=None, public_ip=None, history=0),
    Scenario("checking", "just started: first checks running", HOME, around(0, 0), web=None,
             public_ip=None, history=0),
]
BY_NAME = {sc.name: sc for sc in SCENARIOS}


def frames(names: list[str], ticks: int, seed: int = 1):
    """Yield (caption, State) once per tick, for each scenario in turn."""
    rng = random.Random(seed)  # seeded: the same "random" network every run
    for n, name in enumerate(names, 1):
        sc = BY_NAME[name]
        s = sc.start(rng, time.monotonic())
        for i in range(ticks):
            if sc.name != "checking":  # "checking" stays in its first-moment state
                sc.tick(s, i, rng, time.monotonic())
            yield f"simulation {n}/{len(names)} · {sc.name}: {sc.title}", s
