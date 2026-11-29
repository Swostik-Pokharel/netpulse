"""Turns a State into lines of coloured text. No dependencies, just ANSI escape codes.

An ANSI code like "\x1b[32m" tells the terminal "switch to green". The terminal
doesn't show it, so when we measure a line's width we strip those codes out first.
"""

from __future__ import annotations

import re

from . import __version__
from .probes import Result
from .status import BAD, GOOD, WAIT, WARN, State, verdict

ANSI = re.compile(r"\x1b\[[0-9;]*m")
BARS = "▁▂▃▄▅▆▇█"

TONE_COLOR = {GOOD: "32", WARN: "33", BAD: "31", WAIT: "90"}  # green yellow red grey
TONE_ICON = {GOOD: "●", WARN: "▲", BAD: "✕", WAIT: "◌"}


class Style:
    """paint("text", "1;32") -> bold green text, or plain text when colour is off."""

    def __init__(self, enabled: bool):
        self.enabled = enabled

    def __call__(self, text: str, code: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.enabled else text


def visible_len(s: str) -> int:
    return len(ANSI.sub("", s))


def pad(s: str, width: int) -> str:
    return s + " " * max(0, width - visible_len(s))


def latency_color(ms: float | None) -> str:
    if ms is None:
        return "31"
    return "32" if ms < 100 else "33" if ms < 300 else "31"


def sparkline(samples: list, paint: Style, width: int) -> str:
    """One bar per sample, height = latency. A red × marks a lost packet."""
    samples = samples[-width:]
    if not samples:
        return ""
    top = max([50.0] + [x for x in samples if x is not None])  # floor at 50ms so small jitter looks flat
    out = []
    for x in samples:
        if x is None:
            out.append(paint("×", "31"))
        else:
            i = min(len(BARS) - 1, int(x / top * (len(BARS) - 1)))
            out.append(paint(BARS[i], latency_color(x)))
    return "".join(out)


def fmt_ms(ms: float | None) -> str:
    if ms is None:
        return "—"
    return f"{ms:.0f} ms" if ms >= 10 else f"{ms:.1f} ms"


def check_line(name: str, r: Result | None, paint: Style, extra: str = "") -> str:
    if r is None:
        mark, value = paint("◌", "90"), paint("…", "90")
    elif r.ok:
        mark = paint("✓", "32")
        value = paint(fmt_ms(r.ms), latency_color(r.ms)) if r.ms is not None else paint("ok", "32")
    else:
        mark, value = paint("✕", "31"), paint(r.detail or "failed", "31")
    note = r.detail if (r and r.ok and r.detail) else extra
    return f"  {mark} {name:<10}{pad(value, 14)}{paint(note, '90')}"


def render(s: State, paint: Style, width: int = 60, live: bool = True) -> list[str]:
    width = max(48, min(width, 64))
    inner = width - 4
    v = verdict(s)
    color = TONE_COLOR[v.tone]
    dim = lambda t: paint(t, "90")  # noqa: E731
    head = lambda t: paint(t, "1;36")  # noqa: E731

    lines = []
    right = "ctrl-c to quit" if live else ""
    title = paint("netpulse", "1;36") + dim(f" v{__version__}")
    lines.append(" " + pad(title, width - 2 - len(right)) + dim(right))

    # --- big verdict box ---
    ms = s.internet.ms if (s.internet and s.internet.ok) else None
    big = paint(f"{TONE_ICON[v.tone]} {v.label}", f"1;{color}")
    right_side = paint(fmt_ms(ms), "1;" + latency_color(ms)) if ms is not None else ""
    spark = sparkline(list(s.history), paint, inner - 30) if live else ""
    row1 = pad(f"{big}  {right_side}", 26) + spark
    lines.append(" " + paint("╭" + "─" * (width - 3) + "╮", color))
    for row in (row1, dim(v.hint)):
        lines.append(" " + paint("│", color) + " " + pad(row, width - 4) + paint("│", color))
    lines.append(" " + paint("╰" + "─" * (width - 3) + "╯", color))

    # --- network facts ---
    n = s.net
    where = n.kind or "Network"
    if n.ssid:
        where += f" “{n.ssid}”"
    if n.interface:
        where += dim(f" ({n.interface})")
    if n.is_iphone_hotspot:
        where += paint("  iPhone hotspot", "35")
    rows = [
        ("on", where if n.interface else paint("nothing", "31")),
        ("local ip", n.local_ip or "—"),
        ("router", n.gateway or "—"),
        ("dns", ", ".join(n.dns[:2]) or "—"),
        ("public ip", s.public_ip or dim("…")),
    ]
    lines.append("")
    lines.append(" " + head("NETWORK"))
    lines += [f"  {dim(k.ljust(10))}{val}" for k, val in rows]

    # --- checks ---
    lines.append("")
    lines.append(" " + head("CHECKS"))
    lines.append(check_line("router", s.gateway, paint, "ping " + (n.gateway or "")))
    lines.append(check_line("dns", s.dns, paint))
    lines.append(check_line("internet", s.internet, paint))
    lines.append(check_line("web", s.web, paint, "captive portal check"))

    # --- stats, like ping's summary ---
    if live and s.sent:
        lines.append("")
        lines.append(" " + dim(stats_line(s)))
    return lines


def stats_line(s: State) -> str:
    """ping-style summary: 42 sent · 2% loss · min/avg/max 9/21/88 ms"""
    loss = s.lost / s.sent if s.sent else 0
    out = f"{s.sent} sent · {loss:.0%} loss"
    if s.all_ms:
        avg = sum(s.all_ms) / len(s.all_ms)
        out += f" · min/avg/max {min(s.all_ms):.0f}/{avg:.0f}/{max(s.all_ms):.0f} ms"
    return out
