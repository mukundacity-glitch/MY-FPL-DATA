import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from fpl_vortex_core.media.master_episode import episode_contract, select_rows
from fpl_vortex_core.media.episode_alignment import align_episode, tokens

ROOT=Path(__file__).resolve().parents[2]


class EpisodeTests(unittest.TestCase):
    def make_plan(self):
        rows=[dict(fixture_id=7,home="Man City",away="Man Utd",home_code="MCI",away_code="MUN",home_xg=1.37,away_xg=0.64)]
        return episode_contract(ROOT,{"metadata":{"snapshot_id":"example"}}, "a"*64,rows)

    def test_pinned_original_pronunciation(self):
        plan=self.make_plan()
        self.assertEqual(plan["scenes"][0]["text"],"Manchester City, one point three seven projected goals. Manchester United, zero point six four.")
        self.assertEqual(plan["profile"],dict(voice="en-GB-RyanNeural",rate="+16%",pitch="+4Hz",volume="+0%"))

    def test_wrong_source_fails_before_interpretation(self):
        with self.assertRaisesRegex(ValueError,"authenticated source"):
            select_rows({"metadata":{"source_sha256":{"official_schedule":"a"*64}}},b"irrelevant")

    def test_measured_pcm_fixture_only_offsets_and_rejection(self):
        plan=self.make_plan();s=plan["scenes"][0];words=tokens(s["text"])
        with TemporaryDirectory() as t:
            d=Path(t);wav=d/"fixture.wav"
            with wave.open(str(wav),"wb") as f:
                f.setparams((2,2,48000,0,"NONE","not compressed"))
                f.writeframes(b"\xfa\x01"*2*1000)
            receipt=dict(audio_sha256=hashlib.sha256(wav.read_bytes()).hexdigest(),fixture_id=7,
                master_sha256=plan["master_sha256"],script_sha256=s["text_sha256"],profile=plan["profile"],
                timing_basis="measured_final_pcm",independent_asr_text=s["text"],
                words=[{"text":w,"start_sample":i*10,"end_sample_exclusive":i*10+10} for i,w in enumerate(words)])
            ok=align_episode(plan,[(wav,receipt)],d/"pass")
            self.assertFalse(ok["profile_claim_verified_acoustically"])
            self.assertEqual(ok["frames"],288000)
            for key,value in (("timing_basis","provider_ticks"),("fixture_id",2),("independent_asr_text","wrong"),("words",receipt["words"][:-1])):
                with self.subTest(key=key),self.assertRaises(ValueError):
                    align_episode(plan,[(wav,{**receipt,key:value})],d/"unwritten")
