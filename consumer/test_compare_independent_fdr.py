import hashlib
import json
import unittest
from compare_independent_fdr import compare

class LegacyFDRTest(unittest.TestCase):
    def test_diagnostic_not_parity(self):
        f=dict(fixture_id=1,gameweek=15,home_team_id=1,away_team_id=2,
               attack_fdr_home=2,defence_fdr_home=2,overall_fdr_home=2,
               model_lambda_home=2.0,home_clean_sheet_probability=.5,
               attack_fdr_away=3,defence_fdr_away=3,overall_fdr_away=3,
               model_lambda_away=1.0,away_clean_sheet_probability=.2)
        master=dict(metadata=dict(season="2026-27",selected_math={},calculated_at="test"),
                    tables={"team_fixture":[f]})
        legacy=dict(season="2026-27",model_version="old",as_of_utc="test",rows=[
            dict(fixture_id=1,gameweek=15,team_id=1,opponent_id=2,finished=False,started=False,
                 attack_fdr=2,defence_fdr=2,overall_fdr=2,projected_goals=2.1,cs_probability=.5)])
        raw=json.dumps(legacy).encode()
        manifest=dict(season="2026-27",sha256={"forecasts.json":hashlib.sha256(raw).hexdigest()})
        r=compare(master,legacy,manifest,raw)
        self.assertAlmostEqual(r["comparisons"]["projected_goals"]["mae"],.1)
        self.assertFalse(r["parity_verified"])
        with self.assertRaises(ValueError):
            compare(master,legacy,manifest,raw+b" ")
