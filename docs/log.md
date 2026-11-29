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
