import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "externalscripts"))
import mtr_route as m


def hops(*losses, ips=None):
    ips = ips or ["10.0.0.%d" % (i + 1) for i in range(len(losses))]
    return [m.Hop(i + 1, ip, float(loss), 1.5) for i, (ip, loss) in enumerate(zip(ips, losses))]


def mtr_json(*losses):
    return {"report": {"hubs": [
        {"count": str(h.n), "host": h.ip, "Loss%": h.loss, "Avg": h.avg} for h in hops(*losses)]}}


class AnalyzeTest(unittest.TestCase):
    def test_no_loss(self):
        r = m.analyze(hops(0, 0, 0), "10.0.0.3")
        self.assertEqual((r.loss, r.start, r.reached), (0, None, True))

    def test_ignores_isolated_middle_loss(self):
        self.assertIsNone(m.analyze(hops(0, 0, 0, 40, 0, 0), "10.0.0.6").start)

    def test_start_of_continuous_loss(self):
        r = m.analyze(hops(0, 0, 0, 40, 0, 12, 10, 11), "10.0.0.8")
        self.assertEqual((r.start.n, r.loss, r.previous_ip), (6, 11, "10.0.0.5"))

    def test_loss_from_first_hop(self):
        r = m.analyze(hops(10, 10, 10), "10.0.0.3")
        self.assertEqual((r.start.n, r.previous_ip), (1, ""))

    def test_unreachable(self):
        r = m.analyze(hops(0, 0, 100, ips=["10.0.0.1", "10.0.0.2", "???"]), "8.8.8.8")
        self.assertEqual((r.reached, r.loss, r.start.n, r.previous_ip), (False, 100, 3, "10.0.0.2"))

    def test_unreachable_when_last_responder_has_no_loss(self):
        r = m.analyze(hops(0, 0), "8.8.8.8")
        self.assertEqual((r.loss, r.start.n, r.start.ip, r.previous_ip), (100, 3, "???", "10.0.0.2"))

    def test_parse_report_coerces_strings(self):
        self.assertEqual(m.parse_report(mtr_json(0))[0].n, 1)


class CollectTest(unittest.TestCase):
    def fake_run(self, *losses):
        out = json.dumps(mtr_json(*losses))
        return mock.patch.object(m.subprocess, "run",
                                 return_value=subprocess.CompletedProcess([], 0, out, ""))

    def test_success(self):
        with self.fake_run(0, 20, 20):
            data = m.collect("10.0.0.3", 10)
        self.assertEqual(data["status"], 1)
        self.assertEqual(data["start"], {"hop": 2, "ip": "10.0.0.2", "previous_ip": "10.0.0.1"})
        self.assertEqual(len(data["hops"]), 3)
        self.assertIn("Perda iniciou no salto 2 (10.0.0.2), depois de 10.0.0.1", data["report"])

    def test_no_loss_start_is_zero(self):
        with self.fake_run(0, 0):
            data = m.collect("10.0.0.2", 10)
        self.assertEqual(data["start"]["hop"], 0)
        self.assertIn("Sem perda", data["report"])

    def assert_error(self, data, text):
        self.assertEqual(data["status"], 0)
        self.assertIn(text, data["error"])
        self.assertNotIn("dst", data)

    def test_rejects_option_like_address(self):
        with mock.patch.object(m.subprocess, "run") as run:
            self.assert_error(m.collect("--help", 10), "inválido")
        run.assert_not_called()

    def test_dns_failure(self):
        with mock.patch.object(m.socket, "getaddrinfo", side_effect=OSError("nome desconhecido")):
            self.assert_error(m.collect("nao.existe.invalid", 10), "nome desconhecido")

    def test_mtr_missing(self):
        with mock.patch.object(m.subprocess, "run", side_effect=FileNotFoundError("mtr")):
            self.assert_error(m.collect("10.0.0.1", 10), "mtr")

    def test_mtr_without_permission(self):
        with mock.patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess(
                [], 1, "", "Failure to open raw sockets")):
            self.assert_error(m.collect("10.0.0.1", 10), "raw sockets")

    def test_mtr_timeout(self):
        with mock.patch.object(m.subprocess, "run", side_effect=subprocess.TimeoutExpired("mtr", 1)):
            self.assert_error(m.collect("10.0.0.1", 10), "tempo")


