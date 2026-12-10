import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from fpl_vortex_core.benchmark.walk_forward import walk_forward

D1 = "2026-10-10T10:00:00Z"
D2 = "2026-10-17T10:00:00Z"

class Reader:
    model_id = "reader"
    def predict(self, evidence):
        return [{"xpts": evidence["payload"]["value"]}]

class Mutator:
    model_id = "mutator"
    def predict(self, evidence):
        evidence["payload"]["value"] = 99
        return [{"xpts": 99}]

class WalkForwardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        payload = {"value": 3}
        stamp = "2026-10-09T10:00:00Z"
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        (self.root / "source.json").write_text(json.dumps(dict(payload=payload,
            observed_at=stamp, effective_at=stamp, evidence_class="original",
            sha256=hashlib.sha256(blob).hexdigest())))
        self.settled = []

    def settle(self, deadline):
        self.settled.append(deadline)
        return []

    def test_candidate_inputs_are_isolated(self):
        row = walk_forward([D1], self.root, [Mutator, Reader], self.settle)[0]
        self.assertEqual(row["predictions"]["reader"], [{"xpts": 3}])

    def test_equivalent_deadlines_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate deadlines"):
            walk_forward([D1, "2026-10-10T06:00:00-04:00"], self.root, [Reader], self.settle)
        self.assertEqual(self.settled, [])

    def test_generator_candidates_reused_across_folds(self):
        rows = walk_forward([D2, D1], self.root, (x for x in [Reader]), self.settle)
        self.assertEqual([list(r["predictions"]) for r in rows], [["reader"], ["reader"]])
        self.assertEqual(self.settled, [D1, D2])

    def test_empty_candidates_rejected(self):
        with self.assertRaisesRegex(ValueError, "No candidates"):
            walk_forward([D1], self.root, [], self.settle)
        self.assertEqual(self.settled, [])

    def test_candidate_identity_stable(self):
        ids = iter(["reader", "changed"])
        def factory():
            model = Reader()
            model.model_id = next(ids)
            return model
        with self.assertRaisesRegex(ValueError, "Candidate identity changed"):
            walk_forward([D1, D2], self.root, [factory], self.settle)
        self.assertEqual(self.settled, [D1])

    def test_predictions_detached_from_adapter_state(self):
        shared = [{"xpts": 3}]
        class Shared:
            model_id = "shared"
            def predict(self, evidence):
                return shared
        def settle(deadline):
            shared[0]["xpts"] = 99
            return []
        row = walk_forward([D1], self.root, [Shared], settle)[0]
        self.assertEqual(row["predictions"]["shared"], [{"xpts": 3}])

    def test_duplicate_candidate_rejected_before_settlement(self):
        with self.assertRaisesRegex(ValueError, "Duplicate candidate"):
            walk_forward([D1], self.root, [Reader, Reader], self.settle)
        self.assertEqual(self.settled, [])

    def test_empty_deadlines_rejected(self):
        with self.assertRaisesRegex(ValueError, "No deadlines"):
            walk_forward([], self.root, [Reader], self.settle)
        self.assertEqual(self.settled, [])

if __name__ == "__main__":
    unittest.main()
