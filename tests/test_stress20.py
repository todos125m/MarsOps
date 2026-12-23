"""M20 input contract. These checks never use the held-out campaign IDs."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from marsops.system.campaign import scenario, simulate
from marsops.system.forecast13 import Predictive
from marsops.system.sensors13 import generate
from scripts.inputs18 import history, load
from scripts.stress20 import HOURS, inputs


class StressInputs(unittest.TestCase):
    def dispatch(self, sc, readings, event, **options):
        archive = history()
        self.addCleanup(archive.close)
        policy = Predictive(load(), archive, sc.key, enabled=True)
        trace = []
        with patch.object(policy, "feed", wraps=policy.feed) as feed:
            output = simulate(sc, controller=policy, telemetry=readings, repeat=event,
                              trace=trace, **options)
        return output, trace, [call.args[0] for call in feed.call_args_list]

    def test_continuous_mixed_and_disjoint(self):
        keys = set()
        for days in (90, 180, 500):
            for i in range(16):
                sc, samples, event = inputs(days, i)
                self.assertEqual((sc, samples, event), inputs(days, i))
                self.assertNotIn(sc.key, keys)
                keys.add(sc.key)
                self.assertNotIn(sc.key, (scenario(days, i).key, scenario(days, i, True).key))
                self.assertEqual(len(samples), HOURS)
                self.assertEqual(sc.lead, 0)
                self.assertEqual((samples, event.gap if event else None),
                                 generate(sc.key, "mixed", hours=48))
                prefix, onset = generate(sc.key)
                self.assertEqual(samples[:24], prefix)
                self.assertEqual(onset, event.gap if event and event.gap < 24 else None)
                self.assertNotEqual(samples[:24], samples[24:])
                if event:
                    self.assertEqual(event.warning, 0)
                    self.assertLessEqual(sc.start + sc.duration + event.gap + event.duration + 48,
                                         24 * days)

    def test_early_boundary_late_and_healthy(self):
        for i, onset in ((4, 12), (1, 24), (0, 29), (3, None)):
            sc, samples, event = inputs(90, i)
            self.assertEqual(event.gap if event else None, onset)
            _, trace, seen = self.dispatch(sc, samples, event, telemetry_hours=48)
            self.assertEqual(seen, samples[:onset])
            tail = max(48, event.gap + event.duration if event else 0)
            self.assertEqual(len(trace), sc.duration + tail)
            self.assertEqual(trace[-1]["hour"], sc.start + sc.duration + tail - 1)

    def test_no_lookahead_or_failure_tick(self):
        sc, samples, event = inputs(90, 0)
        self.assertGreater(event.gap, 24)
        first = self.dispatch(sc, samples, event, telemetry_hours=48)
        changed = samples[:event.gap] + [(999., 999., 999.)] * (48 - event.gap)
        self.assertEqual(first, self.dispatch(sc, changed, event, telemetry_hours=48))
        later = self.dispatch(sc, samples, replace(event, gap=event.gap + 5), telemetry_hours=48)
        end = sc.duration + event.gap
        self.assertEqual(first[1][:end], later[1][:end])

    def test_default_is_legacy_24h(self):
        sc, samples, event = inputs(90, 3)
        legacy = self.dispatch(sc, samples[:24], event)
        self.assertEqual(legacy, self.dispatch(sc, samples, event, telemetry_hours=24))
        self.assertEqual(legacy[2], samples[:24])
        self.assertEqual(len(legacy[1]), sc.duration + 24)

    def test_bad_horizon_and_scheduled_warnings(self):
        sc, samples, event = inputs(90, 0)
        for hours in (0, -1, True, 48.0):
            with self.assertRaises(ValueError):
                generate(sc.key, hours=hours)
            with self.assertRaises(ValueError):
                simulate(sc, telemetry_hours=hours)
        with self.assertRaises(ValueError):
            simulate(sc, telemetry=samples, telemetry_hours=48, repeat=replace(event, warning=1))
