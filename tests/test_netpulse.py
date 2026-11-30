"""Run with: python3 -m unittest -v   (no network needed, no dependencies)."""

import os
import re
import struct
import unittest

from netpulse import netinfo, probes
from netpulse.netinfo import NetInfo
from netpulse.probes import LOGIN_PAGE, Result
from netpulse.status import State, verdict
from netpulse import simulate
from netpulse.themes import THEMES, TOKYO_NIGHT, VOID
from netpulse.ui import Bars, Style, bar_graph, clip, render, speed_index, table, visible_len

CONNECTED = NetInfo(interface="en0", kind="Wi-Fi", local_ip="172.20.10.4",
                    gateway="172.20.10.1", dns=["172.20.10.1"])


def state(**kw) -> State:
    s = State(net=kw.pop("net", CONNECTED))
    if "internet" in kw:
        s.record(kw.pop("internet"))
    for k, v in kw.items():
        setattr(s, k, v)
    return s


class Parsers(unittest.TestCase):
    def test_mac_route(self):
        out = "   route to: default\ndestination: default\n    gateway: 192.168.1.1\n  interface: en0\n"
        self.assertEqual(netinfo.parse_route_get(out), ("192.168.1.1", "en0"))

    def test_linux_route(self):
        out = "default via 10.0.0.1 dev wlp2s0 proto dhcp metric 600\n"
        self.assertEqual(netinfo.parse_ip_route(out), ("10.0.0.1", "wlp2s0"))
        self.assertEqual(netinfo.parse_ip_route(""), (None, None))

    def test_nameservers_dedupe(self):
        scutil = "  nameserver[0] : 1.1.1.1\n  nameserver[1] : 8.8.8.8\n  nameserver[0] : 1.1.1.1\n"
        self.assertEqual(netinfo.parse_nameservers(scutil), ["1.1.1.1", "8.8.8.8"])
        self.assertEqual(netinfo.parse_nameservers("nameserver 127.0.0.53\n"), ["127.0.0.53"])

    def test_ssid_redacted(self):
        self.assertIsNone(netinfo.parse_ssid("  SSID : <redacted>\n"))
        self.assertEqual(netinfo.parse_ssid("  SSID : Train WiFi\n"), "Train WiFi")

    def test_hardware_ports(self):
        out = "Hardware Port: Wi-Fi\nDevice: en0\nEthernet Address: x\n\nHardware Port: Thunderbolt 1\nDevice: en1\n"
        self.assertEqual(netinfo.parse_hardware_ports(out, "en0"), "Wi-Fi")
        self.assertIsNone(netinfo.parse_hardware_ports(out, "en9"))

    def test_ping_time(self):
        self.assertEqual(probes.parse_ping_ms("64 bytes from 1.1.1.1: icmp_seq=0 ttl=57 time=12.345 ms"), 12.345)
        self.assertEqual(probes.parse_ping_ms("time<1 ms"), 1.0)
        self.assertIsNone(probes.parse_ping_ms("Request timeout for icmp_seq 0"))


class Dns(unittest.TestCase):
    def test_query_packet(self):
        pkt = probes.build_dns_query("google.com", 0x1234)
        self.assertEqual(pkt[:2], b"\x12\x34")
        self.assertIn(b"\x06google\x03com\x00", pkt)
        self.assertEqual(pkt[-4:], b"\x00\x01\x00\x01")

    def test_reply_check(self):
        good = struct.pack("!HHHHHH", 7, 0x8180, 1, 1, 0, 0)
        nxdomain = struct.pack("!HHHHHH", 7, 0x8183, 1, 0, 0, 0)
        self.assertTrue(probes.dns_reply_ok(good, 7))
        self.assertFalse(probes.dns_reply_ok(good, 8))  # someone else's answer
        self.assertFalse(probes.dns_reply_ok(nxdomain, 7))