class SaveTest(unittest.TestCase):
    def test_save_and_remove_old(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.path.join(d, "1.1.1.1", "antigo.txt")
            os.makedirs(os.path.dirname(old))
            open(old, "w").close()
            past = time.time() - 31 * 86400
            os.utime(old, (past, past))
            m.save(d, "1.1.1.1", "relatorio", 30)
            files = os.listdir(os.path.join(d, "1.1.1.1"))
            self.assertEqual(len(files), 1)
            self.assertNotIn("antigo.txt", files)

    def test_unsafe_address_stays_inside_directory(self):
        with tempfile.TemporaryDirectory() as d:
            m.save(d, "../..", "x", 30)
            self.assertEqual(len(os.listdir(d)), 1)

    def test_main_prints_json_when_directory_is_not_writable(self):
        out = io.StringIO()
        with mock.patch.object(m, "collect", return_value={"status": 1, "report": "x"}), \
                mock.patch.object(m, "save", side_effect=PermissionError("negado")), \
                contextlib.redirect_stdout(out):
            self.assertEqual(m.main(["10.0.0.1"]), 0)
        self.assertIn("negado", json.loads(out.getvalue())["warning"])


if __name__ == "__main__":
    unittest.main()


class AsnAndDnsTest(unittest.TestCase):
    def hub(self, host, asn=None, count=1):
        h = {"count": count, "host": host, "Loss%": 0.0, "Avg": 2.0,
             "Snt": 60, "Last": 1.5, "Best": 1.1, "Wrst": 9.9, "StDev": 0.7}
        if asn is not None:
            h["ASN"] = asn
        return h

    def parse(self, *hubs):
        return m.parse_report({"report": {"hubs": list(hubs)}})

    def test_name_and_ip_are_split(self):
        hop = self.parse(self.hub("dns.google (8.8.8.8)", "AS15169"))[0]
        self.assertEqual((hop.ip, hop.name, hop.asn), ("8.8.8.8", "dns.google", "AS15169"))

    def test_name_equal_to_ip_means_no_dns_name(self):
        hop = self.parse(self.hub("172.25.0.1 (172.25.0.1)", "AS???"))[0]
        self.assertEqual((hop.ip, hop.name, hop.asn), ("172.25.0.1", "", ""))

    def test_unknown_hop_keeps_question_marks(self):
        hop = self.parse(self.hub("???"))[0]
        self.assertEqual((hop.ip, hop.name, hop.asn), ("???", "", ""))

    def test_ipv6_with_name(self):
        hop = self.parse(self.hub("r1.example.net (2001:db8::1)", "AS64500"))[0]
        self.assertEqual((hop.ip, hop.name), ("2001:db8::1", "r1.example.net"))

    def test_plain_ip_without_parentheses_still_works(self):
        hop = self.parse(self.hub("10.0.0.1"))[0]
        self.assertEqual((hop.ip, hop.name, hop.asn), ("10.0.0.1", "", ""))

    def test_destination_is_recognised_when_host_has_a_name(self):
        hops = self.parse(self.hub("gw.local (10.0.0.1)", "AS???", 1), self.hub("dns.google (8.8.8.8)", "AS15169", 2))
        self.assertTrue(m.analyze(hops, "8.8.8.8").reached)

    def test_mtr_is_called_with_asn_and_ip_options_and_without_no_dns(self):
        with mock.patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess(
                [], 0, json.dumps({"report": {"hubs": []}}), "")) as run:
            m.run_mtr("8.8.8.8", 5)
        args = run.call_args[0][0]
        self.assertIn("--aslookup", args)
        self.assertIn("--show-ips", args)
        self.assertNotIn("-n", args)

    def test_collect_output_and_report_include_name_and_asn(self):
        out = json.dumps({"report": {"hubs": [self.hub("gw.local (10.0.0.1)", "AS???", 1),
                                              self.hub("dns.google (8.8.8.8)", "AS15169", 2)]}})
        with mock.patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, out, "")), \
                mock.patch.object(m, "resolve", return_value="8.8.8.8"):
            data = m.collect("8.8.8.8", 5)
        self.assertEqual(data["hops"][1]["name"], "dns.google")
        self.assertEqual(data["hops"][1]["asn"], "AS15169")
        self.assertEqual(data["hops"][0]["ip"], "10.0.0.1")
        self.assertIn("AS15169", data["report"])
        self.assertIn("dns.google", data["report"])


class LatencyColumnsTest(unittest.TestCase):
    def test_parse_report_reads_all_latency_columns(self):
        hop = m.parse_report({"report": {"hubs": [{"count": 1, "host": "10.0.0.1", "Loss%": 2.5, "Avg": 2.0,
                                                   "Snt": 60, "Last": 1.5, "Best": 1.1, "Wrst": 9.9, "StDev": 0.7}]}})[0]
        self.assertEqual((hop.sent, hop.last, hop.best, hop.worst, hop.stdev), (60, 1.5, 1.1, 9.9, 0.7))

    def test_missing_latency_columns_default_to_zero(self):
        hop = m.parse_report({"report": {"hubs": [{"count": 1, "host": "10.0.0.1", "Loss%": 0, "Avg": 2.0}]}})[0]
        self.assertEqual((hop.sent, hop.last, hop.best, hop.worst, hop.stdev), (0, 0.0, 0.0, 0.0, 0.0))

    def test_collect_output_has_latency_columns_and_text_report_has_the_requested_order(self):
        out = json.dumps({"report": {"hubs": [{"count": 1, "host": "dns.google (8.8.8.8)", "ASN": "AS15169",
                                                "Loss%": 0.0, "Avg": 2.0, "Snt": 60, "Last": 1.5,
                                                "Best": 1.1, "Wrst": 9.9, "StDev": 0.7}]}})
        with mock.patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, out, "")), \
                mock.patch.object(m, "resolve", return_value="8.8.8.8"):
            data = m.collect("8.8.8.8", 60)
        hop = data["hops"][0]
        self.assertEqual((hop["sent"], hop["last"], hop["best"], hop["worst"], hop["stdev"]), (60, 1.5, 1.1, 9.9, 0.7))
        header = data["report"].splitlines()[1].split()
        self.assertEqual(header[:5], ["salto", "asn", "ip", "dns", "perda%"])
        self.assertEqual(header[5:], ["env", "último", "média", "melhor", "pior", "desv"])
