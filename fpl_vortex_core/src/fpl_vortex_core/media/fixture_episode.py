"""Offline visual episode from one frozen edition. No publisher or voice substitution."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from ..benchmark.fdr_cycle import read_frozen, _groups
from ..ingestion.point_in_time import instant

W,H,FPS=3840,2160,40


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def scenes(ledger, key):
    report=read_frozen(key,Path(ledger))
    sha=report["archive_sha256"]
    if len(sha)!=64 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("Bad source digest")
    source=Path(ledger)/"sources"/(sha+".json.gz")
    if source.is_symlink() or digest(source)!=sha or report["production_release_enabled"] is not False:
        raise ValueError("Unverified source or non-shadow edition")
    archive=json.loads(gzip.decompress(source.read_bytes()))
    gw=report["start_gameweek"]
    if archive["period"]["season"]!=report["season"] or archive["next_gameweek"]!=gw:
        raise ValueError("Inconsistent season/gameweek")
    fixtures={r["id"]:r for r in archive["fixtures"] if r["event"]==gw and r["kickoff_time"] is not None}
    clubs={t["id"]:t["name"] for t in archive["bootstrap"]["teams"]}
    seq=[]
    for (g,fid),sides in _groups(report).items():
        if g!=gw:
            continue
        h,a=sides["H"],sides["A"]
        f=fixtures[fid]
        if ((h["team_id"],a["team_id"])!=(f["team_h"],f["team_a"])
                or instant(h["kickoff_utc"])!=instant(f["kickoff_time"])):
            raise ValueError("Outlook does not match official fixture")
        seq.append(dict(fixture_id=fid,kickoff=h["kickoff_utc"],home=clubs[h["team_id"]],
                        away=clubs[a["team_id"]],home_xg=h["projected_goals"],away_xg=a["projected_goals"],
                        home_cs=h["cs_probability"],away_cs=a["cs_probability"]))
    if not seq or {x["fixture_id"] for x in seq}!=set(fixtures):
        raise ValueError("Incomplete scheduled fixture coverage")
    return report,sorted(seq,key=lambda r:(instant(r["kickoff"]),r["fixture_id"]))


def plate(root, dest, report, rows, idx, fonts):
    from PIL import Image, ImageDraw, ImageFont
    tokens=json.loads((root/"design_system/design_tokens.json").read_text())
    c=tokens["colors"]; size=tokens["typography"]["video_4k_px"]
    sx=tokens["typography"]["safe_zone_4k_px"]["horizontal"]
    sy=tokens["typography"]["safe_zone_4k_px"]["vertical"]
    im=Image.new("RGB",(W,H),c["canvas"]); d=ImageDraw.Draw(im); boxes=[]
    def text(x,y,value,font,px,color="text",limit=None):
        face=ImageFont.truetype(str(fonts[font]),px)
        box=d.textbbox((x,y),value,font=face,anchor="lt")
        if (box[0]<sx or box[1]<sy or box[2]>(limit or W-sx) or box[3]>H-sy
            or any(box[0]<b[2] and b[0]<box[2] and box[1]<b[3] and b[1]<box[3] for b in boxes)):
            raise ValueError("Overlapping/out-of-bounds artwork: "+value)
        boxes.append(box);d.text((x,y),value,font=face,anchor="lt",fill=c[color])
    with Image.open(root/"assets/logo.png") as logo:
        rgba=logo.convert("RGBA"); im.paste(rgba,(sx,sy),rgba)
        boxes.append((sx,sy,sx+rgba.width,sy+rgba.height))
    text(sx+500,sy+14,f"FPL VORTEX    /    FIXTURE INTELLIGENCE",1,size["card_header"],"brand_gold")
    r=rows[idx]; gw=report["start_gameweek"]
    text(sx,280,f"GW{gw}   /   {r['home']}  vs  {r['away']}",1,size["title"])
    text(sx,435,f"{instant(r['kickoff']).strftime('%d %b %Y   /   %H:%M UTC')}      •      Fixture {idx+1} of {len(rows)}",0,size["card_header"],"muted")
    d.line((sx,575,W-sx,575),fill=c["brand_cyan"],width=4)
    text(sx,675,"Projected goals",1,size["section"])
    text(sx,1220,"Chance of keeping a clean sheet",1,size["section"])
    cap=max(1, math.ceil(max(x[k] for x in rows for k in ("home_xg","away_xg"))))
    bars=[];barleft=1050;maxwidth=1980
    for y,club,k,scale in [(845,"home","home_xg",cap),(1015,"away","away_xg",cap),(1395,"home","home_cs",1),(1565,"away","away_cs",1)]:
        val=r[k]; color="brand_green" if club=="home" else "brand_cyan"
        text(sx,y,r[club],1,size["card_header"],limit=barleft-45)
        text(3145,y,(f"{val:.0%}" if scale==1 and k.endswith("cs") else f"{val:.2f}"),1,size["section"],color)
        d.rounded_rectangle((barleft,y+10,barleft+maxwidth,y+58),radius=12,fill=c["surface"])
        bars.append((barleft,y+10,round(maxwidth*val/scale),48,c[color]))
    text(sx,1860,f"Goals scale: 0–{cap}   •   Clean-sheet scale: 0–100%",0,size["table_cell"],"muted")
    text(sx,1995,"PRIVATE MODEL REPLAY   /   Research estimates, not results or betting odds.",1,size["caption"],"brand_gold")
    im.save(dest)
    return bars,boxes


def run(args, cwd=None):
    return subprocess.run(args,cwd=cwd,check=True,capture_output=True,text=True).stdout


def verify_motion(video, scenes_count, colors):
    """Sample encoded pixels inside the home bar in the first and held frame of every scene."""
    sample = "select='eq(mod(n,240),0)+eq(mod(n,240),80)',crop=4:4:1054:866,scale=1:1"
    out = subprocess.run(["ffmpeg","-v","error","-threads","2","-i",str(video),"-filter_threads","1",
        "-vf",sample,"-fps_mode","vfr","-pix_fmt","rgb24","-f","rawvideo","-"],
        check=True,capture_output=True).stdout
    if len(out) != scenes_count * 6:
        raise ValueError("Missing scene animation samples")
    def rgb(value):
        return bytes.fromhex(value.lstrip("#"))
    for index in range(scenes_count):
        rest, filled = out[index*6:index*6+3],out[index*6+3:index*6+6]
        for color, decoded in ((colors["surface"],rest),(colors["brand_green"],filled)):
            if max(abs(a-b) for a,b in zip(rgb(color),decoded,strict=True))>28:
                raise ValueError("Decoded probability/goal bars did not animate as specified")
    return scenes_count * 2


def render(root,ledger,key,dest,fonts):
    root,ledger,dest=map(Path,(root,ledger,dest))
    report, rows = scenes(ledger, key)
    return _render_rows(root, key, dest, fonts, report, rows)


def _render_rows(root, key, dest, fonts, report, rows):
    seconds=6
    dest.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(dir=dest) as tmp:
        work=Path(tmp).resolve()
        parts=[];total_bounds=0
        for idx,row in enumerate(rows):
            base=f"scene{idx:02}";png=work/(base+".png");out=base+".mp4"
            bars,bounds=plate(root,png,report,rows,idx,fonts);total_bounds+=len(bounds)
            # Native full-frame plates; four quantized, monotonic data-driven bars
            # illuminate in 12 increments over the first 1.5 seconds of each scene.
            filters=[]
            for x,y,width,height,color in bars:
                for j in range(12):
                    start=round(width*j/12); stop=round(width*(j+1)/12)
                    if stop>start:
                        filters.append(f"drawbox=x={x+start}:y={y}:w={stop-start}:h={height}:color=0x{color[1:]}:t=fill:enable='gte(t,{(j+1)/8})'")
            run(["ffmpeg","-hide_banner","-loglevel","error","-loop","1","-framerate","40","-i",png.name,
                 "-filter_threads","2","-vf",",".join(filters),"-frames:v",str(FPS*seconds),"-threads","3",
                 "-c:v","libx264","-preset","ultrafast","-crf","19","-pix_fmt","yuv420p",out],work)
            parts.append("file '"+out+"'")
        (work/"parts.txt").write_text("\n".join(parts)+"\n")
        video=(dest/"episode.mp4").resolve()
        run(["ffmpeg","-hide_banner","-loglevel","error","-f","concat","-safe","1","-i","parts.txt","-c","copy","-movflags","+faststart",str(video)],work)
    # Decode the entire media and verify frame-by-frame presentation timestamps, not just the header.
    probed=json.loads(run(["ffprobe","-v","error","-select_streams","v:0","-show_frames","-show_streams",
        "-show_entries","stream=width,height,r_frame_rate,time_base:frame=best_effort_timestamp","-of","json",str(video)]))
    st=probed["streams"][0];frames=[int(f["best_effort_timestamp"]) for f in probed["frames"]]
    from fractions import Fraction
    if ((st["width"],st["height"],st["r_frame_rate"])!=(W,H,"40/1") or len(frames)!=len(rows)*seconds*FPS
        or any(Fraction(t)*Fraction(st["time_base"])!=Fraction(i,FPS) for i,t in enumerate(frames))):
        raise ValueError("Native frame geometry, count or cadence failed")
    motion_samples=verify_motion(video,len(rows),json.loads((root/"design_system/design_tokens.json").read_text())["colors"])
    receipt=dict(checked_motion_samples=motion_samples,scope="private_visual_only",production_release_enabled=False,forecast_sha256=key,
        source_sha256=report["archive_sha256"],model=report["model_id"],season=report["season"],gameweek=report["start_gameweek"],
        scene_count=len(rows),seconds=len(rows)*seconds,decoded_frames=len(frames),width=W,height=H,fps=FPS,
        checked_bounds=total_bounds,video_sha256=digest(video),voice_status="not_rendered_no_substitute",
        design_sha256=digest(root/"design_system/design_tokens.json"),logo_sha256=digest(root/"assets/logo.png"),
        typography_sha256=[digest(f) for f in fonts],fixtures=[r["fixture_id"] for r in rows])
    (dest/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("root","ledger","forecast","output","regular-font","bold-font"):
        p.add_argument("--"+name,required=True)
    a=p.parse_args()
    print(json.dumps(render(a.root,a.ledger,a.forecast,a.output,(a.regular_font,a.bold_font)),indent=2))
