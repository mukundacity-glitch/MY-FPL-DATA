import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from fpl_vortex_core.ingestion.legacy_archive import ROOT, INDEX, verify_archive


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.root = self.repo / ROOT
        self.root.mkdir(parents=True)
        (self.root / 'notebooks').mkdir()
        items = []
        for name in ('DAY2', 'DAY3', 'WC_FH'):
            original = 'a'*64
            nb = dict(metadata={'fpl_vortex_archive': dict(status='reference_only_not_executable',
                      original_sha256=original, removed_embedded_png_count=0)},
                      cells=[dict(cell_type='code', source='x = 1', metadata={}, outputs=[], execution_count=None)])
            path = self.root / 'notebooks' / (name + '_source.ipynb')
            raw = json.dumps(nb).encode()
            path.write_bytes(raw)
            items.append(dict(name=name, destination=(ROOT/'notebooks'/path.name).as_posix(),
                original_sha256=original, archive_sha256=hashlib.sha256(raw).hexdigest(), cells=1,
                code_cells=1, removed_pngs=[]))
        self.receipt = self.root / 'notebooks/source_receipt.json'
        self.receipt.write_text(json.dumps({'files':items}))
        (self.root / 'math.py').write_text('x = 1\n')
        self.index()
    def index(self):
        rows=[]
        for p in sorted(self.root.rglob('*')):
            if p.is_file() and p.name!=INDEX:
                raw=p.read_bytes()
                rows.append(dict(path=p.relative_to(self.root).as_posix(),size=len(raw),
                    git_blob=hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()))
        (self.root/INDEX).write_text(json.dumps(dict(schema_version=1,status='reference_only',files=rows)))
    def test_valid(self):
        self.assertEqual(verify_archive(self.repo)['notebooks'],3)
    def test_modified_source(self):
        (self.root/'math.py').write_text('x = 2\n')
        with self.assertRaisesRegex(ValueError,'blob mismatch'): verify_archive(self.repo)
    def test_missing_source(self):
        (self.root/'math.py').unlink()
        with self.assertRaisesRegex(ValueError,'inventory mismatch'): verify_archive(self.repo)
    def test_untracked_source(self):
        (self.root/'extra.py').write_text('x = 2')
        with self.assertRaisesRegex(ValueError,'inventory mismatch'): verify_archive(self.repo)
    def test_path_traversal(self):
        p=self.root/INDEX; index=json.loads(p.read_text()); index['files'][0]['path']='../outside'; p.write_text(json.dumps(index))
        with self.assertRaisesRegex(ValueError,'Invalid archive path'): verify_archive(self.repo)
    def test_symlink(self):
        p=self.root/'math.py'; p.unlink(); p.symlink_to(self.receipt)
        with self.assertRaisesRegex(ValueError,'Symlink'): verify_archive(self.repo)
    def test_saved_notebook_output_rejected_even_with_updated_hashes(self):
        p=self.root/'notebooks/DAY2_source.ipynb'; nb=json.loads(p.read_text()); nb['cells'][0]['outputs']=[{'output_type':'stream','text':'cached'}];p.write_text(json.dumps(nb))
        receipt=json.loads(self.receipt.read_text()); receipt['files'][0]['archive_sha256']=hashlib.sha256(p.read_bytes()).hexdigest(); self.receipt.write_text(json.dumps(receipt)); self.index()
        with self.assertRaisesRegex(ValueError,'Stored notebook outputs'): verify_archive(self.repo)

if __name__ == '__main__': unittest.main()
