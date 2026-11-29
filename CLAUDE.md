# netpulse

## What it is
A prettier `ping google.com`: a terminal tool that says in ~1s whether the wifi actually works.
Full vision in docs/vision.md.

## Stack
Python 3.9+, standard library only (no dependencies, on purpose: easy brew formula, easy to read).

## Run / test
- `python3 -m netpulse` (live) / `python3 -m netpulse -1` (once)
- `python3 -m unittest -v` (no network needed)

## Layout
- `netinfo.py`: ask the OS for interface/IPs/gateway/DNS (parsers are pure + tested)
- `probes.py`: the checks, each returns a `Result`
- `status.py`: `State` + `verdict()` (pure logic)
- `ui.py`: State -> coloured lines; `cli.py`: flags, threads, the redraw loop

## Conventions
- No third-party dependencies. Ask before adding one.
- Every check must have a timeout of 1–3s; nothing may block the redraw loop.
- Must work on macOS and Linux; anything OS-specific goes through `IS_MAC` in netinfo.py.

## Docs
- docs/vision.md: why and what
- docs/log.md: session log (append an entry after each task)
