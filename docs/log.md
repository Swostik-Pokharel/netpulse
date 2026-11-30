# netpulse: log

One entry per task. Claude fills Built/Decisions/Concepts; I fill "Didn't understand".
This is the input for the /eod Q&A.

## 2026-11-29: v1, first working version
- Built: live terminal view (verdict box, latency sparkline, network info, 4 checks, ping-style stats),
  `--once` mode with exit code, tests (18, offline), pyproject so `pipx install` gives a `netpulse` command.
- Decisions:
  - Python stdlib only: no deps means a trivial Homebrew formula, and it's all readable. Go isn't installed.
  - Internet check = TCP connect to 1.1.1.1 and 8.8.8.8 on :443, not ICMP: Python needs root for raw ICMP,
    and 443 is rarely blocked. Two targets so one provider being blocked doesn't look like "offline".
  - Router check uses the system `ping` binary (it's allowed to send ICMP; we aren't).
  - DNS check builds a DNS packet by hand and sends it to the DNS server, because the OS cache would make
    `getaddrinfo` look fine while offline.
  - Captive-portal check (captive.apple.com should say "Success") catches train/café "log in" pages.
  - Fast checks run in parallel threads each tick; slow ones (net info, portal, public IP) in a background thread every 5s.
  - Redraw by moving the cursor home and overwriting (alternate screen), not clearing: no flicker.
  - GitHub created `main` (via `--add-readme`), so nothing pushed to main; all code on `feat/v1`. Repo is private for now.
- Concepts: TCP handshake as RTT, ICMP, DNS wire format (header/qname/rcode), captive portals, default route/gateway,
  UDP-connect trick for local IP, ANSI escape codes, alternate screen buffer, ThreadPoolExecutor, GIL, exit codes, pyproject console scripts.
- Didn't understand:
- Next: Homebrew tap (tag v0.1.0 release → formula in `homebrew-tap` repo), make repo public, maybe a GIF in the README.

## 2026-11-29: compact solarpunk redesign
- Built: the ~20-line full-screen box layout is now ~5 inline lines. A "garden" replaces the sparkline,
  each verdict gets a sky icon, the colours are a solarpunk palette, and there's a "stable for 2m 13s" streak.
  `--once` is 3 lines.
- Decisions:
  - Garden is upside down compared with a ping graph: tall = fast = healthy. It fits the plant metaphor, and a good connection looks lush.
  - Inline redraw (move up N lines with `ESC[nF`, overwrite, `ESC[J`) instead of the alternate screen:
    it takes only the space it needs, and the last frame stays in scrollback after Ctrl-C, like ping.
  - Every line is clipped to width-1, because a line that wrapped would break the "move up N lines" maths.
  - Rows are "chips" joined with " · " that wrap onto a new line on narrow terminals.
  - The DNS server is hidden when it's the router (always the case on a hotspot), to save space.
  - Single-width Unicode symbols (☀ ☁ ✿ ⌂), not emoji: emoji are 2 columns in some terminals and break alignment.
  - 256-colour codes (`38;5;N`), not truecolor: macOS Terminal.app supports 256 everywhere.
- Concepts: ANSI cursor movement (CPL, EL, ED), 256-colour palette, terminal autowrap, greedy line wrapping, monotonic clock.
- Didn't understand:
- Next: try it on the train; Homebrew tap; make the repo public.

## 2026-11-30: colours follow the speed, full red when lost
- Built: the top line is a solid colour bar (background colour) that goes green → moss → gold → orange → red with latency.
  The garden is 2 rows tall (16 steps) with each stalk coloured by its own speed. Connection lost = the bar pulses
  bright/dark red, the label says CONNECTION LOST, and every line below turns red.
  The ONLINE hint says "a bit sluggish" from 150 ms.
- Decisions:
  - One speed → colour scale (`SPEED_SCALE` in ui.py), used for the bar, the stalks and the numbers, so it all reads as one signal.
  - Garden height on a log scale (10–600 ms): going from 10 to 20 ms feels as big as going from 100 to 200 ms.
  - Pulse = pick the red from `int(now) % 2`, so each one-second tick alternates. No extra timer needed.
  - Red mode strips the colour codes from the lines below the bar and repaints them red; the text and garden shape stay readable.
  - Text on the bar is black on light colours and white on red/grey, for contrast.
  - Checked the colours by drawing the ANSI frames to a PNG with Pillow (in a throwaway venv, not a project dependency).
