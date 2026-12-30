import json
import unittest

from fpl_vortex_core.ingestion.pitch_api_research import parse_shot


class PitchShotTest(unittest.TestCase):
    url = "https://api.pitchapi.dev/v1/matches/m_a/shots/s_b"

    def sample(self, **edits):
        shot = dict(id="s_b", player={"id": "p_c"}, team_id="t_d", x=94, y=34, expected_goals=.75)
        return json.dumps({"data": {**shot, **edits}}).encode()

    def test_source_bound(self):
        row = parse_shot(self.sample(), self.url)
        self.assertEqual((row["match_id"], row["shot_id"], row["xg"], row["xgot"]), ("m_a", "s_b", .75, None))
        self.assertTrue(row["research_only"])
        self.assertEqual(row["x_m"], 94)

    def test_invalid(self):
        for edits in ({"x": 106}, {"y": -1}, {"expected_goals": True}, {"expected_goals": float("nan")},
                      {"expected_goals_on_target": 1.1}, {"id": "s_other"}):
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                parse_shot(self.sample(**edits), self.url)
        for url in (self.url + "?token=secret", self.url.replace("api.pitchapi.dev", "other.example")):
            with self.assertRaises(ValueError):
                parse_shot(self.sample(), url)

    def test_match_list(self):
        from fpl_vortex_core.ingestion.pitch_api_research import parse_match_shots
        url = self.url.rsplit("/", 1)[0]
        shot = json.loads(self.sample())["data"]
        group = {"period": "first", "shots": [shot]}
        data = {"match_id": "m_a", "periods": [group]}
        encode = lambda: json.dumps({"data": data}).encode()
        row, = parse_match_shots(encode(), url)
        self.assertEqual((row["period"], row["source_url"]), ("first", url))
        group["shots"].append(shot)
        with self.assertRaises(ValueError):
            parse_match_shots(encode(), url)
        group["shots"] = []
        self.assertEqual(parse_match_shots(encode(), url), [])
        data["match_id"] = "m_other"
        with self.assertRaises(ValueError):
            parse_match_shots(encode(), url)