class Verdicts(unittest.TestCase):
    def label(self, s):
        return verdict(s).label

    def test_no_network(self):
        self.assertEqual(self.label(state(net=NetInfo())), "NO NETWORK")

    def test_online(self):
        s = state(internet=Result(True, 20), gateway=Result(True, 3), dns=Result(True, 10), web=Result(True, 50))
        self.assertEqual(self.label(s), "ONLINE")
        self.assertTrue(verdict(s).online)

    def test_router_down(self):
        s = state(internet=Result(False, detail="timed out"), gateway=Result(False, detail="no reply"))
        v = verdict(s)
        self.assertEqual(v.label, "OFFLINE")
        self.assertIn("router", v.hint)
        self.assertFalse(v.online)

    def test_wifi_but_no_internet(self):
        s = state(internet=Result(False), gateway=Result(True, 3))
        self.assertIn("no internet", verdict(s).hint)

    def test_captive_portal_wins(self):
        s = state(internet=Result(True, 20), web=Result(False, detail=LOGIN_PAGE))
        self.assertEqual(self.label(s), "LOGIN NEEDED")

    def test_dns_broken(self):
        s = state(internet=Result(True, 20), dns=Result(False, detail="timed out"))
        self.assertEqual(self.label(s), "DNS BROKEN")

    def test_slow_and_lossy(self):
        self.assertEqual(self.label(state(internet=Result(True, 800))), "SLOW")
        self.assertIn("sluggish", verdict(state(internet=Result(True, 200))).hint)
        s = state()
        for ok in [True, False, False, False, True]:  # last one got through
            s.record(Result(ok, 20 if ok else None))
        self.assertEqual(self.label(s), "SLOW")
        self.assertEqual((s.sent, s.lost), (5, 3))  # 60% loss


class Streak(unittest.TestCase):
    def test_lost_packet_resets_streak(self):
        s = State()
        s.record(Result(True, 20), now=100.0)
        s.record(Result(True, 20), now=101.0)
        self.assertEqual(s.stable_since, 100.0)  # started at the first good reply
        s.record(Result(False), now=102.0)
        self.assertIsNone(s.stable_since)
        s.record(Result(True, 20), now=103.0)
        self.assertEqual(s.stable_since, 103.0)


class Drawing(unittest.TestCase):
    def test_bar_graph(self):
        plain = Style(False)
        # 10 ms = full height, lost = × at the bottom, no sample yet = a faint ▁ baseline
        self.assertEqual(bar_graph([10, None], plain, 5, 2), ["  █  ", "▁ █ ×"])
        self.assertEqual(bar_graph([600], plain, 1, 2), [" ", "▁"])  # very slow: a tiny stub
        self.assertEqual(bar_graph([10] * 50, plain, 5, 1), ["█ █ █"])  # only the newest that fit

    def test_bars_glide(self):
        bars = Bars()
        self.assertEqual(bars.step([1.0], now=0.0), [0.0])  # first frame: starts flat
        up = bars.step([1.0], now=0.1)[0]
        self.assertTrue(0.5 < up < 1.0)  # rises most of the way in 0.1 s, not instantly
        bars.step([1.0], now=2.0)
        down = bars.step([0.0], now=2.1)[0]
        self.assertTrue(down > 0.5)  # falls slower than it rises, like cava

    def test_speed_colours_warm_up(self):
        self.assertEqual(speed_index(15), 79)    # teal-green
        self.assertEqual(speed_index(250), 215)  # orange
        self.assertEqual(speed_index(2000), 203)  # red

    def test_lost_goes_full_red(self):
        s = state(internet=Result(False, detail="timed out"), gateway=Result(False, detail="no reply"))
        lines = render(s, Style(True), 80, now=0)
        self.assertIn("38;5;196m●", lines[0])  # bright red dot
        self.assertIn("CONNECTION LOST", lines[0])
        self.assertIn("38;5;124m●", render(s, Style(True), 80, now=1)[0])  # pulses to dark red
        for line in lines[1:]:
            self.assertTrue(line.startswith("\x1b[38;5;203m"))  # everything below is red

    def test_clip_keeps_colour_codes_whole(self):
        s = Style(True)("hello world", "38;5;114")
        self.assertEqual(visible_len(clip(s, 5)), 5)
        self.assertNotIn("\x1b[38;5", clip(s, 5)[-6:])

    def test_table_aligned(self):
        paint = Style(True)
        rows = table([("router", paint("4 ms", "38;5;77")), ("wi-fi", "a-very-long-network-name"), ("ip", "")], paint)
        self.assertEqual(len({visible_len(r) for r in rows}), 1)  # every line the same width, long values cut
        self.assertIn("…", rows[2])
        self.assertTrue(rows[0].endswith("┐\x1b[0m") and "┴" in rows[-1])

    def test_fits_60_by_10(self):
        for caption, s in simulate.frames(list(simulate.BY_NAME), ticks=2):
            for width in (60, 200):  # a wide terminal doesn't stretch it
                lines = render(s, Style(True), width)
                self.assertLessEqual(len(lines), 10, caption)
                self.assertTrue(all(visible_len(line) < 60 for line in lines), caption)

    def test_clip_without_colour_adds_no_codes(self):
        self.assertEqual(clip("hello world", 5), "hello")

    def test_fits_every_width(self):
        s = state(internet=Result(True, 20), gateway=Result(True, 3), dns=Result(True, 10), web=Result(True, 40))
        s.public_ip = "203.0.113.7"
        for _ in range(300):
            s.record(Result(True, 30))
        for width in (30, 40, 60, 120, 200):
            for live in (True, False):
                for line in render(s, Style(True), width, live=live):
                    self.assertLess(visible_len(line), min(width, 140))
        once = "\n".join(render(s, Style(False), 100, live=False))
        self.assertNotIn("█", once)  # no graph
        self.assertNotIn("min/avg/max", once)  # --once: no graph, no stats

    def test_graph_beside_or_under(self):
        s = state(internet=Result(True, 20))
        wide, narrow = render(s, Style(False), 100), render(s, Style(False), 40)
        self.assertEqual(len(narrow), len(wide) + 2)  # narrow: 2 graph rows under the table

    def test_hotspot_label(self):
        text = "\n".join(render(state(internet=Result(True, 20)), Style(False)))
        self.assertIn("iPhone", text)

    def test_every_simulation_renders(self):
        for _caption, s in simulate.frames(list(simulate.BY_NAME), ticks=2):
            for width in (40, 100):
                self.assertTrue(render(s, Style(True), width))
        labels = set()
        for name in simulate.BY_NAME:
            *_, (_, s) = simulate.frames([name], ticks=6)
            labels.add(verdict(s).label)
        # the simulations cover every verdict the UI can show
        self.assertEqual(labels, {"ONLINE", "SLOW", "OFFLINE", "LOGIN NEEDED", "DNS BROKEN", "NO NETWORK", "CHECKING"})