- Concepts: ANSI background colours (`48;5;N`), the xterm 256-colour cube, log scales, half-block "two row" bar charts, contrast.
- Didn't understand:
- Next: try it on the train; Homebrew tap; make the repo public.

## 2026-11-30: retro table + braille dot graph, and `--simulate`
- Built: no more solid colour bar or block garden. The top line is a coloured `●` + verdict. Under it, a box-drawn
  table (checks / network / stats) on the left and a braille dot graph on the right, as tall as the table, one dot per reply
  (higher = faster), coloured by speed. Narrow terminal: the graph moves under the table (3 rows). `--once` = status + table.
  New `netpulse --simulate [name]`: plays 13 made-up situations (fast, sluggish, slow, patchy, worsening, dropout, hotspot,
  lost, router, login, dns, nonet, checking) so you can see every screen without touching the network.
- Decisions:
  - Braille for the graph: each character is a 2×4 grid of dots (`chr(0x2800 + bits)`), so one column holds 2 samples
    and each row 4 height steps, while still being 1 character wide.
  - Only the *tip* dot of each sample is drawn, not a filled bar: filled, a good connection became a solid wall of ⣿,
    which was exactly the heavy look we were getting rid of.
  - Newest sample on the right, so the graph scrolls left like most graphs. Lost packet = red `×` on the bottom row.
  - Table columns size to their content; check values are right-aligned so the ms numbers and dots line up.
  - Width cap raised from 80 to 140 so the graph can use a wide terminal; history raised to 280 samples to fill it.
  - Simulation scenarios are plain data (`Scenario` in simulate.py) feeding the real `State.record()` and the real `render()`,
    so what you see is exactly what the live mode would draw. Seeded random, so every run looks the same.
  - The redraw code moved into one `draw()` helper used by both live mode and `--simulate`.
- Concepts: Unicode braille block and its bit layout, box-drawing characters, side-by-side layout of coloured strings
  (pad by *visible* length), scatter vs. filled charts, seeded pseudo-random numbers, dataclass `default_factory`.
- Didn't understand:
- Next: run `netpulse --simulate` and decide if tips-only or a faint fill under the dots reads better; then train test, Homebrew tap.

## 2026-11-30: compact 60×10 layout
- Built: the whole live view now fits in 60 columns × 10 lines: status line, then a 7-row table with the dot graph
  beside it at the same height. A wide terminal no longer stretches the graph. The stable streak moved to the status line (`✿ 2m 13s`).
- Decisions:
  - Fixed table size (8 + 12 wide, always 7 rows: 4 checks, network, ip, loss) so the layout never jumps; unknowns show `—`.
  - Dropped from the screen to fit: gateway, dns server, public ip (still in `--once`), min/avg/max (still in the exit summary).
  - Cut text ends in `…` (`fit()`), so you can tell something was shortened.
  - Fixed a small old bug: `clip()` added a colour-reset code even when colour was off.
  - History back to 120 samples: the graph is ~30 columns × 2 samples.
- Concepts: fixed-size layouts (no reflow), truncation with ellipsis, design constraints as tests (`test_fits_60_by_10`).
- Didn't understand:
- Next: watch `netpulse --simulate`; train test; Homebrew tap.

## 2026-11-30: cava-style bars that glide
- Built: the dot graph is now a bar graph like cava: one bar per check (1 column, 1 gap), taller = faster, coloured by speed,
  ▁▂▃▄▅▆▇█ tops so a 9-row bar has 72 height steps. The screen redraws 20×/s and bars glide to their new height
  (fast up, slower down) instead of jumping once a second. `--simulate` animates the same way.
- Decisions:
  - Animation lives in a tiny `Bars` class in ui.py (the height each bar is *drawn* at), passed into `render()`.
    Without it (tests, `--once`) bars sit at their real height, so the drawing stays pure and testable.
  - Exponential easing (`shown += gap × (1 − e^(−rate·dt))`): time-based, so it looks the same at any frame rate.
    Rise rate 14/s, fall 5/s, so drops linger a moment, like cava's gravity.
  - Checks moved out of the drawing loop into a `checker` thread. The loop only draws, so it never waits on the network.
  - A `LOCK` around `record()` and `render()`: copying a deque while another thread appends can raise
    "deque mutated during iteration".
  - Value column 12 → 15 wide: the longest IPv4 address is 15 characters (it was being cut).
