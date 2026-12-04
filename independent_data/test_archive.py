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
if __name__=='__main__':unittest.main()
