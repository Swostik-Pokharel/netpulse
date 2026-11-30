# netpulse

[![checks](https://github.com/Swostik-Pokharel/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/Swostik-Pokharel/netpulse/actions/workflows/ci.yml)

**A prettier `ping google.com`.** On a train, in a café or on your phone's hotspot, the wifi icon says connected, but is it *actually* working? `netpulse` tells you in about a second.

```
● ONLINE  19 ms · all green, go                    ✿ 2m 13s
┌──────────┬─────────────────┐  ▂             ▂       █
│ router   │        4.1 ms ● │  █ ▅ ▃ █   ▇   █ ▅ ▁ ▆ █ ▁ ▄
│ dns      │         17 ms ● │  █ █ █ █ ▇ █ █ █ █ █ █ █ █ █
│ internet │         19 ms ● │  █ █ █ █ █ █ █ █ █ █ █ █ █ █
│ web      │            ok ● │  █ █ █ █ █ █ █ █ █ █ █ █ █ █
│ wi-fi    │ home            │  █ █ █ █ █ █ █ █ █ █ █ █ █ █
│ ip       │ 192.168.1.42    │  █ █ █ █ █ █ █ █ █ █ █ █ █ █
│ loss     │ 0% of 220       │  █ █ █ █ █ █ █ █ █ █ █ █ █ █
└──────────┴─────────────────┘  █ █ █ █ █ █ █ █ █ █ █ █ █ █
```

A status line, a retro table and a cava-style bar graph, in 60×10 characters, drawn inline. It checks every second and redraws 20 times a second, so the bars glide. **The colours follow the speed**:

- The `●` and the verdict (with `✿` how long it's been stable) are green when replies are fast, then warm through moss and gold to orange as they slow down.
- The **bar graph** on the right has one bar per check, *taller = faster*, each coloured by its own speed. Bars rise quickly and fall back slowly, like cava.
  On a narrow terminal it moves under the table.
- **Connection lost?** The dot and label turn red and pulse, and everything under them goes red too. The graph keeps its shape,
  so you can see exactly when it dropped (`×` = lost packet).

## Themes

| theme | look |
|---|---|
| `solarpunk` (default) | leaf green → gold → terracotta, with teal and slate-blue hints |
| `tokyo-night` | neon cyberpunk: cyan when fast → electric blue → violet → hot pink when slow |
| `void` | dark greyscale, no colour at all: brighter = faster |

```sh
netpulse --theme tokyo-night
export NETPULSE_THEME=void          # or set it once in your shell config
netpulse --simulate --theme void    # preview a theme in every situation
```

## What it checks

| check    | how                                                    | if it fails                              |
|----------|--------------------------------------------------------|------------------------------------------|
| router   | one `ping` to your gateway                             | weak signal / hotspot went to sleep      |
| dns      | a DNS question sent straight to your DNS server        | websites by name won't load              |
| internet | TCP connect to 1.1.1.1 and 8.8.8.8 on port 443         | wifi is up but there's no internet       |
| web      | fetches Apple's captive-portal test page               | the wifi wants you to log in (train/café) |

It sums that up as one verdict: **ONLINE** · **SLOW** · **LOGIN NEEDED** · **DNS BROKEN** · **OFFLINE** · **NO NETWORK**.

## Use

```sh
netpulse            # live view, refreshes every second (ctrl-c to quit, the last frame stays)
netpulse -1         # check once and exit; exit code 0 = online, 1 = not
netpulse -i 2       # check every 2 seconds
netpulse -t tokyo-night    # pick a theme (see below)
netpulse --no-public-ip --no-color
netpulse --simulate        # play made-up situations (fast, slow, lost, login page…) to see the UI; no network
netpulse --simulate lost   # just one: fast sluggish slow patchy worsening dropout hotspot lost router login dns nonet checking
```

Because `-1` sets the exit code, you can use it in scripts: `netpulse -1 >/dev/null && git push`.

## Install

Needs Python 3.9+ and nothing else (no dependencies).

```sh
# with pipx (recommended)
pipx install git+https://github.com/Swostik-Pokharel/netpulse

# or run from a clone without installing
git clone https://github.com/Swostik-Pokharel/netpulse && cd netpulse
python3 -m netpulse
```

Homebrew: coming soon (`brew install swostik-pokharel/tap/netpulse`).

Works on macOS and Linux, Python 3.9+. Every change is checked on both by CI (see the badge).

## Notes

- **Wifi name:** recent macOS hides the network name from terminal apps unless they have Location permission, so you'll usually see `Wi-Fi (en0)` instead.
- **Privacy:** the public IP comes from `api.ipify.org`. Turn it off with `--no-public-ip`. The other checks only talk to your router, your DNS server, 1.1.1.1 / 8.8.8.8 and captive.apple.com.

## Development

```sh
python3 -m unittest -v     # tests, no network needed
python3 -m netpulse        # run from source
scripts/check.sh           # everything CI checks: tests, build, install into a clean venv, run it
```

MIT licensed.
