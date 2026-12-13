import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from frigowaste.app import App, BadRequest, DEFAULT_CONFIG
from frigowaste.serve import make_handler
from frigowaste.store import Store

H = 3600.0
NOW = 1_800_000_000.0


def mk(now=NOW):
    s = Store()
    return App(s, "data/products.json", "data/rooms.json", clock=lambda: now), s


class AppTest(unittest.TestCase):
    def test_state_with_no_data_uses_prior(self):
        app, _ = mk()
        st = app.state()
        self.assertTrue(st["mains"]["ok"])
        self.assertEqual(st["learning"]["weight_data"], 0.0)
        self.assertEqual(len(st["hour_profile"]), 24)
        self.assertTrue(0 < st["risk_next"]["1"] < st["risk_next"]["12"] < 1)

    def test_state_during_a_cut_reports_remaining_time(self):
        app, s = mk()
        s.mains(False, NOW - 2 * H)
        st = app.state()
        self.assertFalse(st["mains"]["ok"])
        self.assertAlmostEqual(st["mains"]["elapsed_h"], 2.0)
        self.assertGreater(st["remaining_h"]["p90"], st["remaining_h"]["median"])

    def test_plan_default_config_and_live_elapsed(self):
        app, s = mk()
        s.mains(False, NOW - 3 * H)
        p = app.plan(DEFAULT_CONFIG)
        self.assertAlmostEqual(p["elapsed_h"], 3.0)
        self.assertLessEqual(p["expected_loss_with"], p["expected_loss_without"])
        self.assertIn("chambre_froide", p["powered"])

    def test_plan_rejects_bad_input(self):
        app, _ = mk()
        good = json.loads(json.dumps(DEFAULT_CONFIG))
        for mutate in (lambda c: c.update(loads=[]), lambda c: c["supply"].update(gen_kw=0),
                       lambda c: c["supply"].update(fuel_l="x"), lambda c: c["loads"][0].update(kw=-1),
                       lambda c: c["loads"].append(dict(c["loads"][0])), lambda c: c.update(elapsed=-1)):
            c = json.loads(json.dumps(good))
            mutate(c)
            with self.assertRaises(BadRequest):
                app.plan(c)

    def test_plan_absurd_elapsed_is_refused(self):
        app, _ = mk()
        with self.assertRaises(BadRequest):
            app.plan({**DEFAULT_CONFIG, "elapsed": 100000})

    def test_context_changes_the_plan_input(self):
        app, s = mk()
        a = app.plan(DEFAULT_CONFIG)
        b = app.plan({**DEFAULT_CONFIG, "elapsed": 4})
        self.assertGreater(b["remaining_h"]["median"], 0)
        self.assertNotEqual(a["elapsed_h"], b["elapsed_h"])

    def test_config_roundtrip(self):
        app, _ = mk()
        self.assertEqual(app.get_config()["loads"][0]["name"], "chambre_froide")
        cfg = {"loads": [{"name": "a", "kw": 1, "loss_per_h": 100, "grace_h": 0}], "supply": {"gen_kw": 2, "fuel_l": 5}}
        app.put_config(cfg)
        self.assertEqual(app.get_config()["loads"][0]["name"], "a")
        with self.assertRaises(BadRequest):
            app.put_config({"loads": cfg["loads"], "supply": {"gen_kw": 0, "fuel_l": 5}})

    def test_cold_csv_and_notes(self):
        app, _ = mk()
        csv = "timestamp,temp_c\n2026-12-01T08:00,3\n2026-12-01T12:00,9\n2026-12-01T16:00,3\n"
        r = app.cold({"text": csv, "kind": "csv"})
        self.assertTrue(r["statuses"] and r["alert"])
        r2 = app.cold({"text": "08h00 3\n12h00 9\n16h00 3", "kind": "notes", "date": "2026-12-01"})
        self.assertEqual(len(r2["series"]), 3)
        with self.assertRaises(BadRequest):
            app.cold({"text": "garbage", "kind": "csv"})

    def test_add_outage_and_export(self):
        app, s = mk()
        app.add_outage({"start": "2026-12-01T10:00", "end": "2026-12-01T12:30"})
        self.assertAlmostEqual(s.outages()[0].hours, 2.5)
        self.assertIn("manual", app.export_csv())
        with self.assertRaises(BadRequest):
            app.add_outage({"start": "2026-12-01T11:00", "end": "2026-12-01T13:00"})
        with self.assertRaises(BadRequest):
            app.add_outage({"start": "pas une date", "end": "x"})

    def test_learning_from_logged_outages_changes_forecast(self):
        app, s = mk()
        base = app.state()["remaining_h"]["median"]
        for d in range(40):
            s.add_outage(NOW - (50 - d) * 86400, NOW - (50 - d) * 86400 + 6 * H, "manual")
        self.assertGreater(app.state()["remaining_h"]["median"], base + 1)


class HttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app, cls.store = mk()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app, "secret"))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def req(self, path, body=None, token="secret", ctype="application/json", raw=None):
        h = {"Content-Type": ctype}
        if token:
            h["X-Token"] = token
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=h)
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_pages_and_state(self):
        for p in ("/", "/app.js", "/style.css", "/phone.html"):
            code, body = self.req(p)
            self.assertEqual(code, 200, p)
            self.assertTrue(body)
        code, body = self.req("/api/state")
        self.assertEqual(code, 200)
        self.assertIn("risk_next", json.loads(body))
        self.assertEqual(self.req("/nope")[0], 404)

    def test_post_needs_token(self):
        self.assertEqual(self.req("/api/plan", DEFAULT_CONFIG, token=None)[0], 401)
        self.assertEqual(self.req("/api/plan", DEFAULT_CONFIG, token="wrong")[0], 401)
        code, body = self.req("/api/plan", DEFAULT_CONFIG)
        self.assertEqual(code, 200)
        self.assertIn("powered", json.loads(body))

    def test_bad_requests(self):
        self.assertEqual(self.req("/api/plan", raw=b"{oops")[0], 400)
        self.assertEqual(self.req("/api/plan", raw=b"[1]")[0], 400)
        self.assertEqual(self.req("/api/plan", {"loads": []})[0], 400)
        self.assertEqual(self.req("/api/plan", raw=b"{}", ctype="text/plain")[0], 415)
        self.assertEqual(self.req("/api/mains", {"ok": "yes"})[0], 400)
        self.assertEqual(self.req("/api/mains", {"ok": False, "ts": 1})[0], 400)       # too old
        self.assertEqual(self.req("/api/mains", {"ok": False, "ts": NOW + 9999})[0], 400)  # future
        self.assertEqual(self.req("/api/unknown", {})[0], 404)

    def test_mains_events_with_timestamps_build_an_outage(self):
        self.assertEqual(self.req("/api/mains", {"ok": False, "ts": NOW - 3600})[0], 200)
        self.assertEqual(self.req("/api/mains", {"ok": True, "ts": NOW - 600})[0], 200)
        code, body = self.req("/api/outages.csv")
        self.assertIn(",mains", body.decode())


if __name__ == "__main__":
    unittest.main()
