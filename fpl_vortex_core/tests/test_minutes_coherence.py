import gzip
import json
from pathlib import Path
import unittest

from fpl_vortex_core.player_math.minutes_coherence import (
    apply_to_fixture_row, coherent_row, minutes_ok, minutes_support, ordering_ok, require_decision_ready)
from fpl_vortex_core.publishing.hub_enrichment import assert_published_coherence, enrich_fixture_rows

ROOT = Path(__file__).resolve().parents[2]


class MinutesCoherenceTests(unittest.TestCase):
    def test_fatawu_style_p60_above_start_is_repaired(self):
        row = coherent_row(1.0, 0.693159522628569, 0.791048457543132, 66.05757031085768)
        self.assertTrue(row["decision_ready"])
        self.assertTrue(row["minutes_reconciled"])
        self.assertTrue(ordering_ok(row["appearance_probability"], row["start_probability"],
                                    row["sixty_minute_probability"]))
        self.assertGreaterEqual(row["start_probability"], 0.791048457543132 - 1e-12)
        self.assertTrue(minutes_ok(row["appearance_probability"], row["sixty_minute_probability"],
                                   row["expected_minutes"]))

    def test_minutes_bound_rows_are_clipped_into_support(self):
        cases = [
            (0.011111111111111, 0.0, 0.0, 1.0),          # Angulo
            (0.2, 0.2, 0.051333333333333, 15.4),         # Tutierov
            (0.672222222222222, 0.642857142857143, 0.642857142857143, 60.5),  # Mfuni
        ]
        for appear, start, p60, mins in cases:
            row = coherent_row(appear, start, p60, mins)
            self.assertTrue(row["decision_ready"], row)
            self.assertTrue(minutes_ok(row["appearance_probability"],
                                       row["sixty_minute_probability"], row["expected_minutes"]))
            low, high = minutes_support(row["appearance_probability"], row["sixty_minute_probability"])
            self.assertGreaterEqual(row["expected_minutes"] + 1e-9, low)
            self.assertLessEqual(row["expected_minutes"] - 1e-9, high)

    def test_nonfinite_row_is_blocked_not_silently_passed(self):
        row = dict(appearance_probability=float("nan"), start_probability=0.5,
                   sixty_minute_probability=0.4, expected_minutes=70)
        apply_to_fixture_row(row)
        self.assertFalse(row["decision_ready"])
        self.assertIsNone(row["expected_minutes"])
        with self.assertRaisesRegex(ValueError, "blocked"):
            require_decision_ready(row)

    def test_published_gw17_export_becomes_coherent(self):
        path = ROOT / "exports/metrics_current/current-predictions.json.gz"
        doc = json.loads(gzip.decompress(path.read_bytes()))
        rows = [r for r in doc["tables"]["player_fixture"] if r["gameweek"] == 17]
        before = sum(1 for r in rows if r["sixty_minute_probability"] > r["start_probability"] + 1e-12)
        self.assertGreaterEqual(before, 0)
        enrich_fixture_rows(rows)
        self.assertTrue(assert_published_coherence(rows))
        self.assertTrue(all(r["decision_ready"] for r in rows))
        self.assertEqual(
            sum(1 for r in rows if r["sixty_minute_probability"] > r["start_probability"] + 1e-12),
            0)
        fatawu = next(r for r in rows if r["player_id"] == 315)
        self.assertLessEqual(fatawu["sixty_minute_probability"], fatawu["start_probability"] + 1e-12)

    def test_full_enrichment_keeps_published_ordering(self):
        path = ROOT / "exports/metrics_current/current-predictions.json.gz"
        doc = json.loads(gzip.decompress(path.read_bytes()))
        from fpl_vortex_core.publishing.hub_enrichment import enrich_edition
        enrich_edition(doc)
        rows = doc["tables"]["player_fixture"]
        self.assertTrue(assert_published_coherence(rows))
        for row in rows:
            if row.get("decision_ready") is False:
                continue
            self.assertLessEqual(row["start_probability"], row["appearance_probability"] + 1e-12)
            self.assertLessEqual(row["sixty_minute_probability"], row["start_probability"] + 1e-12)
