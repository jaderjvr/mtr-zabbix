import os
import struct
import sys
import unittest
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "alertscripts"))
import mtr_image as img


def decode(png):
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, size = 8, b"", None
    while pos < len(png):
        length, kind = struct.unpack(">I4s", png[pos:pos + 8])
        body = png[pos + 8:pos + 8 + length]
        crc = struct.unpack(">I", png[pos + 8 + length:pos + 12 + length])[0]
        assert crc == zlib.crc32(kind + body), kind
        if kind == b"IHDR":
            size = struct.unpack(">II", body[:8])
            assert body[8:10] == b"\x08\x02"  # 8 bits, RGB
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    raw = zlib.decompress(idat)
    w, h = size
    assert len(raw) == h * (1 + 3 * w)
    return w, h, raw


def sample(*losses, ip_len=None, start=0):
    hops = [{"hop": i + 1, "ip": "10.0.0.%d" % (i + 1), "loss": float(l), "latency": 3.5}
            for i, l in enumerate(losses)]
    if ip_len:
        hops[0]["ip"] = "2001:db8:aaaa:bbbb:cccc:dddd:eeee:ffff"
    last = losses[-1]
    return {"status": 1, "error": "", "address": "alvo.example.com", "time": 1765750000,
            "dst": {"ip": hops[-1]["ip"], "loss": float(last), "latency": 3.5, "reached": 1},
            "start": {"hop": start, "ip": "10.0.0.%d" % start if start else "",
                      "previous_ip": "10.0.0.%d" % (start - 1) if start > 1 else ""},
            "hops": hops, "report": "x"}


def with_names(data):
    for h in data["hops"]:
        h["name"] = "router%d.exemplo.net" % h["hop"]
        h["asn"] = "AS64500"
    return data


class FontTest(unittest.TestCase):
    def test_all_needed_characters_exist(self):
        for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.:-%()?/><_ ,":
            self.assertIn(ch, img.FONT, ch)
            self.assertEqual(len(img.FONT[ch]), 7)
            self.assertTrue(all(0 <= row < 32 for row in img.FONT[ch]))


class RenderTest(unittest.TestCase):
    def render(self, data):
        return img.render_report(data, "AGORA", img.RED)

    def test_valid_png(self):
        w, h, _ = decode(self.render(sample(0, 0, 40, 12, start=3)))
        self.assertGreater(w, 400)
        self.assertGreater(h, 150)

    def test_more_hops_make_taller_image(self):
        _, h_small, _ = decode(self.render(sample(0, 0, 0)))
        _, h_big, _ = decode(self.render(sample(*([0] * 12))))
        self.assertGreater(h_big, h_small)

    def test_long_ipv6_makes_wider_image(self):
        w_v4, _, _ = decode(self.render(sample(0, 0)))
        w_v6, _, _ = decode(self.render(sample(0, 0, ip_len=39)))
        self.assertGreater(w_v6, w_v4)

    def test_loss_hops_are_drawn_in_red(self):
        def raw(data):  # cabeçalho verde, para o vermelho só aparecer se houver perda
            return decode(img.render_report(data, "ANTES", img.GREEN))[2]
        red = bytes(img.LOSS)
        self.assertTrue(red in raw(sample(0, 30, 30, start=2)))
        self.assertFalse(red in raw(sample(0, 0, 0)))

    def test_failed_collection_renders_error_text(self):
        failed = {"status": 0, "error": "Name does not resolve\nsegunda linha", "address": "x", "time": 1}
        decode(self.render(failed))

    def test_unknown_characters_do_not_fail(self):
        data = sample(0, 0)
        data["hops"][0]["ip"] = "é???\t☃"
        data["address"] = "ação\x00"
        decode(self.render(data))

    def test_very_long_address_is_clipped(self):
        data = sample(0, 0)
        data["address"] = "a" * 500
        w, _, _ = decode(self.render(data))
        self.assertLess(w, 2000)

    def test_dns_names_add_a_line_per_hop_and_asn_does_not_break_layout(self):
        _, h_plain, _ = decode(self.render(sample(0, 0, 0)))
        _, h_named, _ = decode(self.render(with_names(sample(0, 0, 0))))
        self.assertGreater(h_named, h_plain)

    def test_old_saved_reports_without_name_and_asn_still_render(self):
        data = sample(0, 30, start=2)
        for h in data["hops"]:
            h.pop("name", None)
            h.pop("asn", None)
        decode(self.render(data))

    def test_long_dns_name_is_clipped(self):
        data = with_names(sample(0, 0))
        data["hops"][0]["name"] = "a" * 400
        w, _, _ = decode(self.render(data))
        self.assertLess(w, 2000)

    def test_unreachable_destination(self):
        data = sample(0, 100, start=2)
        data["dst"]["reached"] = 0
        decode(self.render(data))


if __name__ == "__main__":
    unittest.main()
