import importlib.machinery
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

PATH = os.path.join(os.path.dirname(__file__), "..", "librenms", "check_mtr_route")
loader = importlib.machinery.SourceFileLoader("check_mtr_route", PATH)
spec = importlib.util.spec_from_loader(loader.name, loader)
c = importlib.util.module_from_spec(spec)
loader.exec_module(c)


def data(loss=0.0, status=1, when=1000, start=0, error=""):
    hops = [{"hop": 1, "ip": "10.0.0.1", "loss": 0.0, "latency": 1.0},
            {"hop": 2, "ip": "10.0.0.2", "loss": loss, "latency": 12.5}]
    return {"status": status, "error": error, "address": "10.0.0.2", "time": when,
            "dst": {"ip": "10.0.0.2", "loss": loss, "latency": 12.5, "reached": int(loss < 100)},
            "start": {"hop": start, "ip": "10.0.0.%d" % start if start else "", "previous_ip": ""},
            "hops": hops, "report": "x"}


class EvaluateTest(unittest.TestCase):
    def run_eval(self, d, now=1060):
        return c.evaluate(d, now, warn=2, crit=5)

    def test_healthy_is_ok_with_perfdata(self):
        code, line = self.run_eval(data(0))
        self.assertEqual(code, 0)
        self.assertTrue(line.startswith("MTR OK"))
        self.assertIn("| loss=0.0%;2;5 latency=12.5ms hops=2", line)

    def test_loss_above_critical_names_the_start_hop(self):
        code, line = self.run_eval(data(11, start=2))
        self.assertEqual(code, 2)
        self.assertIn("salto 2 (10.0.0.2)", line)

    def test_loss_between_warning_and_critical(self):
        self.assertEqual(self.run_eval(data(3, start=2))[0], 1)

    def test_no_data_yet_is_unknown(self):
        code, line = self.run_eval(None)
        self.assertEqual(code, 3)
        self.assertIn("primeira coleta", line)

    def test_stale_data_is_unknown(self):
        self.assertEqual(self.run_eval(data(0, when=1000), now=1000 + 3600)[0], 3)

    def test_failed_collection_is_unknown_and_single_line_without_pipe(self):
        code, line = self.run_eval(data(status=0, error="a|b\nc"))
        self.assertEqual(code, 3)
        self.assertNotIn("\n", line)
        self.assertNotIn("|", line)


class HistoryTest(unittest.TestCase):
    """A página do LibreNMS lê as coletas anteriores daqui."""

    def test_each_collection_is_kept_and_old_ones_are_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            old = os.path.join(folder, "history", "2000-01-01_000000.json")
            os.makedirs(os.path.dirname(old))
            with open(old, "w") as f:
                f.write("{}")
            os.utime(old, (1, 1))
            d = data(3, when=1700000000)
            c.save_history(folder, d, days=7)
            names = os.listdir(os.path.join(folder, "history"))
            self.assertEqual(len(names), 1)
            self.assertRegex(names[0], r"^\d{4}-\d\d-\d\d_\d{6}\.json$")
            with open(os.path.join(folder, "history", names[0])) as f:
                saved = json.load(f)
            self.assertEqual(saved["dst"]["loss"], 3)
            self.assertNotIn("report", saved)


class NotifyTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.sent = []

    def send(self, kind, current, baseline):
        self.sent.append(kind)

    def notify(self, d, send=None):
        c.notify(self.folder, d, data(0), crit=5, send=send or self.send)

    def test_sends_once_per_problem_and_once_on_recovery(self):
        for loss in (0, 11, 20, 0, 0, 30):
            self.notify(data(loss, start=2 if loss else 0))
        self.assertEqual(self.sent, ["problema", "normalizado", "problema"])

    def test_failed_send_is_retried_on_the_next_collection(self):
        def broken(*args):
            raise RuntimeError("sem rede")
        with self.assertRaises(RuntimeError):
            self.notify(data(11), send=broken)
        self.notify(data(11))
        self.assertEqual(self.sent, ["problema"])

    def test_failed_collection_changes_nothing(self):
        self.notify(data(11))
        self.notify(data(status=0))
        self.notify(data(11))
        self.assertEqual(self.sent, ["problema"])


class PayloadTest(unittest.TestCase):
    def test_problem_message_has_both_images_and_librenms_name(self):
        payload, files = c.message("problema", "Link X", data(11, start=2), data(0), crit=5)
        self.assertEqual(payload["username"], "LibreNMS MTR")
        self.assertEqual([n for n, _ in files], ["antes.png", "agora.png"])
        self.assertIn("Link X", payload["content"])
        self.assertIn("salto 2", payload["content"])

    def test_recovery_message_has_one_image(self):
        payload, files = c.message("normalizado", "Link X", data(0), data(0), crit=5)
        self.assertEqual([n for n, _ in files], ["agora.png"])
        self.assertIn("Normalizado", payload["content"])


class CheckFlowTest(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()

    def test_first_run_starts_a_background_collection_and_returns_unknown(self):
        with mock.patch.object(c, "BASE_DIR", self.base), mock.patch.object(c, "spawn") as spawn:
            code, _ = c.check(c.parse_args(["-H", "10.0.0.2"]), now=1000)
        self.assertEqual(code, 3)
        spawn.assert_called_once()

    def test_recent_result_does_not_start_another_collection(self):
        folder = os.path.join(self.base, "10.0.0.2")
        os.makedirs(folder)
        with open(os.path.join(folder, "last.json"), "w") as f:
            json.dump(data(0, when=1000), f)
        with mock.patch.object(c, "BASE_DIR", self.base), mock.patch.object(c, "spawn") as spawn:
            code, _ = c.check(c.parse_args(["-H", "10.0.0.2"]), now=1030)
        self.assertEqual(code, 0)
        spawn.assert_not_called()

    def test_parse_args_defaults_and_name(self):
        args = c.parse_args(["-H", "8.8.8.8", "--name", "Link principal", "-c", "10"])
        self.assertEqual((args.host, args.name, args.crit, args.warn, args.count), ("8.8.8.8", "Link principal", 10, 10, 60))


if __name__ == "__main__":
    unittest.main()
