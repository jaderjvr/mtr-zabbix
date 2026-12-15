import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "alertscripts"))
import mtr_discord as d

URL = "https://discord.com/api/webhooks/123/SEGREDO"


def run_data(loss):
    return {"status": 1, "error": "", "address": "10.0.0.9", "time": 1765750000,
            "dst": {"ip": "10.0.0.9", "loss": loss, "latency": 3.0, "reached": 1},
            "start": {"hop": 2 if loss else 0, "ip": "10.0.0.2" if loss else "", "previous_ip": "10.0.0.1"},
            "hops": [{"hop": 1, "ip": "10.0.0.1", "loss": 0.0, "latency": 1.0},
                     {"hop": 2, "ip": "10.0.0.9", "loss": loss, "latency": 3.0}],
            "report": "x"}


class ValidateTest(unittest.TestCase):
    def test_accepts_discord_urls(self):
        self.assertTrue(d.valid_webhook(URL))
        self.assertTrue(d.valid_webhook("https://discordapp.com/api/webhooks/1/abc?thread_id=5"))

    def test_rejects_other_hosts_and_schemes(self):
        for url in ("http://discord.com/api/webhooks/1/a", "https://evil.example/api/webhooks/1/a",
                    "https://discord.com.evil.example/api/webhooks/1/a", "file:///etc/passwd", "", "x"):
            self.assertFalse(d.valid_webhook(url), url)

    def test_test_base_env_extends_allowed_urls(self):
        with mock.patch.dict(os.environ, {"MTR_DISCORD_TEST_BASE": "http://127.0.0.1:9999/"}):
            self.assertTrue(d.valid_webhook("http://127.0.0.1:9999/hook"))


class PayloadTest(unittest.TestCase):
    def test_before_then_now_when_baseline_exists(self):
        p = d.build_payload("srv", "10.0.0.9", "MTR: perda", "Average", run_data(0), run_data(30))
        embeds = p["embeds"]
        self.assertEqual([e["image"]["url"] for e in embeds], ["attachment://antes.png", "attachment://agora.png"])
        self.assertIn("Antes", embeds[0]["title"])
        self.assertIn("Agora", embeds[1]["title"])
        self.assertEqual([a["filename"] for a in p["attachments"]], ["antes.png", "agora.png"])
        self.assertIn("MTR: perda", p["content"])

    def test_only_now_when_there_is_no_baseline(self):
        p = d.build_payload("srv", "10.0.0.9", "MTR: perda", "Average", None, run_data(30))
        self.assertEqual([e["image"]["url"] for e in p["embeds"]], ["attachment://agora.png"])
        self.assertIn("anterior", p["content"])

    def test_content_respects_discord_limit(self):
        p = d.build_payload("h" * 3000, "a", "e" * 3000, "s", None, run_data(30))
        self.assertLessEqual(len(p["content"]), 2000)


class MultipartTest(unittest.TestCase):
    def test_parts_in_order(self):
        body, ctype = d.build_multipart({"content": "oi"}, [("antes.png", b"AAA"), ("agora.png", b"BBB")])
        self.assertTrue(ctype.startswith("multipart/form-data; boundary="))
        text = body.decode("latin-1")
        self.assertLess(text.index("payload_json"), text.index('name="files[0]"'))
        self.assertLess(text.index('name="files[0]"'), text.index('name="files[1]"'))
        self.assertIn('filename="antes.png"', text)
        self.assertIn(b"AAA", body)


class PostTest(unittest.TestCase):
    def http_error(self, code, body=b"{}"):
        return urllib.error.HTTPError(URL, code, "x", {}, io.BytesIO(body))

    def test_retries_after_rate_limit(self):
        ok = mock.MagicMock()
        ok.__enter__.return_value.status = 204
        with mock.patch.object(d.urllib.request, "urlopen",
                               side_effect=[self.http_error(429, b'{"retry_after": 0.5}'), ok]) as op, \
                mock.patch.object(d.time, "sleep") as sleep:
            d.post(URL, b"x", "multipart/form-data; boundary=b")
        self.assertEqual(op.call_count, 2)
        sleep.assert_called_once_with(0.5)

    def test_gives_up_without_leaking_webhook_secret(self):
        with mock.patch.object(d.urllib.request, "urlopen", side_effect=self.http_error(404)), \
                mock.patch.object(d.time, "sleep"):
            with self.assertRaises(RuntimeError) as ctx:
                d.post(URL, b"x", "multipart/form-data; boundary=b")
        self.assertNotIn("SEGREDO", str(ctx.exception))
        self.assertIn("404", str(ctx.exception))


class MainTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = self._tmp.name
        folder = os.path.join(self.base, d.folder_name("10.0.0.9"))
        os.makedirs(folder)
        for name, loss in (("baseline.json", 0.0), ("last.json", 30.0)):
            with open(os.path.join(folder, name), "w") as f:
                json.dump(run_data(loss), f)

    def tearDown(self):
        self._tmp.cleanup()

    def call(self, argv):
        err = io.StringIO()
        with mock.patch.object(d, "BASE_DIR", self.base), contextlib.redirect_stderr(err):
            return d.main(argv), err.getvalue()

    def test_sends_two_images(self):
        with mock.patch.object(d, "post") as post:
            code, _ = self.call([URL, "srv", "10.0.0.9", "MTR: perda", "Average"])
        self.assertEqual(code, 0)
        body = post.call_args[0][1]
        self.assertEqual(body.count(b"\x89PNG"), 2)

    def test_missing_current_report_fails_with_clear_message(self):
        code, err = self.call([URL, "srv", "10.9.9.9", "e", "s"])
        self.assertEqual(code, 1)
        self.assertIn("10.9.9.9", err)

    def test_invalid_webhook_is_rejected_before_any_request(self):
        with mock.patch.object(d, "post") as post:
            code, err = self.call(["https://evil.example/x", "srv", "10.0.0.9", "e", "s"])
        self.assertEqual(code, 1)
        post.assert_not_called()
        self.assertNotIn("evil.example", err)

    def test_discord_failure_returns_error_code(self):
        with mock.patch.object(d, "post", side_effect=RuntimeError("Discord respondeu HTTP 500")):
            code, err = self.call([URL, "srv", "10.0.0.9", "e", "s"])
        self.assertEqual(code, 1)
        self.assertIn("500", err)

    def test_too_few_arguments(self):
        code, err = self.call([URL])
        self.assertEqual(code, 2)
        self.assertIn("Uso", err)

    def test_preview_writes_images_without_sending(self):
        out = os.path.join(self.base, "out")
        os.makedirs(out)
        with mock.patch.object(d, "post") as post:
            code, _ = self.call(["--preview", "10.0.0.9", out])
        self.assertEqual(code, 0)
        post.assert_not_called()
        self.assertEqual(sorted(os.listdir(out)), ["agora.png", "antes.png"])


if __name__ == "__main__":
    unittest.main()
