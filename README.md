# netpulse

**A prettier `ping google.com`.** On a train, in a café or on your phone's hotspot, the wifi icon says connected, but is it *actually* working? `netpulse` tells you in about a second.

```
● ONLINE  18 ms · all green, go                                        netpulse
┌─────────────┬────────────────┐   ⠈⠁  ⠐    ⠄ ⠄       ⠁       ⠉  ⢸ ⠁⠈⠁   ⠐⠠⠑
│ router      │       3.8 ms ● │    ⠐ ⠈      ⢀⠠⠁   ⢀ ⠁   ⠁ ⢀⠠⠁⠂    ⡀     ⠄  ⠄⢀
│ dns         │        24 ms ● │   ⠂ ⡠   ⣀⡀  ⠁ ⢀⠄⢄ ⠄⠂ ⠂⠌ ⠁⡀⠂⠈  ⡀ ⠐ ⠈ ⡀⠑ ⠁⠈   ⡈
│ internet    │        18 ms ● │  ⠡   ⠂⡀⠢ ⠐⠊⠐   ⠈ ⠄ ⠈⢀  ⠒⠠⢀⠐ ⠠⠢ ⠄ ⠐⠂ ⠈  ⢀ ⡀⠠⢀ ⠑⡀
│ web         │           ok ● │
├─────────────┼────────────────┤
│ wi-fi       │ “home” en0     │
│ ip          │ 172.20.10.4    │
│ gateway     │ 172.20.10.1    │
│ public      │ 203.0.113.7    │
├─────────────┼────────────────┤
│ stable      │ 2m 13s         │
│ loss        │ 2% of 42       │
│ min/avg/max │ 9 / 21 / 88 ms │
└─────────────┴────────────────┘
```

A status line, a retro table and a dot graph, drawn inline and updated every second. **The colours follow the speed**:

- The `●` and the verdict are green when replies are fast, then warm through moss and gold to orange as they slow down.
- The **dot graph** on the right plots every check: one dot per reply, *higher = faster*, each coloured by its own speed.
  On a narrow terminal it moves under the table.
- **Connection lost?** The dot and label turn red and pulse, and everything under them goes red too. The graph keeps its shape,
  so you can see exactly when it dropped (`×` = lost packet).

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
