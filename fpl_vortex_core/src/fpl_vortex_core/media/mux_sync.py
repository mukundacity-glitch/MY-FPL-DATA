"""Audit alignment of decoded final media against its supplied mastered WAV."""
import hashlib
import json
from math import isfinite
from pathlib import Path
import subprocess

import numpy as np
from scipy.signal import correlate


def decode(path):
    return np.frombuffer(subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1",
        "-ar", "16000", "-f", "f32le", "-"
    ], timeout=180), dtype="<f4").astype(float)


def compare(reference, final, *, scene_boundaries=None):
    """Check one voiced half-second per scene, or by thirds for a short pilot.

    Scene boundaries describe the mastered WAV timeline, not raw TTS cues.
    They must span the complete reference. A long render needs this evidence
    plus separate speech/caption checks; three pilot windows are not enough.
    """
    n = 8000
    pad = 1600
    metrics = []
    if len(reference) < n * 3:
        raise ValueError("At least 1.5 seconds of reference audio required")
    if not len(final) or not np.all(np.isfinite(reference)) or not np.all(np.isfinite(final)):
        raise ValueError("Missing or invalid decoded audio")
    if scene_boundaries is None:
        edges = [round(i * len(reference) / 3) for i in range(4)]
    else:
        boundaries = list(scene_boundaries)
        if (len(boundaries) < 2 or any(type(t) not in (int, float) or not isfinite(t) for t in boundaries)):
            raise ValueError("Invalid scene boundaries")
        edges = [round(t * 16000) for t in boundaries]
        if edges[0] != 0 or edges[-1] != len(reference) or any(b-a < n for a,b in zip(edges, edges[1:])):
            raise ValueError("Scene boundaries must cover reference without gaps or short scenes")
    for first, end in zip(edges, edges[1:]):
        starts = range(first, end-n+1, n // 4)
        start = max(starts, key=lambda i: np.var(reference[i:i+n]))
        x = reference[start:start+n]
        x = x - x.mean()
        left = max(0, start-pad)
        y = final[left:start+n+pad]
        if len(y) < n or np.std(x) < .002:
            raise ValueError("Missing or silent comparison window")
        scores = correlate(y, x, mode="valid", method="fft")
        sums = np.r_[0., y.cumsum()]
        sq = np.r_[0., (y*y).cumsum()]
        energy = sq[n:] - sq[:-n] - (sums[n:] - sums[:-n])**2 / n
        scores /= np.sqrt(np.maximum(energy, 1e-20) * np.dot(x, x))
        k = int(np.argmax(scores))
        metrics.append({"source_seconds": start/16000, "lag_ms": (left+k-start)/16,
                        "correlation": float(scores[k])})
    return {"windows": metrics, "aligned": all(abs(m["lag_ms"]) <= 25 and m["correlation"] >= .90 for m in metrics)}


def audit(wav, mp4, *, scene_boundaries=None):
    probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(mp4)], timeout=45))
    starts = [float(next(s for s in probe["streams"] if s["codec_type"] == kind)["start_time"]) for kind in ("audio", "video")]
    result = compare(decode(wav), decode(mp4), scene_boundaries=scene_boundaries)
    result["audio_minus_video_start_ms"] = 1000*(starts[0]-starts[1])
    result["aligned"] &= abs(result["audio_minus_video_start_ms"]) <= 25
    for key, path in (("wav", wav), ("mp4", mp4)):
        with Path(path).open("rb") as stream:
            result[key+"_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result
