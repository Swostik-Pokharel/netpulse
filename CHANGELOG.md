# Changelog

## 0.1.0 (unreleased)

First release.

- **Live view** in 60×10: a coloured status line, a retro table of checks (router, DNS, internet, captive portal),
  and a cava-style bar graph that glides (taller = faster, `×` = lost packet). Colours follow the speed; a lost
  connection pulses red.
- **`-1` / `--once`**: check once and exit 0 if online, 1 if not.
- **`--simulate [name]`**: 13 made-up situations to see every screen, no network needed.
- **Themes**: `solarpunk` (default), `tokyo-night`, `void`. Pick with `-t` or `NETPULSE_THEME`.
- Python 3.9+, macOS and Linux, no dependencies.
