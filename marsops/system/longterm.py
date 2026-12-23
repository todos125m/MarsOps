"""M10. Learn only from observed transitions back to full capacity."""
import sqlite3
from math import ceil
from uuid import uuid4

from .faults import ASSETS
from .robust import Robust


class Archive:
    def __init__(self, path, domain):
        self.domain = domain
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS repairs_v1(
            domain TEXT, run TEXT, asset TEXT, onset INTEGER, duration INTEGER,
            capacity REAL, low_soc REAL, PRIMARY KEY(domain,run,asset,onset))""")

        self.db.execute("""CREATE TABLE IF NOT EXISTS reactor_context_v2(
            domain TEXT, run TEXT, onset INTEGER, demand REAL, signature TEXT,
            PRIMARY KEY(domain,run,onset))""")

    def contextual(self):
        return tuple(self.db.execute("""
            SELECT r.run,r.capacity,r.duration,c.demand,c.signature
            FROM repairs_v1 r JOIN reactor_context_v2 c USING(domain,run,onset)
            WHERE r.domain=? AND r.asset='nuclear' ORDER BY r.rowid DESC
        """, (self.domain,)))

    def close(self):
        self.db.close()

    def save(self, run, asset, onset, duration, capacity, low_soc, *, context=None):
        if (asset not in ASSETS or not run or type(onset) != int or onset < 0
                or type(duration) != int or not 1 <= duration <= 12000
                or not 0 <= capacity < 1 or not 0 <= low_soc <= 240):
            raise ValueError('invalid repair')
        with self.db:
            self.db.execute('INSERT INTO repairs_v1 VALUES (?,?,?,?,?,?,?)',
                            (self.domain, run, asset, onset, duration, capacity, low_soc))

            if context is not None and asset == 'nuclear':
                self.db.execute('INSERT INTO reactor_context_v2 VALUES (?,?,?,?,?)',
                                (self.domain, run, onset, *context))

    def snapshot(self):
        return tuple(self.db.execute(
            '''SELECT asset,capacity,duration FROM repairs_v1
               WHERE domain=? ORDER BY rowid DESC''', (self.domain,)))


class Recall:
    """Hold the M08 reserve floor and use a conservative conditional quantile."""
    def __init__(self, base, records):
        self.base = base
        self.buffer = base.buffer
        self.records = records
        self.enabled = True
        self.estimate = 0
        self.capacity = None
        self.support = self.original = 0

    def remaining(self, elapsed):
        self.original = self.base.remaining(elapsed)
        matches = [d for a,c,d in self.records
                   if a == 'nuclear' and abs(c-self.capacity) <= .101][:128]
        residuals = sorted(d-elapsed for d in matches if d > elapsed)
        self.support = len(residuals)
        self.estimate = self.original
        if self.support >= 5:
            self.estimate = max(self.original, residuals[ceil(.8*self.support)-1])
        return self.estimate if self.enabled else self.original


class Learning(Robust):
    def __init__(self, base, records=(), archive=None, run=None, *, enabled=True):
        super().__init__(Recall(base, tuple(records)))
        self.model.enabled = enabled
        self.archive = archive
        self.run = run or uuid4().hex
        self.active = {}
        self.context = None
        self.saved = self.adjusted = self.hits = 0

    def decide(self, state, health):
        if state.hour != self.predictor._hour:
            raise ValueError('clock')
        impaired = state.nuclear < 19.99
        if impaired and not self.elapsed:
            self.model.capacity = state.nuclear/20
        decision = super().decide(state, health)
        for key in ASSETS:
            # Predictor health can include early warnings. Use measured output.
            fraction = state.nuclear/20 if key == 'nuclear' else health[key]
            if key not in self.active and fraction < 1:
                self.active[key] = (state.hour, fraction, state.soc)
            if key in self.active:
                start, initial, low = self.active[key]
                low = min(low, state.soc)
                if fraction < 1:
                    self.active[key] = (start, initial, low)
                else:
                    if self.archive is not None:
                        self.archive.save(self.run,key,start,state.hour-start,initial,low,context=self.context)
                        self.saved += 1
                    del self.active[key]
        support = self.model.support if impaired else 0
        base = self.model.original if impaired else 0
        self.hits += int(support >= 5)
        self.adjusted += int(self.audit['prior'] > base)
        self.audit.update(memory_samples=support, original_hours=base,
                          memory_estimate=self.model.estimate if impaired else 0,
                          memory_enabled=self.model.enabled, memory_saved=self.saved, memory_size=len(self.model.records))
        return decision
