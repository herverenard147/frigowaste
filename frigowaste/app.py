"""Application logic behind the web interface. No HTTP here, so it can be tested directly."""
import json
import time
from dataclasses import asdict
from datetime import date, datetime

from . import alert, learn, manual, outages as outlib, transfer
from .backup import Load, Supply, plan_expected
from .events import find_events
from .model import assess, load_products, parse_readings

DEFAULT_CONFIG = {
    "loads": [
        {"name": "chambre_froide", "kw": 1.5, "loss_per_h": 45000, "grace_h": 0.7},
        {"name": "congelateur", "kw": 0.8, "loss_per_h": 12000, "grace_h": 6.0},
        {"name": "caisse_et_telephone", "kw": 0.2, "loss_per_h": 8000, "grace_h": 0.0},
        {"name": "eclairage", "kw": 0.3, "loss_per_h": 3000, "grace_h": 0.0},
        {"name": "ventilateurs", "kw": 0.6, "loss_per_h": 1000, "grace_h": 0.0},
    ],
    "supply": {"gen_kw": 3.0, "fuel_l": 12.0, "fuel_price": 0, "refill_days": 4},
    "placeholder": True,
}


class BadRequest(ValueError):
    pass


class App:
    def __init__(self, store, products_path="data/products.json", rooms_path="data/rooms.json", clock=time.time):
        self.store, self.products_path, self.rooms_path, self.clock = store, products_path, rooms_path, clock

    def model_check(self):
        """Walk-forward test of the model on the shop's own cuts, recomputed only when the number of cuts changes."""
        outs = self.store.outages()
        key = (len(outs), outs[-1].end if outs else None)
        if getattr(self, "_chk_key", None) != key:
            self._chk, self._chk_key = learn.check(outs), key
        return self._chk

    # -- context of the current or next cut
    def _context(self, now):
        outs = self.store.outages()
        op = self.store.open_outage()
        local = self.store._local
        if op:
            start = op[1]
            elapsed = (now - start) / 3600
            hour = local(start).hour + local(start).minute / 60
        else:
            start, elapsed = None, 0.0
            hour = local(now).hour + local(now).minute / 60
        prev_end = outs[-1].end if outs else None
        gap = None
        if prev_end is not None:
            ref = local(start) if start else local(now)
            gap = (ref - prev_end).total_seconds() / 3600
            gap = gap if gap >= 0 else None
        return outs, op, elapsed, hour, gap

    def state(self):
        now = self.clock()
        outs, op, elapsed, hour, gap = self._context(now)
        window = max(self.store.window_days(now), 1e-6)
        chk = self.model_check()
        info = learn.belief(outs, params=chk["params"])[1]
        sc, _ = learn.scenarios(outs, elapsed, hour, gap, params=chk["params"])
        sc_sorted = sorted(sc)
        risk = {str(h): round(learn.risk_next(outs, window, self.store._local(now).hour, h), 3) for h in (1, 3, 6, 12)}
        s = outlib.summary(outs, window_days=max(window, 1.0)) if outs else None
        prof = outlib.hour_profile(outs) if outs else [0.0] * 24
        return {
            "now": now,
            "mains": {"ok": op is None, "since": None if op is None else op[1], "elapsed_h": round(elapsed, 2)},
            "stats": s,
            "learning": {**info, "cuts_per_30_days": round(learn.cuts_per_day(outs, window) * 30, 1),
                         "window_days": round(window, 1), "prior": "3.5 cuts/month (World Bank ES 2023); durations 25% ANARE/JICA 2015 + 75% measured in Accra 2022 (nLine GridWatch)"},
            "remaining_h": {"median": round(sc_sorted[len(sc) // 2], 2), "p90": round(sc_sorted[int(len(sc) * 0.9)], 2)},
            "hour_profile": [round(x, 3) for x in prof],
            "risk_next": risk,
            "model_check": chk,
            "recent": [{"id": r["id"], "start": r["start"].isoformat(timespec="minutes"), "end": r["end"].isoformat(timespec="minutes"),
                        "hours": round((r["end"] - r["start"]).total_seconds() / 3600, 2), "source": r["source"]} for r in self.store.rows(20)],
        }

    # -- configuration kept in the database
    def get_config(self):
        raw = self.store.meta_get("config")
        return json.loads(raw) if raw else DEFAULT_CONFIG

    def put_config(self, body):
        self._parse_loads(body.get("loads"))
        sup = body.get("supply") or {}
        for k in ("gen_kw", "fuel_l"):
            if not isinstance(sup.get(k), (int, float)) or sup[k] <= 0:
                raise BadRequest(f"supply.{k} must be a positive number")
        self.store.meta_set("config", json.dumps({"loads": body["loads"], "supply": sup}))
        return self.get_config()

    @staticmethod
    def _parse_loads(raw):
        if not isinstance(raw, list) or not raw:
            raise BadRequest("loads must be a non-empty list")
        loads = []
        for i, v in enumerate(raw):
            try:
                ld = Load(str(v["name"]).strip(), float(v["kw"]), float(v["loss_per_h"]), float(v.get("grace_h", 0)))
            except (KeyError, TypeError, ValueError) as e:
                raise BadRequest(f"load {i + 1}: invalid or missing field ({e})")
            if not ld.name or ld.kw <= 0 or ld.loss_per_h < 0 or ld.grace_h < 0:
                raise BadRequest(f"load {i + 1}: name required, kw > 0, loss and grace >= 0")
            loads.append(ld)
        if len({ld.name for ld in loads}) != len(loads):
            raise BadRequest("load names must be unique")
        if len(loads) > 16:
            raise BadRequest("at most 16 loads")
        return loads

    # -- backup plan
    def plan(self, body):
        loads = self._parse_loads(body.get("loads"))
        sup = body.get("supply") or {}
        try:
            gen_kw, fuel_l = float(sup["gen_kw"]), float(sup["fuel_l"])
            price = float(sup.get("fuel_price") or 0) or None
            refill = sup.get("refill_days")
            refill = None if refill in (None, "") else float(refill)
        except (KeyError, TypeError, ValueError) as e:
            raise BadRequest(f"supply: invalid or missing field ({e})")
        if gen_kw <= 0 or fuel_l <= 0 or (refill is not None and refill < 0):
            raise BadRequest("gen_kw and fuel_l must be > 0, refill_days >= 0")
        now = self.clock()
        outs, op, live_elapsed, hour, gap = self._context(now)
        elapsed = live_elapsed if body.get("elapsed") in (None, "") else float(body["elapsed"])
        if elapsed < 0:
            raise BadRequest("elapsed must be >= 0")
        window = max(self.store.window_days(now), 1e-6)
        budget = fuel_l
        if refill is not None:
            budget = outlib.fuel_budget(fuel_l, learn.cuts_per_day(outs, window), refill)
        try:
            sc, info = learn.scenarios(outs, elapsed, hour, gap, params=self.model_check()["params"])
        except ValueError as e:
            raise BadRequest(str(e))
        adj = [Load(ld.name, ld.kw, ld.loss_per_h, max(0.0, ld.grace_h - elapsed)) for ld in loads]
        ep = plan_expected(adj, Supply(gen_kw, budget, fuel_price_fcfa_l=price), sc)
        sc_sorted = sorted(sc)
        return {**asdict(ep), "fuel_budget_l": round(budget, 2), "elapsed_h": round(elapsed, 2), "context_hour": round(hour, 1),
                "gap_h": None if gap is None else round(gap, 1), "learning": info,
                "remaining_h": {"median": round(sc_sorted[len(sc) // 2], 2), "p90": round(sc_sorted[int(len(sc) * 0.9)], 2)}}

    # -- cold room analysis
    def cold(self, body):
        text = body.get("text") or ""
        try:
            if body.get("kind") == "notes":
                day = date.fromisoformat(body.get("date") or date.today().isoformat())
                readings = manual.parse_notes(text, day)
            else:
                readings = parse_readings(text.splitlines(), "input")
            products = load_products(self.products_path)
            rooms = transfer.load_rooms(self.rooms_path)
        except (ValueError, OSError) as e:
            raise BadRequest(str(e))
        report = assess(readings, products)
        events = find_events(readings, min(p.safe_max_c for p in products))
        moves = transfer.plan(report.statuses, {p.name: p.price_fcfa_kg for p in products}, rooms)
        return {
            "statuses": [asdict(s) for s in report.statuses], "warnings": report.warnings,
            "events": [{"start": e.start.isoformat(), "end": e.end.isoformat(), "kind": e.kind, "peak_c": e.peak_c,
                        "minutes": e.minutes} for e in events],
            "moves": [asdict(m) for m in moves], "alert": alert.message("Chambre froide", report, moves, events),
            "series": [[t.isoformat(), c] for t, c in readings],
            "limits": {p.name: p.safe_max_c for p in products},
        }

    # -- journal
    def add_outage(self, body):
        try:
            def ts(v):
                return float(v) if isinstance(v, (int, float)) else self._iso_to_ts(v)

            start, end = ts(body["start"]), ts(body["end"])
            return self.store.add_outage(start, end, "manual")
        except (KeyError, TypeError, ValueError) as e:
            raise BadRequest(f"invalid outage: {e}")

    def _iso_to_ts(self, v):
        d = datetime.fromisoformat(v)
        if d.tzinfo is None:
            d = d.replace(tzinfo=self.store.tz)
        return d.timestamp()

    def delete_outage(self, body):
        if not isinstance(body.get("id"), int) or not self.store.delete(body["id"]):
            raise BadRequest("no such closed outage")
        return {"deleted": body["id"]}

    def import_csv(self, body):
        """CSV with columns start,end (ISO 8601). All rows are checked first; nothing is stored if one is bad."""
        import csv as _csv
        text = body.get("text") or ""
        rows = []
        for n, r in enumerate(_csv.DictReader(text.splitlines()), start=2):
            try:
                rows.append((self._iso_to_ts(r["start"]), self._iso_to_ts(r["end"])))
            except (KeyError, TypeError, ValueError) as e:
                raise BadRequest(f"line {n}: invalid row ({e})")
        if not rows or len(rows) > 5000:
            raise BadRequest("between 1 and 5000 rows expected")
        rows.sort()
        for (a, b), (c, d) in zip(rows, rows[1:]):
            if c < b:
                raise BadRequest("rows overlap each other")
        if any(b <= a or b - a < 20 for a, b in rows):
            raise BadRequest("each row needs end after start, at least 20 s")
        for a, b in rows:
            if self.store.db.execute("SELECT 1 FROM outages WHERE start < ? AND COALESCE(end, 1e18) > ?", (b, a)).fetchone():
                raise BadRequest("a row overlaps an outage already stored")
        for a, b in rows:
            self.store.add_outage(a, b, "import")
        return {"imported": len(rows)}

    @staticmethod
    def measure(body):
        """Average power from a meter: either watts and duty cycle, or two kWh readings and the hours between."""
        try:
            if "kwh_start" in body:
                h = float(body["hours"])
                e = float(body["kwh_end"]) - float(body["kwh_start"])
                if h <= 0 or e < 0:
                    raise ValueError("hours must be > 0 and kwh_end >= kwh_start")
                kw = e / h
            else:
                w, duty = float(body["watts"]), float(body.get("duty", 1.0))
                if w <= 0 or not 0 < duty <= 1:
                    raise ValueError("watts > 0 and 0 < duty <= 1")
                kw = w * duty / 1000
        except (KeyError, TypeError, ValueError) as e:
            raise BadRequest(f"invalid measure: {e}")
        return {"kw": round(kw, 3)}

    def export_csv(self):
        lines = ["start,end,source"]
        for o, src in self.store.closed():
            lines.append(f"{o.start.isoformat(timespec='minutes')},{o.end.isoformat(timespec='minutes')},{src}")
        return "\n".join(lines) + "\n"
