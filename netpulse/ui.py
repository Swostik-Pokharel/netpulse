"""Turns a State into a few lines of coloured text: a status line, a retro table, a dot graph.

  ● ONLINE  18 ms · all green, go                                   netpulse
  ┌─────────────┬────────────────┐   ⠈⠁  ⠐    ⠄ ⠄        ⠁      ⠉  ⠈ ⠁⠈⠁   ⠐⠠⠑
  │ router      │       4.1 ms ● │    ⠐ ⠈      ⢀⠠⠁   ⢀ ⠁   ⠁ ⢀⠠⠁⠂    ⡀     ⠄  ⠄
  │ dns         │        17 ms ● │   ⠂ ⡠   ⣀⡀  ⠁ ⢀⠄⢄ ⠄⠂ ⠂⠌ ⠁⡀⠂⠈  ⡀ ⠐ ⠈ ⡀⠑ ⠁⠈
  │ ...         │                │   (one dot per reply: higher = faster)
  └─────────────┴────────────────┘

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
FRAME = "38;5;242"  # grey: the table's borders
SOIL = "38;5;238"   # dark grey: empty graph baseline
BOLD = "1;"
DOT = "●"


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


def rpad(s: str, width: int) -> str:
    """Right-align: spaces on the left."""
    return " " * max(0, width - visible_len(s)) + s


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
# One scale used everywhere: the status dot, every graph column, every latency number.
# Fast is green, then it warms through moss and gold to orange and red as replies slow down.
# (under this many ms, 256-colour palette index)
SPEED_SCALE = [(30, 77), (60, 113), (100, 149), (150, 185), (220, 221), (300, 215), (450, 209)]
SLOWEST = 203  # coral red: slower than everything above
LOST_REDS = (196, 124)  # bright red / dark red: the status pulses between them when the connection is lost


def speed_index(ms: float) -> int:
    for limit, idx in SPEED_SCALE:
        if ms < limit:
            return idx
    return SLOWEST


def latency_color(ms: float | None) -> str:
    return f"38;5;{LOST_REDS[0] if ms is None else speed_index(ms)}"


# ---------- the braille dot graph ----------
# A braille character is a 2-wide, 4-tall grid of dots: chr(0x2800 + bits), one bit per dot.
# So each character holds 2 samples (left and right column) and 4 height steps.
# Taller = faster, so a good connection looks like a full field of dots.
# Height uses a log scale: 10 -> 20 ms matters as much as 100 -> 200 ms, like it feels.

BRAILLE = 0x2800
LEFT_BITS = (0x40, 0x04, 0x02, 0x01)   # left column, bottom dot first
RIGHT_BITS = (0x80, 0x20, 0x10, 0x08)  # right column, bottom dot first
FASTEST_MS, SLOWEST_MS = 10, 600


def height(ms: float, steps: int) -> int:
    """1 (one dot) .. steps (the full graph height)."""
    ms = min(max(ms, FASTEST_MS), SLOWEST_MS)
    health = 1 - math.log(ms / FASTEST_MS) / math.log(SLOWEST_MS / FASTEST_MS)
    return max(1, round(steps * health))


def braille_graph(samples: list, paint: Style, cols: int, rows: int) -> list[str]:
    """`rows` lines of `cols` braille cells. Newest sample on the right; it scrolls left.

    Each sample is ms, or None for a lost packet (drawn as a red × on the bottom row).
    """
    samples = list(samples)[-cols * 2:]
    samples = [False] * (cols * 2 - len(samples)) + samples  # False = no sample yet
    steps = rows * 4
    lines = []
    for r in range(rows):  # r = 0 is the top line
        cells = []
        for c in range(cols):
            pair = samples[2 * c: 2 * c + 2]
            bottom = r == rows - 1
            if bottom and None in pair:
                cells.append(paint("×", BOLD + latency_color(None)))
                continue
            if bottom and pair == [False, False]:
                cells.append(paint("⣀", SOIL))  # empty soil: a faint dotted baseline
                continue
            bits = 0
            for ms, column in zip(pair, (LEFT_BITS, RIGHT_BITS)):
                if ms in (None, False):
                    continue
                h = height(ms, steps)
                for k, bit in enumerate(column):
                    if (rows - 1 - r) * 4 + k == h - 1:  # only the tip: a light line of dots, not a wall
                        bits |= bit
            if not bits:
                cells.append(" ")
                continue
            slowest = max(ms for ms in pair if ms not in (None, False))
            cells.append(paint(chr(BRAILLE + bits), latency_color(slowest)))
        lines.append("".join(cells))
    return lines


# ---------- the retro table ----------
# A key/value table with box-drawing borders, split into sections:
#   ┌──────┬──────┐   ├──────┼──────┤   └──────┴──────┘   │ key  │ value│

def table(sections: list[list[tuple[str, str]]], paint: Style, max_width: int) -> list[str]:
    sections = [sec for sec in sections if sec]
    rows = [row for sec in sections for row in sec]
    kw = max(len(k) for k, _ in rows)
    vw = max(14, max(visible_len(v) for _, v in rows))
    vw = max(4, min(vw, max_width - kw - 7))  # 7 = the borders and padding: "│ " " │ " " │"
    line = lambda left, mid, right: paint(left + "─" * (kw + 2) + mid + "─" * (vw + 2) + right, FRAME)  # noqa: E731
    bar = paint("│", FRAME)
    out = [line("┌", "┬", "┐")]
    for i, sec in enumerate(sections):
        if i:
            out.append(line("├", "┼", "┤"))
        for key, value in sec:
            value = clip(value, vw)
            value = rpad(value, vw) if key in CHECKS else pad(value, vw)
            out.append(f"{bar} {paint(pad(key, kw), SAGE)} {bar} {value} {bar}")
    out.append(line("└", "┴", "┘"))
    return out


CHECKS = ("router", "dns", "internet", "web")


def check_value(name: str, r: Result | None, paint: Style) -> str:
    if r is None:
        return paint("…", SAGE)
    if not r.ok:
        return paint(f"✕ {r.detail or 'failed'}", CLAY)
    if name == "web":
        return paint("ok", SAGE) + " " + paint(DOT, LEAF)
    color = latency_color(r.ms)
    return paint(fmt_ms(r.ms), color) + " " + paint(DOT, color)


def check_rows(s: State, paint: Style) -> list[tuple[str, str]]:
    results = {"router": s.gateway, "dns": s.dns, "internet": s.internet, "web": s.web}
    return [(name, check_value(name, results[name], paint)) for name in CHECKS]


def net_rows(s: State, paint: Style) -> list[tuple[str, str]]:
    n = s.net
    rows = []
    if n.interface:
        name = f"“{n.ssid}” " if n.ssid else ""
        rows.append(((n.kind or "link").lower(), name + paint(n.interface, SAGE)))
    if n.is_iphone_hotspot:
        rows.append(("hotspot", paint("iPhone", SUN)))
    if n.local_ip:
        rows.append(("ip", n.local_ip))
    if n.gateway:
        rows.append(("gateway", n.gateway))
    if n.dns and n.dns[0] != n.gateway:  # skip if same as the router (always, on a hotspot)
        rows.append(("dns server", n.dns[0]))
    if s.public_ip:
        rows.append(("public", s.public_ip))
    return rows


def stats_rows(s: State, paint: Style, now: float) -> list[tuple[str, str]]:
    rows = []
    if s.stable_since is not None and s.sent > 1:
        rows.append(("stable", paint(fmt_duration(now - s.stable_since), LEAF)))
    loss = s.lost / s.sent if s.sent else 0
    rows.append(("loss", paint(f"{loss:.0%}", CLAY if loss >= 0.1 else LEAF) + paint(f" of {s.sent}", SAGE)))
    if s.all_ms:
        avg = sum(s.all_ms) / len(s.all_ms)
        rows.append(("min/avg/max", f"{min(s.all_ms):.0f} / {avg:.0f} / {max(s.all_ms):.0f} ms"))
    return rows


# ---------- the status line ----------

def dot_color(s: State, v, now: float) -> tuple[int, bool]:
    """(colour index, lost?) for the status dot and label."""
    if v.tone == BAD:  # offline / no network: red, pulsing once a second
        return LOST_REDS[int(now) % 2], True
    if v.label == "LOGIN NEEDED":
        return 215, False
    if v.label == "DNS BROKEN":
        return 209, False
    if s.internet and s.internet.ok and s.internet.ms is not None:
        return speed_index(s.internet.ms), False
    return 245, False  # checking: grey


def status_line(s: State, paint: Style, width: int, now: float) -> tuple[str, bool]:
    v = verdict(s)
    idx, lost = dot_color(s, v, now)
    color = f"38;5;{idx}"
    label = "CONNECTION LOST" if lost and v.label == "OFFLINE" else v.label
    ms = s.internet.ms if (s.internet and s.internet.ok) else None
    left = paint(DOT, color) + " " + paint(label, BOLD + color)
    if ms is not None:
        left += "  " + paint(fmt_ms(ms), color)
    left += paint(f" · {v.hint}", SAGE)
    brand = paint("netpulse", SAGE)
    if visible_len(left) + len("netpulse") + 2 <= width:
        left = pad(left, width - len("netpulse")) + brand
    return left, lost


# ---------- putting it together ----------

MAX_WIDTH = 140  # wider than this and the eye has to travel too far
MIN_GRAPH = 20   # columns: narrower than this and the graph goes under the table instead
GAP = "  "


def render(s: State, paint: Style, width: int = 80, live: bool = True, now: float | None = None) -> list[str]:
    now = time.monotonic() if now is None else now
    width = max(30, min(width, MAX_WIDTH)) - 1  # leave the last column free: some terminals wrap early
    head, lost = status_line(s, paint, width, now)

    sections = [check_rows(s, paint), net_rows(s, paint)]
    if live and s.sent:
        sections.append(stats_rows(s, paint, now))
    box = table(sections, paint, width)

    lines = [head]
    if not live:
        lines += box
    else:
        room = width - visible_len(box[0]) - len(GAP)
        if room >= MIN_GRAPH:  # graph to the right, as tall as the table
            graph = braille_graph(s.history, paint, room, len(box))
            lines += [row + GAP + g for row, g in zip(box, graph)]
        else:  # narrow terminal: graph under the table
            lines += box + braille_graph(s.history, paint, width, 3)
    lines = [clip(line, width) for line in lines]
    if lost and paint.enabled:
        # Full red: everything under the status line turns red too. The graph keeps its shape,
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
