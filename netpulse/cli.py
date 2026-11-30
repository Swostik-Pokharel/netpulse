"""Command line entry point: parse flags, run the checks, draw the screen.

Three modes:
  live (default)  redraws every second until ctrl-c, like `ping`
  --once / -1     one check, print, exit 0 if online else 1 (handy in scripts)
  --simulate      plays made-up situations (fast, lost, login page…) to show the UI, no network used

Timing: the screen redraws 20 times a second so the bars can glide (like cava).
The checks never run in that drawing loop: the fast ones (router, dns, internet)
run in a background thread every second, in parallel with each other, so a round
takes as long as the slowest one, not the sum. The slow ones (network info,
captive portal, public IP) run in another background thread every 5 seconds.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import __version__, netinfo, probes, simulate, themes
from .status import State, verdict
from .ui import Bars, Style, clip, render, stats_line

INTERNET_TARGETS = ("1.1.1.1", "8.8.8.8")  # Cloudflare and Google: if both fail, it's you
FPS = 20  # redraws per second: smooth enough to look animated, still almost no CPU
CHECK_TIMEOUT = 1.0  # seconds a live check may take. Not tied to -i: with -i 0.2, a 300 ms reply is slow, not lost.

# The checker thread adds samples while the drawing loop reads them. Adding to a deque
# while another thread copies it can raise "deque mutated during iteration", so both
# sides take this lock first.
LOCK = threading.Lock()

# terminal control codes
HIDE_CURSOR, SHOW_CURSOR = "\x1b[?25l", "\x1b[?25h"
CLEAR_LINE_END, CLEAR_BELOW = "\x1b[K", "\x1b[J"


def lines_up(n: int) -> str:
    """Move the cursor to the start of the line n lines above (ANSI 'CPL')."""
    return f"\x1b[{n}F" if n else ""


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="netpulse",
        description="A prettier `ping google.com`: is my wifi actually working?",
    )
    p.add_argument("-1", "--once", action="store_true", help="check once, print, and exit (exit code 1 if offline)")
    p.add_argument("-i", "--interval", type=float, default=1.0, metavar="SEC", help="seconds between checks (default 1)")
    p.add_argument("--no-public-ip", action="store_true", help="don't ask api.ipify.org for your public IP")
    p.add_argument("--no-color", action="store_true", help="plain text (also respects NO_COLOR)")
    p.add_argument("-t", "--theme", choices=list(themes.THEMES), metavar="NAME",
                   default=os.environ.get("NETPULSE_THEME", themes.DEFAULT.name),
                   help="colours: %(choices)s (default %(default)s; set NETPULSE_THEME to change it for good)")
    p.add_argument("--simulate", nargs="?", const="all", metavar="NAME",
                   choices=["all", *simulate.BY_NAME],
                   help="play made-up situations to see the UI, no network used: all of them, or one of %(choices)s")
    p.add_argument("-V", "--version", action="version", version=f"netpulse {__version__}")
    args = p.parse_args(argv)
    if args.theme not in themes.THEMES:  # a typo in NETPULSE_THEME shouldn't crash the tool
        args.theme = themes.DEFAULT.name
    args.interval = max(0.2, args.interval)
    return args


def best(results: list[probes.Result]) -> probes.Result:
    """Of several tries at the same thing, keep the fastest success (or the first failure)."""
    oks = [r for r in results if r.ok]
    return min(oks, key=lambda r: r.ms or 0) if oks else results[0]


def fast_checks(s: State, pool: ThreadPoolExecutor, timeout: float) -> None:
    """Router, DNS and internet checks, all at the same time."""
    net = s.net
    inet = [pool.submit(probes.tcp_ping, host, 443, timeout) for host in INTERNET_TARGETS]
    gw = pool.submit(probes.icmp_ping, net.gateway, timeout) if net.gateway else None
    dns = pool.submit(probes.dns_query, net.dns[0], "google.com", timeout) if net.dns else None

    internet = best([f.result() for f in inet])
    gateway = gw.result() if gw else None
    dns_result = dns.result() if dns else None
    with LOCK:
        s.record(internet)
        s.gateway, s.dns = gateway, dns_result


def checker(s: State, args: argparse.Namespace, stop: threading.Event) -> None:
    """Background thread: one round of fast checks every `interval` seconds."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        while not stop.is_set():
            start = time.monotonic()
            fast_checks(s, pool, timeout=CHECK_TIMEOUT)
            stop.wait(max(0.0, args.interval - (time.monotonic() - start)))


