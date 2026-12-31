import copy
import unittest
from fpl_vortex_core.publishing.finalize_decisions import finalize_generic_decisions

class FinalizeDecisionTests(unittest.TestCase):
    def test_generic_decisions_use_frozen_enriched_inputs(self):
        doc={"metadata":{"calculated_at":"T","start_gameweek":19},
             "tables":{"player_gameweek":[{"player_id":1,"analytical_xpts":5.239}],
                       "player_fixture":[{"player_id":1,"fixture_id":2,"gameweek":19,
                                           "start_probability":.75,"expected_minutes":73.0}]},
             "scenarios":{"status":"ready"},"decisions":{}}
        baseline=copy.deepcopy(doc)
        src={"cutoff":"T","target_gw":19}
        seen=[]
        def decide(root,source,weekly,budget):
            seen.append(weekly[0]["analytical_xpts"])
            return {"plans":[1]}
        def wildcard(root,source,fixture,weekly,**kwargs):
            seen.append(float(fixture.iloc[0]["expected_minutes"]))
            weekly[0]["analytical_xpts"]=999 # downstream callback cannot mutate frozen table
            return {"status":"ready"}
        def summarize(doc):doc["decisions"]["chip_timing"]={}
        finalize_generic_decisions(doc,src,budget_tenths=1049,wildcard_weeks=10,
                                   decide=decide,wildcard=wildcard,summarize=summarize)
        self.assertEqual(seen,[5.239,73.0])
        self.assertEqual(doc["tables"],baseline["tables"])
        self.assertEqual(doc["scenarios"],baseline["scenarios"])
        self.assertEqual(doc["decisions"]["generic_wildcard_draft"]["status"],"ready")
        with self.assertRaisesRegex(ValueError,"differs"):
            finalize_generic_decisions(doc,{"cutoff":"wrong","target_gw":19},budget_tenths=1049,wildcard_weeks=10,
                                       decide=decide,wildcard=wildcard,summarize=summarize)
