"""Turns a State into a few lines of coloured text. Compact, solarpunk-flavoured.

  ☀ ONLINE  18 ms · all green, go                         netpulse
  ▅▇▇▆▇▇▅▇▇▆×▇▇▇▆▇▇▇▅▆▇▇▇▇▆▅▇▇▇▆▇▇▇▅▆▇▇▇▅▃▂▅▇▇▆......
  ⌂ router 4 ms · ◈ dns 24 ms · ⇅ internet 18 ms · ✿ web ok
  Wi-Fi en0 · 192.168.1.117 → 192.168.1.1 · dns 127.0.2.2 · public 1.2.3.4
  ✿ stable 2m 13s · 42 sent · 0% loss · 9/21/88 ms

No dependencies, just ANSI escape codes. A code like "\x1b[38;5;114m" tells the
terminal "switch to colour 114 of the 256-colour palette". The terminal doesn't
show it, so whenever we measure a line's width we strip those codes out first.
"""

from __future__ import annotations

import re
import time

from .probes import Result
from .status import BAD, GOOD, WAIT, WARN, State, verdict

ANSI = re.compile(r"\x1b\[[0-9;]*m")

# ---------- theme: a solarpunk palette (256-colour codes) ----------
LEAF = "38;5;114"   # fresh green: healthy
MOSS = "38;5;107"   # olive green: fine
SUN = "38;5;221"    # warm gold: warning / slow
CLAY = "38;5;173"   # terracotta: broken
SAGE = "38;5;108"   # muted green-grey: labels, quiet text
BOLD = "1;"

TONE_COLOR = {GOOD: LEAF, WARN: SUN, BAD: CLAY, WAIT: SAGE}
SKY = {  # one sky symbol per verdict (single-width Unicode, not emoji: emoji widths vary)
    "ONLINE": "☀", "SLOW": "☼", "LOGIN NEEDED": "☂", "DNS BROKEN": "❦",
    "OFFLINE": "☁", "NO NETWORK": "☾", "CHECKING": "✧",
}
CHECK_ICONS = {"router": "⌂", "dns": "◈", "internet": "⇅", "web": "✿"}
SEP = " · "