- Concepts: frame rate vs. sample rate, easing / exponential smoothing, delta time (dt), producer/consumer threads, locks, race conditions.
- Didn't understand:
- Next: watch `netpulse --simulate`; tune RISE/FALL or bar width if it feels off; train test; Homebrew tap.

## 2026-11-30: themes (solarpunk, tokyo-night, void)
- Built: `--theme` / `-t` and `NETPULSE_THEME`. Three themes: **solarpunk** (default, now with a teal fastest colour and
  slate-blue borders), **tokyo-night** (neon cyan → blue → violet → hot pink), **void** (dark greyscale only).
- Decisions:
  - A theme is a frozen dataclass of palette numbers per *job* (ok, warn, bad, label, frame, soil, speed scale, lost pulse…).
    ui.py asks `paint.c("label")`, never a raw number, so adding a theme is just adding data.
  - The theme rides along inside `Style` (the `paint` object), which every drawing function already gets, so no signatures changed.
  - Void: failures are bright white instead of red, and "lost" pulses white/dark, so it stays pure greyscale (a test checks every colour code is a grey).
  - A typo in NETPULSE_THEME falls back to the default instead of crashing (argparse doesn't check defaults against choices).
  - Checked the look by rendering every theme × situation to a PNG with Pillow (throwaway venv, not a dependency).
- Concepts: separating data from code (palettes as data), the xterm 256-colour layout (16–231 cube, 232–255 grey ramp),
  frozen dataclasses, env vars as config defaults.
- Didn't understand:
- Next: make it brew-friendly (tag v0.1.0, homebrew-tap formula, public repo).

## 2026-11-30: release checks (CI + packaging) before Homebrew
- Built: `scripts/check.sh` (unit tests → build sdist + wheel → check the sdist's contents → install the wheel into an empty venv
  → run `netpulse -V`, `--help`, two `--simulate` runs and a real `-1`). A GitHub Actions workflow runs that same script on
  Ubuntu (Python 3.9, 3.13) and macOS (3.13). pyproject metadata (authors, keywords, classifiers, URLs), CHANGELOG.md,
  docs/release.md (the tag → release → tap steps), CI badge.
- Decisions:
  - CI calls the same script you run locally, so "works on my machine" and "works in CI" are the same test.
  - The real `-1` check may say offline on CI machines (they often block ping), so only a Python traceback fails it.
  - `--simulate` into a pipe/log now prints one plain frame per situation instead of animating (like live mode falls back to `--once`).
  - No `License ::` classifier: with the SPDX `license = "MIT"` field, setuptools refuses to build if both are set.
  - **Found a real bug:** `f"{paint.c("label")}"` (same quotes nested in an f-string) is only valid on Python 3.12+,
    so netpulse wouldn't start on 3.9–3.11. Came in with themes; this Mac runs 3.14 so tests never saw it. Fixed; CI on 3.9 now guards it.
- Concepts: continuous integration, build matrix, sdist vs wheel, isolated venv install test, smoke tests, PEP 701 (f-string grammar in 3.12),
  SIGPIPE and `set -o pipefail`, end-of-life Python versions.
- Didn't understand:
  - CI round 1 failed on Linux, which was useful: GitHub's Ubuntu image dropped Python 3.9 (now installed via uv), and
    `tar | grep -q` broke under `pipefail` with GNU tar (SIGPIPE: grep quits early, tar can't write). Now all 3 jobs pass.
  - First real Linux run: found eth0, IP, DNS, internet correctly; router ping blocked on GitHub's cloud machines (expected).
  - Cross-check pass (ruff lint + reading every file + edge-case runs) found:
    - `-i 0.2` also shrank the check timeout to 0.2 s, so any reply over 200 ms counted as *lost* (false CONNECTION LOST
      on a slow hotspot). Checks run in their own thread now, so the timeout is a fixed 1 s.
    - The exit summary read the history without the lock while the checker thread could still be writing → rare crash on Ctrl-C.
    - NO_COLOR="" (empty) turned colour off; the no-color.org rule is "non-empty only".
    - CI job token limited to read-only; a 140-char line with confusing `a + b if x else c`; CLAUDE.md still said "braille dot graph".
- Next: `feat/brew`: bump/tag v0.1.0, GitHub release, make repo public (ask first), `homebrew-tap` formula.
