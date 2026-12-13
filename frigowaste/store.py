"""SQLite store and automatic outage detection.

Two signals, no extra hardware needed for the first:
1. Self-watch. The server writes a heartbeat every minute. If it is started again and the last
   heartbeat is older than GAP_S seconds without a clean-shutdown marker, the machine lost power:
   an outage is recorded from the last heartbeat to now. This only works if the machine running the
   server has no battery (a Raspberry Pi, a desktop PC). A laptop would not notice a cut.
   Limit: a crash or forced reboot looks the same as a power cut; the source is stored so it can be audited.
2. Mains events. A phone or sensor that stays plugged in reports mains=false / mains=true
   (for example through the browser Battery Status API on Android Chrome). false opens an outage,
   true closes it.
"""
import sqlite3
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone

from .outages import Outage

GAP_S = 180.0
BOOT_TOL_S = 60.0       # boot time estimates may drift (clock sync)
MIN_OUTAGE_S = 20.0     # shorter blips are ignored
SCHEMA = """
CREATE TABLE IF NOT EXISTS beats (ts REAL PRIMARY KEY);
CREATE TABLE IF NOT EXISTS outages (id INTEGER PRIMARY KEY, start REAL NOT NULL, end REAL, source TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


class Store:
    def __init__(self, path=":memory:", tz_offset_h=0.0):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.tz = timezone(timedelta(hours=tz_offset_h))

    # -- helpers
    def _local(self, ts):
        return datetime.fromtimestamp(ts, tz=self.tz).replace(tzinfo=None)

    def meta_get(self, key, default=None):
        r = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def meta_set(self, key, value):
        self.db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, value))
        self.db.commit()

    # -- self-watch
    def beat(self, now=None):
        now = time.time() if now is None else now
        self.db.execute("INSERT OR REPLACE INTO beats(ts) VALUES(?)", (now,))
        self.db.execute("DELETE FROM beats WHERE ts < ?", (now - 7 * 86400,))
        self.db.commit()

    @staticmethod
    def read_uptime():
        try:
            return float(Path("/proc/uptime").read_text().split()[0])
        except (OSError, ValueError, IndexError):
            return None

    def startup(self, now=None, uptime="auto"):
        """Call once when the server starts. Returns the detected outage id or None.
        If the operating system did not reboot (same boot time as at the previous start), only the server
        process stopped: that is a crash or a manual restart, not a power cut, and nothing is recorded."""
        now = time.time() if now is None else now
        up = self.read_uptime() if uptime == "auto" else uptime
        boot = None if up is None else now - up
        prev_boot = self.meta_get("boot")
        rebooted = boot is None or prev_boot is None or abs(boot - float(prev_boot)) > BOOT_TOL_S
        last = self.db.execute("SELECT MAX(ts) FROM beats").fetchone()[0]
        clean = self.meta_get("clean_shutdown") == "1"
        found = None
        if last is not None and not clean and now - last > GAP_S and rebooted:
            found = self.add_outage(last, now, "auto-gap")
        if boot is not None:
            self.meta_set("boot", str(boot))
        self.meta_set("clean_shutdown", "0")
        self.beat(now)
        return found

    def shutdown(self, now=None):
        self.meta_set("clean_shutdown", "1")

    # -- mains events
    def mains(self, ok, now=None):
        now = time.time() if now is None else now
        op = self.open_outage()
        if not ok and op is None:
            cur = self.db.execute("INSERT INTO outages(start,end,source) VALUES(?,NULL,'mains')", (now,))
            self.db.commit()
            return cur.lastrowid
        if ok and op is not None:
            oid, start = op
            if now - start < MIN_OUTAGE_S:
                self.db.execute("DELETE FROM outages WHERE id=?", (oid,))
            else:
                self.db.execute("UPDATE outages SET end=? WHERE id=?", (now, oid))
            self.db.commit()
            return oid
        return None

    def open_outage(self):
        r = self.db.execute("SELECT id,start FROM outages WHERE end IS NULL ORDER BY start DESC LIMIT 1").fetchone()
        return r

    # -- outages
    def add_outage(self, start, end, source):
        if end <= start:
            raise ValueError("end must be after start")
        if end - start < MIN_OUTAGE_S:
            raise ValueError("outage shorter than 20 seconds ignored")
        clash = self.db.execute("SELECT 1 FROM outages WHERE start < ? AND COALESCE(end, 1e18) > ?",
                                (end, start)).fetchone()
        if clash:
            raise ValueError("overlaps an existing outage")
        cur = self.db.execute("INSERT INTO outages(start,end,source) VALUES(?,?,?)", (start, end, source))
        self.db.commit()
        return cur.lastrowid

    def rows(self, n=20):
        out = self.db.execute("SELECT id,start,end,source FROM outages WHERE end IS NOT NULL ORDER BY start DESC LIMIT ?", (n,)).fetchall()
        return [{"id": i, "start": self._local(a), "end": self._local(b), "source": src} for i, a, b, src in out]

    def delete(self, oid):
        cur = self.db.execute("DELETE FROM outages WHERE id=? AND end IS NOT NULL", (oid,))
        self.db.commit()
        return cur.rowcount == 1

    def closed(self):
        rows = self.db.execute("SELECT start,end,source FROM outages WHERE end IS NOT NULL ORDER BY start").fetchall()
        return [(Outage(self._local(s), self._local(e)), src) for s, e, src in rows]

    def outages(self):
        return [o for o, _ in self.closed()]

    def window_days(self, now=None):
        """Days observed: from the first record (outage or heartbeat) to now."""
        now = time.time() if now is None else now
        first = self.db.execute("SELECT MIN(t) FROM (SELECT MIN(start) t FROM outages UNION ALL SELECT MIN(ts) FROM beats)").fetchone()[0]
        return 0.0 if first is None else max(0.0, (now - first) / 86400)
