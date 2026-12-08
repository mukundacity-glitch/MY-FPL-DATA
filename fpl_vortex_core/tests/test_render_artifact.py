import hashlib
from pathlib import Path
import tempfile
import unittest
from fpl_vortex_core.contracts import release_policy as p

class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'fresh.mp4'
        self.path.write_bytes(b'new media bytes')
        self.args = dict(snapshot_id='a'*64, gameweek=16, model_version='v1',
                         design_digest='b'*64, template_digest='c'*64, run_id='run1',
                         run_started_at='2026-12-10T10:00:00Z')
        self.now = '2026-12-10T10:10:00Z'
        self.receipt = dict(snapshot_id='a'*64, gameweek=16, model_version='v1',
                            design_sha256='b'*64, template_sha256='c'*64, run_id='run1',
                            artifact_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest(),
                            rendered_at='2026-12-10T10:05:00Z', qa_passed=True, origin='fresh_render')
    def verify(self):
        return p.verify_render_artifact(self.path, self.receipt, now=self.now, **self.args)
    def test_verified_bytes(self):
        self.assertEqual(self.verify(), self.receipt['artifact_sha256'])
    def test_changed_bytes(self):
        self.path.write_bytes(b'old video')
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'): self.verify()
    def test_future_receipt(self):
        self.receipt['rendered_at'] = '2026-12-10T10:11:00Z'
        with self.assertRaisesRegex(ValueError, 'Future render'): self.verify()
    def test_missing_file(self):
        self.path.unlink()
        with self.assertRaisesRegex(ValueError, 'regular file'): self.verify()
    def test_symlink(self):
        old = self.path.with_suffix('.old')
        self.path.rename(old)
        self.path.symlink_to(old)
        with self.assertRaisesRegex(ValueError, 'regular file'): self.verify()
    def test_empty_file(self):
        self.path.write_bytes(b'')
        self.receipt['artifact_sha256'] = hashlib.sha256(b'').hexdigest()
        with self.assertRaisesRegex(ValueError, 'Empty'): self.verify()
    def test_mixed_gameweek(self):
        self.receipt['gameweek'] = 15
        with self.assertRaisesRegex(ValueError, 'Render mismatch'): self.verify()
    def test_old_audio_or_graphic(self):
        self.receipt['origin'] = 'cached'
        with self.assertRaisesRegex(ValueError, 'Legacy or cached'): self.verify()
    def test_qa_failure(self):
        self.receipt['qa_passed'] = False
        with self.assertRaisesRegex(ValueError, 'Media quality'): self.verify()

if __name__ == '__main__': unittest.main()
