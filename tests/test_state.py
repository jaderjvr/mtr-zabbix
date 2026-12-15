import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "externalscripts"))
sys.path.insert(0, os.path.join(HERE, "..", "alertscripts"))
import mtr_route as m
import mtr_discord


def data(loss, status=1):
    return {"status": status, "dst": {"loss": loss}, "time": 1}


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class StoreStateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = self._tmp.name
        self.folder = os.path.join(self.base, "10.0.0.1")

    def tearDown(self):
        self._tmp.cleanup()

    def test_good_run_updates_last_and_baseline(self):
        m.store_state(self.base, "10.0.0.1", data(0), 5)
        self.assertEqual(read(os.path.join(self.folder, "last.json"))["dst"]["loss"], 0)
        self.assertEqual(read(os.path.join(self.folder, "baseline.json"))["dst"]["loss"], 0)

    def test_bad_run_keeps_previous_good_baseline(self):
        m.store_state(self.base, "10.0.0.1", data(0), 5)
        m.store_state(self.base, "10.0.0.1", data(40), 5)
        self.assertEqual(read(os.path.join(self.folder, "last.json"))["dst"]["loss"], 40)
        self.assertEqual(read(os.path.join(self.folder, "baseline.json"))["dst"]["loss"], 0)

    def test_first_run_bad_has_no_baseline(self):
        m.store_state(self.base, "10.0.0.1", data(100), 5)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "baseline.json")))

    def test_failed_collection_is_never_baseline(self):
        m.store_state(self.base, "10.0.0.1", {"status": 0, "error": "x", "time": 1}, 5)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "baseline.json")))

    def test_loss_equal_to_threshold_still_counts_as_good(self):
        m.store_state(self.base, "10.0.0.1", data(5), 5)
        self.assertTrue(os.path.exists(os.path.join(self.folder, "baseline.json")))

    def test_no_temporary_files_left(self):
        m.store_state(self.base, "10.0.0.1", data(0), 5)
        self.assertEqual(sorted(os.listdir(self.folder)), ["baseline.json", "last.json"])

    def test_main_uses_fourth_argument_as_threshold(self):
        with mock.patch.object(m, "OUTPUT_DIR", self.base), \
                mock.patch.object(m, "collect", return_value=dict(data(3), report="r")), \
                mock.patch("builtins.print"):
            m.main(["10.0.0.1", "10", "30", "2"])
        self.assertFalse(os.path.exists(os.path.join(self.folder, "baseline.json")))
        with mock.patch.object(m, "OUTPUT_DIR", self.base), \
                mock.patch.object(m, "collect", return_value=dict(data(3), report="r")), \
                mock.patch("builtins.print"):
            m.main(["10.0.0.1", "10", "30", "5"])
        self.assertTrue(os.path.exists(os.path.join(self.folder, "baseline.json")))

    def test_main_ignores_unexpanded_threshold_macro(self):
        with mock.patch.object(m, "OUTPUT_DIR", self.base), \
                mock.patch.object(m, "collect", return_value=dict(data(0), report="r")), \
                mock.patch("builtins.print"):
            m.main(["10.0.0.1", "10", "30", "{$MTR.LOSS.MAX}"])
        self.assertTrue(os.path.exists(os.path.join(self.folder, "baseline.json")))

    def test_collect_includes_address_and_time(self):
        out = m.collect("--bad", 10)
        self.assertEqual(out["address"], "--bad")
        self.assertIsInstance(out["time"], int)

    def test_folder_name_matches_alert_script(self):
        for address in ("10.0.0.1", "host.example.com", "../..", "a b/c", "2001:db8::1"):
            self.assertEqual(m.folder_name(address), mtr_discord.folder_name(address))


if __name__ == "__main__":
    unittest.main()
