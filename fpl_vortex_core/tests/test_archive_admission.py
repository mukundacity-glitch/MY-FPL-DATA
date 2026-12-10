import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from fpl_vortex_core.ingestion.point_in_time import load_as_of


class ArchiveAdmissionTests(unittest.TestCase):
    deadline = "2026-12-06T10:00:00Z"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def save(self, path, *, observed="2026-12-05T10:00:00Z",
             effective="2026-12-05T00:00:00Z", target=None, value=1):
        payload = {"target_deadline": target or self.deadline, "value": value}
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        item = dict(observed_at=observed, effective_at=effective, evidence_class="point_in_time",
                    payload=payload, sha256=hashlib.sha256(raw).hexdigest())
        (self.root / f"{path}.json").write_text(json.dumps(item))

    def test_future_effective_at_observation_is_invalid(self):
        self.save("impossible", effective="2026-12-05T11:00:00Z")
        with self.assertRaisesRegex(ValueError, "effective after observation"):
            load_as_of(self.root, self.deadline)

    def test_wrong_fold_cannot_shadow_matching_edition(self):
        self.save("matching")
        self.save("old-fold", observed="2026-12-05T11:00:00Z", target="2026-12-05T14:00:00Z", value=2)
        self.assertEqual(load_as_of(self.root, self.deadline, match_target=True)["payload"]["value"], 1)

    def test_conflicting_equal_revisions_fail_closed(self):
        self.save("a")
        self.save("b", value=2)
        with self.assertRaisesRegex(ValueError, "Conflicting point-in-time"):
            load_as_of(self.root, self.deadline, match_target=True)
