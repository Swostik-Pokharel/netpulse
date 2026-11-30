# netpulse: vision

## Problem
On a train using my phone's hotspot, the wifi icon says connected, but I can't tell if it actually works.
So I open a terminal and run `ping google.com`. That works, but it's ugly and only answers one question.

## Who it is for
Me, and anyone who lives in a terminal and uses flaky wifi (trains, cafés, hotspots, hotels).

## What done looks like
- One command, an answer in ~1 second, refreshing live like ping.
- One clear verdict (ONLINE / SLOW / LOGIN NEEDED / DNS BROKEN / OFFLINE / NO NETWORK) plus why.
- Common network info at a glance: interface, local/public IP, router, DNS.
- Installable with `brew install` and `pipx install`, public on GitHub.

## Out of scope
- Speed tests (download/upload bandwidth): slow and they use up hotspot data.
- Being a full monitoring tool (history files, graphs over days).
