"""Offline, private Master forecast -> 4K visual + narration script and timing contract."""
import argparse
import ast
import gzip
import json
from pathlib import Path
from hashlib import sha256

from ..master import read
from ..benchmark.fdr_cycle import canonical
from ..ingestion.point_in_time import instant
from .fixture_episode import _render_rows, digest
from .voice import load_profile


SPEECH_SOURCE = "f50f4ef794a6420567a45545319af88d83c7c32cb15859fe1f018fc90a4325c1"


def original_speech(root):
    """Use only the checksum-pinned pure speech module, never execute the notebook/UI."""
    notebook = json.loads((Path(root)/"legacy_benchmarks/v1/notebooks/WC_FH_source.ipynb").read_bytes())
    for cell in notebook["cells"]:
        for line in "".join(cell["source"]).splitlines():
            if "tts_narration.py').write_text(" not in line:
                continue
            node=ast.parse(line).body[0].value.args[0]
            if not isinstance(node,ast.Constant) or sha256(node.value.encode()).hexdigest()!=SPEECH_SOURCE:
                raise ValueError("Unrecognized WC/FH speech normalizer")
            isolated={}
            exec(compile(node.value,"<pinned-wc-fh-speech>","exec"),isolated)
            return isolated["prepare_tts"]
    raise ValueError("WC/FH speech normalizer unavailable")


def select_rows(doc, compressed):
    m=doc["metadata"]
    if sha256(compressed).hexdigest()!=m["source_sha256"]["official_schedule"]:
        raise ValueError("The media roster/schedule is not the edition's authenticated source")
    if m["production_release_enabled"] is not False:
        raise ValueError("Private shadow only")
    schedule=json.loads(gzip.decompress(compressed))
    gw=m["gameweek"]
    if schedule["period"]["season"].replace("–","-")!=m["season"]:
        raise ValueError("Wrong roster season")
    clubs={t["id"]:t["name"] for t in schedule["bootstrap"]["teams"]}
    codes={t["id"]:t["short_name"] for t in schedule["bootstrap"]["teams"]}
    actual={f["id"]:f for f in schedule["fixtures"] if f["event"]==gw and f["kickoff_time"] is not None}
    sides={}
    for r in doc["tables"]["team_fixture"]:
        if r["gameweek"]!=gw:
            continue
        key=(r["fixture_id"],r["venue"])
        if key in sides: raise ValueError("Duplicate Master fixture side")
        sides[key]=r
    if not actual or set(sides)!={(fid,v) for fid in actual for v in ("H","A")}:
        raise ValueError("Incomplete Master fixture sides")
    rows=[]
    for fid,f in actual.items():
        h,a=sides[fid,"H"],sides[fid,"A"]
        if ((h["team_id"],a["team_id"])!=(f["team_h"],f["team_a"])
                or (h["opponent_id"],a["opponent_id"])!=(a["team_id"],h["team_id"])
                or any(instant(r["kickoff_utc"])!=instant(f["kickoff_time"]) for r in (h,a))):
            raise ValueError("Master fixture does not match dated schedule")
        rows.append(dict(fixture_id=fid,kickoff=h["kickoff_utc"],home=clubs[h["team_id"]],away=clubs[a["team_id"]],
                         home_code=codes[h["team_id"]],away_code=codes[a["team_id"]],
                         home_xg=h["projected_goals"],away_xg=a["projected_goals"],
                         home_cs=h["clean_sheet_probability"],away_cs=a["clean_sheet_probability"]))
    return sorted(rows,key=lambda r:(instant(r["kickoff"]),r["fixture_id"]))


def episode_contract(root, doc, key, rows):
    profile_path=Path(root)/"configs/voice_narration.yaml"
    profile=load_profile(profile_path,"fixture_heatmap")
    m=doc["metadata"]; scene_specs=[]
    prepare=original_speech(root)
    for i,r in enumerate(rows):
        # Spell out the unit, not initials. Numeric strings reflect display rounding.
        draft=f"{r['home_code']}, {r['home_xg']:.2f} projected goals. {r['away_code']}, {r['away_xg']:.2f}."
        teams=[dict(name=r[side],short_name=r[side+"_code"]) for side in ("home","away")]
        spoken=prepare(draft,{"teams":teams})
        if not spoken["validation_passed"]:
            raise ValueError("Unresolved narration terms")
        text=spoken["tts_cleaned_narration"]
        scene_specs.append(dict(fixture_id=r["fixture_id"],start_frame=240*i,end_frame_exclusive=240*(i+1),
            planned_start_sample=288000*i,planned_end_sample_exclusive=288000*(i+1),
            text=text,text_sha256=sha256(text.encode()).hexdigest()))
    return dict(scope="private_research_replay",snapshot=m["snapshot_id"],master_sha256=key,
        speech_source_sha256=SPEECH_SOURCE,profile=profile,profile_config_sha256=digest(profile_path),word_timing_status="not_measured_without_audio",
        sample_rate=48000,fps=40,scenes=scene_specs)


def render_master(root,folder,expected,roster,output,fonts):
    root,output=Path(root),Path(output)
    doc=read(folder,expected_sha256=expected)
    rows=select_rows(doc,Path(roster).read_bytes())
    m=doc["metadata"]
    basic=dict(start_gameweek=m["gameweek"],season=m["season"],archive_sha256=m["source_sha256"]["official_schedule"],
               model_id=m["selected_math"]["version"])
    spec=episode_contract(root,doc,expected,rows)
    result=_render_rows(root,expected,output,fonts,basic,rows)
    script=canonical(spec); (output/"narration_plan.json").write_bytes(script)
    result.update(scope="private_master_visual",snapshot_id=m["snapshot_id"],plan_sha256=sha256(script).hexdigest(),
        voice_status="script_ready_audio_not_generated",narration_profile=spec["profile"])
    (output/"master_media_receipt.json").write_bytes(canonical(result))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("root","bundle","expected","roster","output","regular-font","bold-font"):
        p.add_argument("--"+n,required=True)
    a=p.parse_args()
    print(json.dumps(render_master(a.root,a.bundle,a.expected,a.roster,a.output,(a.regular_font,a.bold_font)),indent=2))