class Themes(unittest.TestCase):
    def codes(self, lines):
        """Every 256-colour number used in some coloured lines."""
        return {int(n) for n in re.findall(r"38;5;(\d+)", "\n".join(lines))}

    def test_every_theme_draws_every_situation(self):
        for theme in THEMES.values():
            for caption, s in simulate.frames(list(simulate.BY_NAME), ticks=2):
                lines = render(s, Style(True, theme), 60, now=0)
                self.assertTrue(lines and all(visible_len(x) < 60 for x in lines), (theme.name, caption))
                self.assertTrue(self.codes(lines) <= set(range(256)))

    def test_themes_look_different(self):
        *_, (_, s) = simulate.frames(["fast"], ticks=2)
        tokyo = self.codes(render(s, Style(True, TOKYO_NIGHT), 60, now=0))
        self.assertIn(51, tokyo)  # neon cyan bars when fast
        self.assertFalse(tokyo & {79, 114})  # none of solarpunk's greens

    def test_void_is_greyscale(self):
        greys = set(range(232, 256)) | {16, 231}  # the grey ramp, plus pure black and white
        for name in simulate.BY_NAME:
            *_, (_, s) = simulate.frames([name], ticks=2)
            for now in (0, 1):  # both halves of the "lost" pulse
                self.assertTrue(self.codes(render(s, Style(True, VOID), 60, now=now)) <= greys, name)

    def test_simulate_piped_prints_plain_frames(self):
        import contextlib
        import io
        from netpulse.cli import main
        buf = io.StringIO()  # not a terminal, like CI logs or `| less`
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["--simulate", "lost", "--no-color"]), 0)
        text = buf.getvalue()
        self.assertIn("CONNECTION LOST", text)
        self.assertNotIn("\x1b[", text)  # no cursor movement or colour codes

    def test_theme_flag_and_env(self):
        from netpulse.cli import parse_args
        self.assertEqual(parse_args(["--theme", "void"]).theme, "void")
        os.environ["NETPULSE_THEME"] = "tokyo-night"
        try:
            self.assertEqual(parse_args([]).theme, "tokyo-night")
            os.environ["NETPULSE_THEME"] = "nonsense"
            self.assertEqual(parse_args([]).theme, "solarpunk")  # a typo falls back, no crash
        finally:
            del os.environ["NETPULSE_THEME"]


if __name__ == "__main__":
    unittest.main()
