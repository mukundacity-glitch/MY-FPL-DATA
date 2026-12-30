"""Source-derived voice policy and measured cue interface; no implicit paid fallback."""
import json
from pathlib import Path

def load_profile(path: Path, visual_type: str):
    config = json.loads(path.read_text())
    profile = "animated" if visual_type in config["animated_visual_types"] else "default"
    return {"voice": config["voice"], **config["profiles"][profile]}

async def stream_raw(text, visual_type, config_path, destination, *, consent=False):
    """Raw provider word boundaries, not final timestamps after FFmpeg trimming."""
    if not consent:
        raise PermissionError("Explicit consent required to send narration to Microsoft")
    if not text.strip():
        raise ValueError("Empty narration")
    import edge_tts
    import asyncio
    from importlib.metadata import version
    if not (7,3,1) <= tuple(int(x) for x in version("edge-tts").split(".")[:3]) < (8,0,0):
        raise RuntimeError("Unsupported Edge TTS version")
    profile = load_profile(config_path, visual_type)
    if destination.exists():
        raise FileExistsError(destination)
    temp = destination.with_suffix(".part.mp3")
    timings = []
    async def collect():
        comm = edge_tts.Communicate(text, **profile, boundary="WordBoundary")
        with temp.open("xb") as out:
            async for event in comm.stream():
                if event["type"] == "audio":
                    out.write(event["data"])
                elif event["type"] == "WordBoundary":
                    timings.append({"text":event["text"],"offset_ticks":event["offset"],"duration_ticks":event["duration"]})
    try:
        await asyncio.wait_for(collect(),timeout=90)
        if not timings or not temp.stat().st_size:
            raise RuntimeError("Missing provider audio or timings")
        temp.rename(destination)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return {"raw_audio":str(destination),"alignment":"provider_raw_word_boundaries","timings":timings}
