"""Align externally *provided*, measured PCM segments to the local shadow scene plan. No TTS/network."""
from array import array
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import wave

from ..benchmark.fdr_cycle import canonical

RATE, CHANNELS, WIDTH = 48_000, 2, 2
STRIDE = CHANNELS*WIDTH


def tokens(text):
    return re.findall(r"[^\W_]+",text.casefold(),re.UNICODE)


def align_episode(plan, segments, destination):
    """Require per-scene measured word spans on the supplied final PCM, never provider ticks.

    This validates synchronization/identity binding, not acoustic speaker identity:
    profile and independent-ASR entries are upstream evidence, not a voice certificate.
    """
    if (plan["fps"]!=40 or plan["sample_rate"]!=RATE or not plan["scenes"]
        or len(segments)!=len(plan["scenes"])):
        raise ValueError("Missing paired scenes and measured audio")
    out=Path(destination);pcm=bytearray();caption_words=[]
    for scene,(wav,receipt) in zip(plan["scenes"],segments,strict=True):
        lo,hi=scene["planned_start_sample"],scene["planned_end_sample_exclusive"]
        if (type(lo) is not int or type(hi) is not int or not lo==len(pcm)//STRIDE<hi
            or hi-lo!=6*RATE or scene["start_frame"]*RATE!=lo*40 or scene["end_frame_exclusive"]*RATE!=hi*40
            or sha256(scene["text"].encode()).hexdigest()!=scene["text_sha256"]):
            raise ValueError("Broken scene timing or script identity")
        data=Path(wav).read_bytes()
        if (sha256(data).hexdigest()!=receipt["audio_sha256"] or receipt["fixture_id"]!=scene["fixture_id"]
            or receipt["script_sha256"]!=scene["text_sha256"] or receipt["master_sha256"]!=plan["master_sha256"]
            or receipt["profile"]!=plan["profile"] or receipt["timing_basis"]!="measured_final_pcm"
            or tokens(receipt["independent_asr_text"])!=tokens(scene["text"])):
            raise ValueError("Audio or transcript does not match this forecast/scene/profile")
        with wave.open(BytesIO(data),"rb") as f:
            if (f.getframerate(),f.getnchannels(),f.getsampwidth(),f.getcomptype())!=(RATE,CHANNELS,WIDTH,"NONE"):
                raise ValueError("Wrong episode audio format")
            n=f.getnframes()
            if not 0<n<=hi-lo:
                raise ValueError("Audio overran scene; do not cut speech or stretch narration")
            samples=f.readframes(n)
            if len(samples)!=n*STRIDE: raise ValueError("Truncated episode audio")
        v=array("h");v.frombytes(samples)
        if sys.byteorder=="big": v.byteswap()
        if max(map(abs,v))>=32767: raise ValueError("Clipped PCM")
        words=receipt["words"]
        if (len(words)!=len(tokens(scene["text"]))
            or [t for w in words for t in tokens(w["text"])]!=tokens(scene["text"])):
            raise ValueError("Omitted, repeated, or substituted words")
        prev=0
        for w in words:
            start,end=w["start_sample"],w["end_sample_exclusive"]
            if (type(start) is not int or type(end) is not int or not prev<=start<end<=n
                or not any(abs(x)>103 for x in v[start*CHANNELS:end*CHANNELS])):
                raise ValueError("Out-of-range, overlapping or silent measured word")
            caption_words.append(dict(fixture_id=scene["fixture_id"],text=w["text"],start_sample=start+lo,
                                      end_sample_exclusive=end+lo))
            prev=end
        pcm.extend(samples)
        pcm.extend(bytes((hi-lo-n)*STRIDE))
    out.mkdir(parents=True,exist_ok=False)
    with wave.open(str(out/"narration.wav"),"wb") as f:
        f.setparams((CHANNELS,WIDTH,RATE,0,"NONE","not compressed"))
        f.writeframes(pcm)
    result=dict(method="measured_final_pcm_with_scene_padding",plan_sha256=sha256(canonical(plan)).hexdigest(),
                audio_sha256=sha256((out/"narration.wav").read_bytes()).hexdigest(),frames=len(pcm)//STRIDE,
                profile_claim_verified_acoustically=False,production_release_enabled=False,words=caption_words)
    (out/"alignment.json").write_bytes(canonical(result))
    return result
