"""Sample-accurate alignment through explicitly recorded, silence-only cuts.

A cue already measured against source PCM is required. Provider ticks alone
are not a measurement on decoded audio. No automatic acceptance of voice,
speech coverage, or unmeasured post-processing is made here.
"""

import hashlib
import sys
import wave
from array import array
from io import BytesIO
from pathlib import Path

RATE = 48_000
CHANNELS = 2
WIDTH = 2


def align_pcm(source, destination, cues, cuts=(), *, silence_db=-50):
    """Trim quiet sample intervals and transform measured cues deterministically.

    All intervals are [start_frame, end_frame) on the source sample grid.
    A cut crossing a cue is a hard failure, not an excuse to drop the cue.
    """
    if type(silence_db) not in (int, float) or not -96 <= silence_db <= -30:
        raise ValueError("Invalid silence threshold")
    raw = Path(source).read_bytes()
    with wave.open(BytesIO(raw), "rb") as reader:
        if (reader.getframerate(), reader.getnchannels(), reader.getsampwidth(), reader.getcomptype()) != (
            RATE, CHANNELS, WIDTH, "NONE"
        ):
            raise ValueError("Expected 48 kHz stereo signed 16-bit PCM")
        total = reader.getnframes()
        pcm = reader.readframes(total)
    stride = CHANNELS * WIDTH
    if not total or len(pcm) != total * stride:
        raise ValueError("Incomplete source PCM")

    def checked(intervals):
        last_end = 0
        for start, end in intervals:
            if type(start) is not int or type(end) is not int or not last_end <= start < end <= total:
                raise ValueError("Invalid, unordered or overlapping frame bounds")
            last_end = end
            yield start, end

    edit = tuple(checked(cuts))
    cues = tuple(cues)
    if not cues or any(not isinstance(row["text"], str) or not row["text"].strip() for row in cues):
        raise ValueError("Missing measured narration cues")
    measured = tuple(checked((row["start_frame"], row["end_frame"]) for row in cues))
    threshold = 32767 * 10 ** (silence_db / 20)
    pieces, cursor = [], 0
    for start, end in edit:
        if any(start < b and a < end for a, b in measured):
            raise ValueError("Silence cut intersects a measured cue")
        removed = array("h")
        removed.frombytes(pcm[start*stride:end*stride])
        if sys.byteorder == "big":
            removed.byteswap()
        if max(abs(value) for value in removed) > threshold:
            raise ValueError("Cut contains non-silent PCM")
        pieces.append(pcm[cursor*stride:start*stride])
        cursor = end
    pieces.append(pcm[cursor*stride:])
    final = b"".join(pieces)
    def map_frame(frame):
        return frame - sum(end - start for start, end in edit if end <= frame)

    aligned = [{"text": row["text"], "start_frame": map_frame(start), "end_frame": map_frame(end)}
               for row, (start, end) in zip(cues, measured, strict=True)]
    buffer = BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setparams((CHANNELS, WIDTH, RATE, 0, "NONE", "not compressed"))
        writer.writeframes(final)
    with Path(destination).open("xb") as target:
        target.write(buffer.getbuffer())
    return {"method": "measured_pcm_cues_remapped_through_silence_only_cuts",
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "output_sha256": hashlib.sha256(buffer.getbuffer()).hexdigest(),
            "sample_rate_hz": RATE, "frames": len(final) // stride, "cues": aligned}