def slow_checks(s: State, args: argparse.Namespace) -> None:
    s.net = netinfo.gather()
    s.web = probes.captive_check()
    if not args.no_public_ip:
        s.public_ip = probes.public_ip()


def background(s: State, args: argparse.Namespace, stop: threading.Event) -> None:
    # Re-check slow things every 5s, so switching to your hotspot shows up quickly.
    # Assigning whole objects to s.<field> is safe across threads in Python (the GIL).
    while not stop.wait(5):
        slow_checks(s, args)


def run_once(args: argparse.Namespace, paint: Style) -> int:
    s = State(net=netinfo.gather())
    with ThreadPoolExecutor(max_workers=6) as pool:
        slow = pool.submit(slow_checks, s, args)
        fast_checks(s, pool, timeout=1.5)
        slow.result()
    print("\n".join(render(s, paint, shutil.get_terminal_size().columns, live=False)))
    return 0 if verdict(s).online else 1


def draw(out, frame: list[str], drawn: int) -> int:
    """Draw in place, inline (not full screen): jump back up over the last frame and
    overwrite it. Overwriting instead of clearing first means no flicker.
    Returns how many lines this frame used, for next time."""
    out.write(lines_up(drawn) + "".join(line + CLEAR_LINE_END + "\n" for line in frame) + CLEAR_BELOW)
    out.flush()
    return len(frame)


def run_simulate(args: argparse.Namespace, paint: Style) -> int:
    names = list(simulate.BY_NAME) if args.simulate == "all" else [args.simulate]
    if not sys.stdout.isatty():
        # Piped or logged (e.g. in CI): no animation or cursor codes, just the final frame of each situation.
        last = {}  # caption -> State; each situation's State ends up at its final tick
        for caption, s in simulate.frames(names, ticks=SIM_TICKS):
            last[caption] = s
        for caption, s in last.items():
            print(caption, *render(s, paint, 80, live=True), "", sep="\n")
        return 0
    out = sys.stdout
    out.write(HIDE_CURSOR)
    drawn, bars = 0, Bars()
    try:
        for caption, s in simulate.frames(names, ticks=SIM_TICKS):
            # One fake check, then redraw at full speed until the next one, so the bars glide.
            until = time.monotonic() + SIM_TICK_SECS
            while time.monotonic() < until:
                width = shutil.get_terminal_size().columns
                frame = render(s, paint, width, live=True, bars=bars)
                # Clip the caption too: a line that wraps would break the "move up N lines" maths.
                drawn = draw(out, [paint(clip(caption, width - 1), paint.c("frame")), ""] + frame, drawn)
                time.sleep(1 / FPS)
    except KeyboardInterrupt:
        pass
    finally:
        out.write("\r" + CLEAR_LINE_END + SHOW_CURSOR)
        out.flush()
    return 0


SIM_TICKS = 16       # fake checks per scenario
SIM_TICK_SECS = 0.4  # a simulated "second" lasts 0.4 s, so each scenario plays for about 6 s


def run_live(args: argparse.Namespace, paint: Style) -> int:
    s = State(net=netinfo.gather())
    stop = threading.Event()
    # First slow check right away (in the background), then every 5s. Fast checks every interval.
    threading.Thread(target=slow_checks, args=(s, args), daemon=True).start()
    threading.Thread(target=background, args=(s, args, stop), daemon=True).start()
    threading.Thread(target=checker, args=(s, args, stop), daemon=True).start()
    out = sys.stdout
    out.write(HIDE_CURSOR)
    drawn, bars = 0, Bars()  # drawn = how many lines the previous frame used
    try:
        while True:
            with LOCK:
                frame = render(s, paint, shutil.get_terminal_size().columns, live=True, bars=bars)
            drawn = draw(out, frame, drawn)
            time.sleep(1 / FPS)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        out.write("\r" + CLEAR_LINE_END + SHOW_CURSOR)  # wipe the "^C" the terminal echoed
        out.flush()
    # The last frame stays on screen; like ping, add a one-line summary under it.
    # Under the lock: the checker thread may still be finishing a round and adding to the history.
    with LOCK:
        summary = f"netpulse: {verdict(s).label.lower()} · {stats_line(s)}"
    print(paint(summary, paint.c("label")))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # NO_COLOR (no-color.org): any non-empty value turns colour off.
    color = not args.no_color and not os.environ.get("NO_COLOR") and sys.stdout.isatty()
    paint = Style(color, themes.THEMES[args.theme])
    if args.simulate:
        return run_simulate(args, paint)
    # Piped into a file or another program? Live redrawing makes no sense there.
    if args.once or not sys.stdout.isatty():
        return run_once(args, paint)
    return run_live(args, paint)
