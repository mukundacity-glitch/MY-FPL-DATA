import unittest,tempfile
from pathlib import Path
from captions import make_post,write_caption,MESSAGES,TAGS
from publish_drive import planned_files
class TestCaptions(unittest.TestCase):
    def test_all_gameweeks_and_tabs(self):
        for name in MESSAGES:
            for gw in range(1,39):
                body,tags,post=make_post(name,gw,{})
                self.assertTrue(277<=len(post)<=280,(name,gw,len(post)))
                self.assertEqual(post,body+'\n'+tags)
                self.assertEqual(tags.count('#'),3)
                self.assertTrue(post.isascii())
    def test_withhold(self):
        with tempfile.TemporaryDirectory() as d:
            write_caption(d,'price_watch','Price Watch',13,{},reason='Missing imagery')
            self.assertEqual((Path(d)/'price_watch_hashtags.txt').read_text(),'')
            self.assertIn('DO NOT POST',(Path(d)/'price_watch_post.txt').read_text())
    def test_fixed_filenames(self):
        p=list(planned_files(Path('/tmp/output')))
        self.assertEqual(len(p),53)
        self.assertEqual(len(set(x[1] for x in p)),53)
