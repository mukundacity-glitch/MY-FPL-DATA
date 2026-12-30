import unittest
from refresh_archive import clock
from accuracy_core import _timeline_from_verified_goals
class ArchiveTests(unittest.TestCase):
 def test_stoppage_is_capped(self):self.assertEqual(clock({'minute':'90','added_time':'6'}),90)
 def test_ambiguous_stoppage_is_rejected(self):
  with self.assertRaises(ValueError):clock({'minute':'65','added_time':'4'})
 def test_extra_goal_is_rejected(self):
  with self.assertRaises(ValueError):_timeline_from_verified_goals([{'minute':20,'side':'h'}],(0,0))
 def test_missing_goal_is_rejected(self):
  with self.assertRaises(ValueError):_timeline_from_verified_goals([],(1,0))
 def test_opposite_goal_chronology_is_rejected(self):
  with self.assertRaises(ValueError):_timeline_from_verified_goals([{'minute':70,'side':'h'},{'minute':20,'side':'a'}],(1,1))
 def test_own_goal_credit_is_validated_by_score(self):self.assertEqual(_timeline_from_verified_goals([{'minute':30,'side':'a','own_goal':True}],(0,1))['losing'],60)

class PartialReviewTests(unittest.TestCase):
    def test_pending_review_is_provisional_and_never_included_in_totals(self):
        from archive_reader import review_coverage, review_period
        now = "2026-12-14T17:00:00+00:00"
        past = dict(id=1,event=14,finished=True,team_h_score=1,team_a_score=0,kickoff_time="2026-12-06T17:00:00Z")
        done = dict(past,id=2,event=15,kickoff_time="2026-12-13T17:00:00Z")
        pending = dict(id=3,event=15,finished=False,team_h_score=None,team_a_score=None,kickoff_time="2026-12-14T20:00:00Z")
        rows, excluded = review_coverage([past,done,pending],15,now)
        self.assertEqual([f["id"] for f in rows],[1,2])
        self.assertEqual(excluded,[3])
        period=review_period({"gameweek":14,"provisional":False},[past,done,pending],15,now)
        self.assertEqual(period["gameweek"],15)
        self.assertTrue(period["provisional"])
        self.assertEqual(period["pending_fixture_ids"],[3])
        for bad in (dict(pending,event=14),dict(pending,started=True),dict(pending,kickoff_time="2026-12-14T16:00:00Z")):
            with self.assertRaises(ValueError):
                review_coverage([past,done,bad],15,now)
        rows, excluded=review_coverage([past,done,dict(pending,finished=True,team_h_score=2,team_a_score=1)],15,"2026-12-15T00:00:00Z")
        self.assertEqual(len(rows),3)
        self.assertEqual(excluded,[])
    def test_no_completed_review_rejected(self):
        from archive_reader import review_coverage
        with self.assertRaises(ValueError):
            review_coverage([dict(id=3,event=15,finished=False,team_h_score=None,team_a_score=None,kickoff_time="2026-12-14T20:00:00Z")],15,"2026-12-14T17:00:00Z")

if __name__=='__main__':unittest.main()
