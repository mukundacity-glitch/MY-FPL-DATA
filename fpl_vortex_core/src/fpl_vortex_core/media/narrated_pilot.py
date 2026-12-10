"""Verify a short, private, native 4K/40fps narrated shadow pilot."""

from fractions import Fraction
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import re
import subprocess
import wave

from .boards import SIZE

FPS = 40
SAMPLE_RATE = 48_000
TICKS_PER_SECOND = 10_000_000
WORDS = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?")


def _cmd(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=180).stdout


def _words(text):
    return WORDS.findall(text.casefold())


def captions(script, timings, frames):
    """Validate exact provider word coverage and bound the cue track to decoded PCM."""
    phrases = re.findall(r"[^.!?]+[.!?]?", script)
    if not timings or [w for row in timings for w in _words(row["text"])] != _words(script):
        raise ValueError("Provider words do not cover the script exactly")
    timed = []
    previous = -1
    for row in timings:
        start, length = row["offset_ticks"], row["duration_ticks"]
        if (type(start) is not int or type(length) is not int or
                start < 0 or length <= 0 or start < previous or not _words(row["text"])):
            raise ValueError("Invalid provider word clock")
        if (start + length)*SAMPLE_RATE > (frames + 960)*TICKS_PER_SECOND:
            raise ValueError("Last provider word extends beyond decoded audio")
        previous = start
        timed.append((start, start+length, len(_words(row["text"]))))
    out = []
    index = 0
    last_end = 0
    for phrase in phrases:
        count, taken, cursor = len(_words(phrase)), 0, index
        if not count:
            continue
        while taken < count:
            taken += timed[cursor][2]
            cursor += 1
        if taken != count or timed[index][0] < last_end:
            raise ValueError("Phrase crosses a timed word or overlaps a prior cue")
        start, end = timed[index][0], timed[cursor-1][1]
        out.append({"text": phrase.strip(), "start_ticks": start, "end_ticks": end})
        index, last_end = cursor, end
    if index != len(timed):
        raise ValueError("Unaccounted provider words")
    return out


def _srt_time(ticks):
    ms = round(ticks / 10_000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def build_shadow_pilot(board, mp3, raw_receipt, script, output):
    """Build a local MP4 with a timed caption track; no network calls or publishing."""
    from PIL import Image
    board, mp3, output = Path(board), Path(mp3), Path(output)
    with Image.open(board) as image:
        if image.size != SIZE:
            raise ValueError("Board must be native 3840 x 2160")
        image.verify()
    output.mkdir(parents=True, exist_ok=False)
    pcm, srt, mp4 = (output / filename for filename in ("narration.wav", "captions.srt", "pilot.mp4"))
    _cmd("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(mp3),
         "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le", str(pcm))
    with wave.open(str(pcm), "rb") as src:
        frames = src.getnframes()
        if src.getframerate() != SAMPLE_RATE or src.getnchannels() != 2 or frames <= 0:
            raise ValueError("Unexpected decoded PCM")
    rows = captions(script, raw_receipt["timings"], frames)
    srt.write_text("\n".join(
        f"{i}\n{_srt_time(r['start_ticks'])} --> {_srt_time(r['end_ticks'])}\n{r['text']}\n"
        for i, r in enumerate(rows, 1)), encoding="utf-8")
    nframes = ceil(frames * FPS / SAMPLE_RATE)
    duration = nframes / FPS
    _cmd("ffmpeg", "-nostdin", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(board),
         "-i", str(pcm), "-i", str(srt), "-map", "0:v", "-map", "1:a", "-map", "2:s",
         "-r", str(FPS), "-fps_mode", "cfr", "-t", f"{duration:.6f}", "-af", "apad",
         "-c:v", "libx264", "-preset", "ultrafast", "-threads", "3", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-c:s", "mov_text", "-movflags", "+faststart", str(mp4))
    probe = json.loads(_cmd("ffprobe", "-v", "error", "-show_streams", "-of", "json", str(mp4)))
    video, audio, subtitles = ([st for st in probe["streams"] if st["codec_type"] == kind]
                               for kind in ("video", "audio", "subtitle"))
    if len(video) != 1 or len(audio) != 1 or len(subtitles) != 1:
        raise ValueError("Incorrect output streams")
    if (video[0]["width"], video[0]["height"]) != SIZE or any(
            Fraction(video[0][key]) != FPS for key in ("avg_frame_rate", "r_frame_rate")):
        raise ValueError("Invalid technical picture specs")
    if (int(video[0]["nb_frames"]) != nframes or int(audio[0]["sample_rate"]) != SAMPLE_RATE or
            audio[0]["channels"] != 2 or abs(float(audio[0]["duration"]) - duration) > .03):
        raise ValueError("Picture and narration durations do not align")
    _cmd("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "3",
         "-i", str(mp4), "-map", "0:v", "-map", "0:a", "-f", "null", "-")
    decoded_srt = _cmd("ffmpeg", "-nostdin", "-v", "error", "-i", str(mp4),
                       "-map", "0:s:0", "-f", "srt", "-")
    for row in rows:
        stamp = f"{_srt_time(row['start_ticks'])} --> {_srt_time(row['end_ticks'])}"
        if stamp + "\n" + row["text"] not in decoded_srt:
            raise ValueError("Encoded subtitle text or timing changed")
    loudness = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(mp4), "-map", "0:a:0",
         "-af", "ebur128=peak=true", "-f", "null", "-"],
        check=True, capture_output=True, text=True, timeout=90).stderr.rsplit("Summary:", 1)[-1]
    level = re.search(r"I:\s*(-?\d+(?:\.\d+)?) LUFS", loudness)
    peak = re.search(r"Peak:\s*(-?\d+(?:\.\d+)?) dBFS", loudness)
    if not level or not peak or float(peak[1]) >= 0 or float(level[1]) <= -65:
        raise ValueError("Silent, unmeasured, or clipping narration")
    return {"status": "private_technical_pilot", "production_release_enabled": False,
            "video_frames": nframes, "fps": FPS, "native_pixels": list(SIZE),
            "duration_seconds": duration, "sample_rate_hz": SAMPLE_RATE, "cue_count": len(rows),
            "integrated_lufs": float(level[1]), "true_peak_dbtp": float(peak[1]),
            "narration_sha256": sha256(mp3.read_bytes()).hexdigest(),
            "board_sha256": sha256(board.read_bytes()).hexdigest(), "mp4_sha256": sha256(mp4.read_bytes()).hexdigest(),
            "timing_limit": "Provider raw words; not independently forced-aligned to audio."}
