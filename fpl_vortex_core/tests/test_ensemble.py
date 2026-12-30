import unittest
from fpl_vortex_core.benchmark.ensemble import benchmark


def row(f, ident, a, b, y):
    def day(n): return f"2026-09-{n:02}T12:00:00Z"
    d = 2 if f=="v" else 12
    return dict(fold=f,target_id=ident,forecast_as_of=day(d),deadline=day(d+1),kickoff=day(d+2),
                outcome_as_of=day(d+3),p_a=a,p_b=b,actual=y)


class BlendTests(unittest.TestCase):
    def setUp(self):
        self.rows=[row("v","1",1,0,1),row("v","2",1,0,0),row("t","3",.2,.8,0)]
    def run_model(self):
        return benchmark(self.rows,validation_folds=["v"],test_folds=["t"])
    def test_brier_optimum_and_test_labels_never_fit(self):
        r=self.run_model()
        self.assertEqual(r["weight_component_a"],.5)
        self.assertEqual(r["held_out"]["ensemble_brier"],.25)
        self.rows[-1]["actual"]=1
        self.assertEqual(self.run_model()["weight_component_a"],.5)
    def test_validation_clock_and_target_overlap(self):
        self.rows[0]["outcome_as_of"]=self.rows[-1]["forecast_as_of"]
        with self.assertRaises(ValueError): self.run_model()
        self.setUp(); self.rows[-1]["target_id"]="1"
        with self.assertRaises(ValueError): self.run_model()
    def test_nonfinite_missing_probability_or_post_deadline_rejected(self):
        for key,value in (("p_a",None),("p_b",float("nan")),("forecast_as_of",self.rows[-1]["deadline"])):
            with self.subTest(key=key):
                self.setUp();self.rows[-1][key]=value
                with self.assertRaises(ValueError): self.run_model()
    def test_identical_forecasts_prefer_component_b_and_no_promotion(self):
        for r in self.rows: r["p_b"]=r["p_a"]
        result=self.run_model()
        self.assertEqual(result["weight_component_b"],1.)
        self.assertIs(result["promotion_allowed"],False)
