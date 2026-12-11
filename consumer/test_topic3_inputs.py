"""Regression coverage for the cookie-free public manager baseline."""
import unittest
from unittest.mock import patch
from consumer import topic3_inputs as m

class PublicManagerTests(unittest.TestCase):
    def test_free_transfers_and_freehit_restore(self):
        manager = 7
        rows = [dict(event=1,bank=4,event_transfers=0),
                dict(event=2,bank=5,event_transfers=0),
                dict(event=3,bank=6,event_transfers=1),
                dict(event=4,bank=1,event_transfers=7)]
        picks = [dict(element=i,position=i,is_captain=i==1,is_vice_captain=i==2)
                 for i in range(1,16)]
        responses = {
            f"entry/{manager}/history/":dict(current=rows,chips=[dict(event=4,name="freehit")]),
            f"entry/{manager}/transfers/":[dict(event=3,time="2026-08-20T12:00:00Z",
                element_out=16,element_in=1,element_in_cost=50)],
            f"entry/{manager}/event/3/picks/":dict(picks=picks)}
        with patch.object(m,"_json",side_effect=responses.__getitem__):
            result=m.public_manager(5,manager,{i:dict(now_cost=54) for i in range(1,16)})
        self.assertEqual(result[1:3],(2,6))
        self.assertEqual(result[-1],3)
        self.assertEqual(len(result[0]),15)
        self.assertNotIn("freehit",result[3])
        self.assertEqual(result[0][0]["selling_price"],52)
        self.assertIsNone(result[0][1]["selling_price"])

    def test_incomplete_history_rejected(self):
        with patch.object(m,"_json",side_effect=[dict(current=[dict(event=2)],chips=[]),[]]):
            with self.assertRaisesRegex(ValueError,"Incomplete manager history"):
                m.public_manager(4,7,{})
