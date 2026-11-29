# netpulse

**A prettier `ping google.com`.** On a train, in a café or on your phone's hotspot, the wifi icon says connected, but is it *actually* working? `netpulse` tells you in about a second.

```
 netpulse v0.1.0                                 ctrl-c to quit
 ╭─────────────────────────────────────────────────────────────╮
 │ ● ONLINE  18 ms           ▂▂▁▃▂▁▁▂▅▂▁▂▂×▂▁▂                 │
 │ you're good to go                                           │
 ╰─────────────────────────────────────────────────────────────╯

 NETWORK
  on        Wi-Fi (en0)  iPhone hotspot
  local ip  172.20.10.4
  router    172.20.10.1
  dns       172.20.10.1
  public ip 203.0.113.7

 CHECKS
  ✓ router    3.8 ms        ping 172.20.10.1
  ✓ dns       24 ms         google.com
  ✓ internet  18 ms         1.1.1.1:443
  ✓ web       54 ms         no login needed

 17 sent · 6% loss · min/avg/max 12/21/88 ms
```

## What it checks

| check    | how                                                    | if it fails                              |
|----------|--------------------------------------------------------|------------------------------------------|
| router   | one `ping` to your gateway                             | weak signal / hotspot went to sleep      |
| dns      | a DNS question sent straight to your DNS server        | websites by name won't load              |
| internet | TCP connect to 1.1.1.1 and 8.8.8.8 on port 443         | wifi is up but there's no internet       |
| web      | fetches Apple's captive-portal test page               | the wifi wants you to log in (train/café) |

It sums that up as one verdict: **ONLINE**, **SLOW**, **LOGIN NEEDED**, **DNS BROKEN**, **OFFLINE** or **NO NETWORK**.

## Use

```sh
netpulse            # live view, refreshes every second (ctrl-c to quit)
netpulse -1         # check once and exit; exit code 0 = online, 1 = not
netpulse -i 2       # check every 2 seconds
netpulse --no-public-ip --no-color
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

Homebrew: coming soon.

Works on macOS and Linux.

## Notes

- **Wifi name:** recent macOS hides the network name from terminal apps unless they have Location permission, so you'll usually see `Wi-Fi (en0)` instead.
- **Privacy:** the public IP comes from `api.ipify.org`. Turn it off with `--no-public-ip`. The other checks only talk to your router, your DNS server, 1.1.1.1 / 8.8.8.8 and captive.apple.com.

## Development

```sh
python3 -m unittest -v     # tests, no network needed
python3 -m netpulse        # run from source
```

MIT licensed.
