import unittest
import json
import hashlib
from compare_consumer_math import compare


class ParityTests(unittest.TestCase):
    def test_scope_and_mismatch(self):
        m=dict(season="2026-27",start_gameweek=15,target_deadline="test",selected_math={"version":"a"})
        row=dict(player_id=1,gameweek=15,analytical_xpts=4.5)
        raw=json.dumps(dict(metadata=m,tables={"player_gameweek":[row]})).encode()
        receipt=dict(m,forecast_sha256=hashlib.sha256(raw).hexdigest())
        p=dict(receipt,tables={"player_gameweek":dict(fields=["analytical_xpts"],
                    rows=[dict(row)],require_full_table=True)})
        self.assertTrue(compare(raw,receipt,p)["comparisons"]["player_gameweek"]["complete_table"])
        p["tables"]["player_gameweek"]["rows"][0]["analytical_xpts"]=4.6
        with self.assertRaisesRegex(ValueError,"Numerical mismatch"):
            compare(raw,receipt,p)
        p["tables"]["player_gameweek"]["rows"]=[]
        with self.assertRaises(ValueError):
            compare(raw,receipt,p)
