"""Colour themes. Each one is just a set of 256-colour palette numbers.

The 256-colour palette: 16-231 are a 6x6x6 colour cube, 232-255 are greys (dark to light).
A theme says which number to use for each *job* (ok, warning, labels, borders, the speed scale…),
and ui.py only ever asks for the job, never for a colour.

Pick one with `netpulse --theme tokyo-night`, or set NETPULSE_THEME=void once in your shell config.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    ok: int        # healthy things: "ok" dots, low loss
    warn: int      # warnings: hotspot, LOGIN NEEDED
    bad: int       # failed checks: "✕ timed out", high loss
    label: int     # quiet text: table keys, hints
    frame: int     # the table's borders
    soil: int      # the empty-graph baseline
    waiting: int   # CHECKING (grey-ish)
    dns_broken: int
    # speed -> colour, fastest first: (under this many ms, colour). Slower than all of them -> `slowest`.
    speed: tuple[tuple[int, int], ...]
    slowest: int
    lost: tuple[int, int]  # the status pulses between these two when the connection is lost
    lost_text: int         # everything under the status line, when lost
    streak: str            # the symbol before "stable for…"

    def code(self, color: int) -> str:
        """ANSI foreground code for a palette number: 114 -> "38;5;114"."""
        return f"38;5;{color}"


# The original: leaf green -> gold -> terracotta, with a teal start and slate-blue borders.
SOLARPUNK = Theme(
    name="solarpunk",
    ok=114, warn=221, bad=173, label=108, frame=67, soil=24, waiting=110, dns_broken=209,
    speed=((30, 79), (60, 114), (100, 149), (150, 185), (220, 221), (300, 215), (450, 209)),
    slowest=203, lost=(196, 124), lost_text=203, streak="✿",
)

# Neon cyberpunk: cyan when fast, through electric blue and violet, to hot pink when slow.
TOKYO_NIGHT = Theme(
    name="tokyo-night",
    ok=81, warn=179, bad=204, label=103, frame=61, soil=17, waiting=60, dns_broken=204,
    speed=((30, 51), (60, 45), (100, 39), (150, 105), (220, 141), (300, 177), (450, 205)),
    slowest=197, lost=(197, 89), lost_text=204, streak="◆",
)

# Dark greyscale: no colour at all. Brighter = faster; failures are bright white so they still stand out.
VOID = Theme(
    name="void",
    ok=250, warn=253, bad=255, label=243, frame=238, soil=235, waiting=241, dns_broken=255,
    speed=((30, 255), (60, 252), (100, 249), (150, 246), (220, 244), (300, 242), (450, 240)),
    slowest=239, lost=(255, 238), lost_text=246, streak="○",
)

THEMES = {t.name: t for t in (SOLARPUNK, TOKYO_NIGHT, VOID)}
DEFAULT = SOLARPUNK