class Style:
    """paint("text", LEAF) -> green text, or plain text when colour is off."""

    def __init__(self, enabled: bool):
        self.enabled = enabled

    def __call__(self, text: str, code: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.enabled and text else text


# ---------- measuring and fitting text ----------

def visible_len(s: str) -> int:
    return len(ANSI.sub("", s))


def pad(s: str, width: int) -> str:
    return s + " " * max(0, width - visible_len(s))


def clip(s: str, width: int) -> str:
    """Cut a coloured string to `width` visible characters without breaking colour codes."""
    if visible_len(s) <= width:
        return s
    out, seen = [], 0
    for token in re.split(r"(\x1b\[[0-9;]*m)", s):
        if token.startswith("\x1b["):
            out.append(token)
        else:
            out.append(token[: width - seen])
            seen += len(out[-1])
    return "".join(out) + "\x1b[0m"


def chips(items: list[str], width: int, sep: str) -> list[str]:
    """Join items with `sep`, starting a new line whenever the next one wouldn't fit."""
    lines, cur = [], ""
    for item in filter(None, items):
        candidate = cur + sep + item if cur else item
        if cur and visible_len(candidate) > width:
            lines.append(cur)
            cur = item
        else:
            cur = candidate
    return lines + [cur] if cur else lines


# ---------- formatting values ----------

def fmt_ms(ms: float | None) -> str:
    if ms is None:
        return "—"
    return f"{ms:.0f} ms" if ms >= 10 else f"{ms:.1f} ms"


def fmt_duration(secs: float) -> str:
    secs = int(secs)
    if secs < 60:
        return f"{secs}s"
    if secs < 3600:
        return f"{secs // 60}m {secs % 60:02d}s"
    return f"{secs // 3600}h {secs % 3600 // 60:02d}m"


def latency_color(ms: float | None) -> str:
    if ms is None:
        return CLAY
    return LEAF if ms < 100 else SUN if ms < 300 else CLAY


# ---------- the garden ----------
# Each sample is a plant. Fast reply -> tall green stalk. Slow -> short gold sprout.
# Lost packet -> a terracotta ×. Empty soil (no sample yet) -> a quiet dot.
# Taller = healthier, so a good connection looks like a lush meadow.

STALKS = "▁▂▃▄▅▆▇█"
GROWTH = [(20, 7), (40, 6), (70, 5), (100, 4), (150, 3), (250, 2), (400, 1)]  # (under ms, height)


def plant_height(ms: float) -> int:
    for limit, height in GROWTH:
        if ms < limit:
            return height
    return 0


def garden(samples: list, paint: Style, width: int) -> str:
    samples = samples[-width:]
    out = []
    for ms in samples:
        if ms is None:
            out.append(paint("×", BOLD + CLAY))
            continue
        h = plant_height(ms)
        color = LEAF if h >= 5 else MOSS if h >= 3 else SUN if h >= 1 else CLAY
        out.append(paint(STALKS[h], color))
    soil = paint("." * (width - len(samples)), "38;5;239")
    return "".join(out) + soil


# ---------- the lines ----------

def check_chip(name: str, r: Result | None, paint: Style) -> str:
    icon = CHECK_ICONS[name]
    if r is None:
        return paint(f"{icon} {name} …", SAGE)
    if not r.ok:
        return paint(f"{icon} {name} ✕ {r.detail or 'failed'}", CLAY)
    value = paint(fmt_ms(r.ms), latency_color(r.ms)) if name != "web" else paint("ok", LEAF)
    return paint(icon, LEAF) + " " + paint(name, SAGE) + " " + value


def info_chips(s: State, paint: Style) -> list[str]:
    n = s.net
    dim = lambda t: paint(t, SAGE)  # noqa: E731
    where = None
    if n.interface:
        where = f"{n.kind or 'net'} {dim(n.interface)}"
        if n.ssid:
            where = f"{n.kind} “{n.ssid}” {dim(n.interface)}"
    return [
        where,
        paint("iPhone hotspot", SUN) if n.is_iphone_hotspot else None,
        f"{n.local_ip} {dim('→')} {n.gateway}" if n.local_ip and n.gateway else None,
        f"{dim('dns')} {n.dns[0]}" if n.dns and n.dns[0] != n.gateway else None,  # skip if same as router
        f"{dim('public')} {s.public_ip}" if s.public_ip else None,
    ]


def stats_chips(s: State, paint: Style, now: float) -> list[str]:
    items = []
    if s.stable_since is not None and s.sent > 1:
        items.append(paint("✿", LEAF) + " " + paint(f"stable {fmt_duration(now - s.stable_since)}", SAGE))
    loss = s.lost / s.sent if s.sent else 0
    items.append(paint(f"{s.sent} sent", SAGE))
    items.append(paint(f"{loss:.0%} loss", CLAY if loss >= 0.1 else SAGE))
    if s.all_ms:
        avg = sum(s.all_ms) / len(s.all_ms)
        items.append(paint(f"{min(s.all_ms):.0f}/{avg:.0f}/{max(s.all_ms):.0f} ms", SAGE))
    return items


def render(s: State, paint: Style, width: int = 80, live: bool = True, now: float | None = None) -> list[str]:
    now = time.monotonic() if now is None else now
    width = max(30, min(width, 80)) - 1  # leave the last column free: some terminals wrap early
    v = verdict(s)
    color = TONE_COLOR[v.tone]

    # 1: sky + verdict + latency + hint, "netpulse" on the right if there's room
    ms = s.internet.ms if (s.internet and s.internet.ok) else None
    head = paint(f"{SKY[v.label]} {v.label}", BOLD + color)
    if ms is not None:
        head += "  " + paint(fmt_ms(ms), BOLD + latency_color(ms))
    head += paint(" · " + v.hint, SAGE)
    brand = paint("netpulse", SAGE)
    if visible_len(head) + 2 + len("netpulse") <= width:
        head = pad(head, width - len("netpulse")) + brand

    lines = [head]
    if live:
        lines.append(garden(list(s.history), paint, width))
    checks = [
        check_chip("router", s.gateway, paint),
        check_chip("dns", s.dns, paint),
        check_chip("internet", s.internet, paint),
        check_chip("web", s.web, paint),
    ]
    dot = paint(SEP, SAGE)
    lines += chips(checks, width, dot)
    lines += chips(info_chips(s, paint), width, dot)
    if live and s.sent:
        lines += chips(stats_chips(s, paint, now), width, dot)
    return [clip(line, width) for line in lines]


def stats_line(s: State) -> str:
    """Plain ping-style summary for after you quit: 42 sent · 2% loss · min/avg/max 9/21/88 ms"""
    loss = s.lost / s.sent if s.sent else 0
    out = f"{s.sent} sent · {loss:.0%} loss"
    if s.all_ms:
        avg = sum(s.all_ms) / len(s.all_ms)
        out += f" · min/avg/max {min(s.all_ms):.0f}/{avg:.0f}/{max(s.all_ms):.0f} ms"
    return out
