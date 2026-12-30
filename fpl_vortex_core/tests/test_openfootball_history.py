import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from fpl_vortex_core.benchmark.openfootball_walkforward import evaluate, rows_date_walkforward, _adjust, _match_prob
from fpl_vortex_core.ingestion.openfootball_history import SEASONS, club_id, create_sqlite, read_archive

EVIDENCE = Path(__file__).resolve().parents[2]/"historical_evidence/phase1_validation"
ARCHIVE = EVIDENCE/"openfootball_team_outcomes.json.gz"
SHA = "69c5dbd6efd59288e2019f05d4fe198507bbf4467494d5b283ba864790724fe4"


class OpenfootballHistoryTests(unittest.TestCase):
    def test_public_domain_ten_complete_team_seasons_read_in_database(self):
        d=read_archive(ARCHIVE,expected_sha256=SHA)
        self.assertTrue(d["metadata"]["no_player_data"])
        self.assertEqual(len(d["clubs"]),34)
        self.assertEqual(club_id("Brighton & Hove Albion FC"),club_id("Brighton & Hove Albion"))
        with TemporaryDirectory() as root:
            p=create_sqlite(ARCHIVE,Path(root)/"historical.sqlite",expected_sha256=SHA)
            with sqlite3.connect(p) as db:
                rows=db.execute("SELECT season,COUNT(*) FROM fixtures GROUP BY season ORDER BY season").fetchall()
                self.assertEqual(rows,[(s,380) for s in SEASONS])
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_warehouse_pins_and_same_day_no_leakage(self):
        with self.assertRaisesRegex(ValueError,"Wrong historical warehouse checksum"):
            read_archive(ARCHIVE,expected_sha256="f"*64)
        d=read_archive(ARCHIVE,expected_sha256=SHA)
        sample=d["fixtures"][:35]
        first=rows_date_walkforward(sample)
        focus=first[-1]["date_local"]
        altered=[{**r,"home_goals":15} if r["date_local"]==focus else r for r in sample]
        second=rows_date_walkforward(altered)
        before=[(r["fixture_id"],r["matches_seen"],r["local"],r["base"]) for r in first]
        after=[(r["fixture_id"],r["matches_seen"],r["local"],r["base"]) for r in second]
        self.assertEqual(before,after)

    def test_real_chronological_holdout_reproduces_research_receipt(self):
        d=read_archive(ARCHIVE,expected_sha256=SHA)
        result=evaluate(d)
        pinned=json.loads((EVIDENCE/"openfootball_team_benchmark.json").read_bytes())
        self.assertFalse(result["promotion_allowed"])
        self.assertEqual(result["held_out_seasons"],["2024-25","2025-26"])
        self.assertEqual(result["selected"],pinned["selected"])
        self.assertAlmostEqual(result["holdout"]["validation_selected_blend"]["wdl_log_loss"],1.051823052317937)
        self.assertAlmostEqual(sum(_adjust(_match_prob(1.4,1.2),1.4,1.2,-.1)),1.0)
