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

import math
import re
import time

from .probes import Result
from .status import BAD, State, verdict

ANSI = re.compile(r"\x1b\[[0-9;]*m")

# ---------- theme: a solarpunk palette (256-colour codes) ----------
LEAF = "38;5;114"   # fresh green: healthy
SUN = "38;5;221"    # warm gold: warning / slow
CLAY = "38;5;173"   # terracotta: broken
SAGE = "38;5;108"   # muted green-grey: labels, quiet text
BOLD = "1;"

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
    secs = max(0, int(secs))
    if secs < 60:
        return f"{secs}s"
    if secs < 3600:
        return f"{secs // 60}m {secs % 60:02d}s"
    return f"{secs // 3600}h {secs % 3600 // 60:02d}m"


# ---------- speed -> colour ----------
# One scale used everywhere: the top bar, every garden stalk, every latency number.
# Fast is green, then it warms through moss and gold to orange and red as replies slow down.
# (under this many ms, 256-colour palette index)
SPEED_SCALE = [(30, 77), (60, 113), (100, 149), (150, 185), (220, 221), (300, 215), (450, 209)]
SLOWEST = 203  # coral red: slower than everything above
LOST_REDS = (196, 124)  # bright red / dark red: the bar pulses between them when the connection is lost
INK = "38;5;16"  # near-black text on the bright bar
WHITE = "38;5;231"


def speed_index(ms: float) -> int:
    for limit, idx in SPEED_SCALE:
        if ms < limit:
            return idx
    return SLOWEST


def latency_color(ms: float | None) -> str:
    return f"38;5;{LOST_REDS[0] if ms is None else speed_index(ms)}"


# ---------- the garden ----------
# Each sample is a plant, two rows tall (16 steps). Fast reply -> tall green stalk.
# Slow -> short orange sprout. Lost packet -> a red ×. Empty soil (no sample yet) -> dots.
# Taller = healthier, so a good connection looks like a lush meadow.
# Height uses a log scale: 10 -> 20 ms matters as much as 100 -> 200 ms, like it feels.

STALKS = " ▁▂▃▄▅▆▇█"  # index 0 = nothing, 8 = a full cell
FASTEST_MS, SLOWEST_MS = 10, 600


def plant_height(ms: float) -> int:
    """1 (barely a sprout) .. 16 (two full cells)."""
    ms = min(max(ms, FASTEST_MS), SLOWEST_MS)
    health = 1 - math.log(ms / FASTEST_MS) / math.log(SLOWEST_MS / FASTEST_MS)
    return max(1, round(16 * health))


def garden(samples: list, paint: Style, width: int) -> list[str]:
    """Two lines: the top halves of the stalks, then the bottom halves."""
    samples = samples[-width:]
    top, bottom = [], []
    for ms in samples:
        if ms is None:
            top.append(" ")
            bottom.append(paint("×", BOLD + latency_color(None)))
            continue
        h, color = plant_height(ms), latency_color(ms)
        top.append(paint(STALKS[max(0, h - 8)], color))
        bottom.append(paint(STALKS[min(h, 8)], color))
    empty = width - len(samples)
    return ["".join(top) + " " * empty, "".join(bottom) + paint("." * empty, "38;5;239")]


# ---------- the top bar ----------

def bar_color(s: State, v, now: float) -> tuple[int, bool]:
    """(background colour index, lost?) for the top bar."""
    if v.tone == BAD:  # offline / no network: full red, pulsing once a second
        return LOST_REDS[int(now) % 2], True
    if v.label == "LOGIN NEEDED":
        return 215, False
    if v.label == "DNS BROKEN":
        return 209, False
    if s.internet and s.internet.ok and s.internet.ms is not None:
        return speed_index(s.internet.ms), False
    return 240, False  # checking: grey


# ---------- the lines ----------

def check_chip(name: str, r: Result | None, paint: Style) -> str:
    icon = CHECK_ICONS[name]
    if r is None:
        return paint(f"{icon} {name} …", SAGE)
    if not r.ok:
        return paint(f"{icon} {name} ✕ {r.detail or 'failed'}", CLAY)
    value = paint(fmt_ms(r.ms), latency_color(r.ms)) if name != "web" else paint("ok", LEAF)
    icon_color = latency_color(r.ms) if r.ms is not None else LEAF
    return paint(icon, icon_color) + " " + paint(name, SAGE) + " " + value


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
    bg, lost = bar_color(s, v, now)

    # 1: a solid bar, coloured by speed (or pulsing red when the connection is lost)
    ms = s.internet.ms if (s.internet and s.internet.ok) else None
    label = "CONNECTION LOST" if lost and v.label == "OFFLINE" else v.label
    icon = "✕" if lost else SKY[v.label]
    text = f" {icon} {label}" + (f"  {fmt_ms(ms)}" if ms is not None else "") + f" · {v.hint}"
    if len(text) + len("netpulse ") + 2 <= width:
        text = text.ljust(width - len("netpulse ")) + "netpulse "
    bar = text[:width].ljust(width)
    ink = WHITE if lost or bg in (240, 203) else INK
    head = paint(bar, f"1;{ink};48;5;{bg}") if paint.enabled else bar.rstrip()

    lines = [head]
    if live:
        lines += garden(list(s.history), paint, width)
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
    lines = [clip(line, width) for line in lines]
    if lost and paint.enabled:
        # Full red: everything under the bar turns red too. The garden keeps its shape,
        # so you can still see when it dropped.
        lines = [lines[0]] + [paint(ANSI.sub("", line), "38;5;203") for line in lines[1:]]
    return lines


def stats_line(s: State) -> str:
    """Plain ping-style summary for after you quit: 42 sent · 2% loss · min/avg/max 9/21/88 ms"""
    loss = s.lost / s.sent if s.sent else 0
    out = f"{s.sent} sent · {loss:.0%} loss"
    if s.all_ms:
        avg = sum(s.all_ms) / len(s.all_ms)
        out += f" · min/avg/max {min(s.all_ms):.0f}/{avg:.0f}/{max(s.all_ms):.0f} ms"
    return out
