"""Build self-contained Premium v2 HTML and check a private Chromium render."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
T = json.loads((ROOT / "tokens.json").read_text())
MANIFEST = json.loads((ROOT / "fonts.json").read_text())

def embedded_style(kind):
    profile = T[kind]
    out = [f":root{{--vx-width:{profile['width']}px;--vx-height:{profile['height']}px;"]
    for key, val in T["colors"].items():
        out.append(f"--vx-{key.replace('_','-')}:{val};")
    for key in ("safe_margin", "gutter"):
        out.append(f"--vx-{key.replace('safe_', '')}:{T['slide'][key]}px;")
    for key, val in T["card"].items():
        out.append(f"--vx-card-{key}:{val}px;")
    for key, families in T["font_fallbacks"].items():
        out.append(f"--vx-{('names' if key=='names_and_numbers' else key)}:{','.join(map(json.dumps,families))},sans-serif;")
    out.append("}")
    for spec in MANIFEST["fonts"]:
        data = (ROOT / "fonts" / spec["file"]).read_bytes()
        git_sha = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if git_sha != spec["git_blob"]:
            raise ValueError(f"Font integrity check failed: {spec['file']}")
        src = base64.b64encode(data).decode("ascii")
        out.append(f"@font-face{{font-family:{json.dumps(spec['family'])};font-style:normal;"
                   f"font-weight:{spec['weight']};src:url(data:font/ttf;base64,{src}) format('truetype');}}")
    for tier, (bg, fg) in T["fdr"].items():
        out.append(f".vx-fdr[data-fdr='{tier}']{{background:{bg};color:{fg}}}")
    for v, (bg, fg) in T["verdicts"].items():
        out.append(f"[data-verdict='{v}']{{--vx-fill:var(--vx-{bg});--vx-ink:var(--vx-{fg});}}")
    return "<style>" + "\n".join(out) + "\n" + (ROOT / "theme.css").read_text() + "</style>"

def asset_inventory(root, players, clubs, mode):
    from PIL import Image
    errors = []
    if mode == "sample":
        return errors
    for p in players:
        name, club = p["asset_name"], p["club"]
        if not re.fullmatch(r"[\w-]+", name) or not re.fullmatch(r"[A-Z]{3}", club):
            raise ValueError("Bad player asset identity")
        f = root / f"{name}_{club}.png"
        minimum = T["limits"]["hero_photo_source_min_height" if p.get("hero") else "photo_source_min_height"]
        try:
            with Image.open(f) as im:
                if im.format != "PNG" or im.height < minimum or im.convert("RGBA").getchannel("A").getextrema()[0] == 255:
                    errors.append(f"{f.name}: needs transparent PNG ≥{minimum}px tall")
        except OSError:
            errors.append(f"{f.name}: missing or invalid")
    for club in sorted(set(clubs) | {p["club"] for p in players}):
        if not re.fullmatch(r"[A-Z]{3}", club):
            raise ValueError("Bad club code")
        f = root / f"{club}.png"
        svg = root / f"{club}.svg"
        if svg.is_file():
            from xml.etree import ElementTree
            try:
                if ElementTree.parse(svg).getroot().tag != "{http://www.w3.org/2000/svg}svg":
                    raise ValueError("not SVG")
                continue
            except (ElementTree.ParseError, OSError, ValueError):
                pass
        try:
            with Image.open(f) as im:
                if im.format != "PNG" or im.width != im.height or im.width < 256 or im.convert("RGBA").getchannel("A").getextrema()[0] == 255:
                    errors.append(f"{f.name}: needs transparent square PNG ≥256px")
        except OSError:
            errors.append(f"{club}.png or {club}.svg: missing or invalid crest")
    return errors

def embed_assets(source, root, brief, mode):
    """Resolve explicit owner-pack placeholders, never fetch media at render time."""
    players = {f"{p['asset_name']}_{p['club']}.png" for p in brief["players"]}
    clubs = sorted(set(brief["clubs"]) | {p["club"] for p in brief["players"]})
    allowed = players | {f"{c}.{ext}" for c in clubs for ext in ("png","svg")} | {"FPLV_logo.png","FPLV_logo.svg"}
    used = set()
    def replace(match):
        name = match[1]
        if name not in allowed or not (root / name).is_file():
            raise ValueError(f"Missing or unlisted owner asset: {name}")
        used.add(name)
        data = base64.b64encode((root / name).read_bytes()).decode("ascii")
        mime = "image/svg+xml" if name.endswith(".svg") else "image/png"
        return f"data:{mime};base64,{data}"
    if mode == "final" and re.search(r"data:image/", source, re.I):
        raise ValueError("Use explicit owner asset markers, not pre-embedded raster data")
    result = re.sub(r"\{\{ASSET:([\w.-]+)\}\}", replace, source)
    if "{{ASSET:" in result:
        raise ValueError("Bad owner asset marker")
    if mode == "final":
        missing = (players - used) | {f"{c}.png or {c}.svg" for c in clubs if not {f"{c}.png",f"{c}.svg"} & used}
        if missing:
            raise ValueError("Owner assets not placed on slide: " + ", ".join(sorted(missing)))
    return result

def contrast(a, b):
    def lum(rgb):
        linear = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in (c/255 for c in rgb)]
        return sum(c*w for c,w in zip(linear, [.2126,.7152,.0722]))
    lo, hi = sorted((lum(a), lum(b)))
    return (hi + .05) / (lo + .05)

def rgb(s):
    if re.fullmatch(r"#[0-9a-fA-F]{6}", s):
        return tuple(int(s[i:i+2], 16) for i in (1,3,5))
    m = re.fullmatch(r"rgb\((\d+),\s*(\d+),\s*(\d+)\)", s)
    if m and all(int(x)<=255 for x in m.groups()):
        return tuple(map(int,m.groups()))
    raise ValueError(f"Not an opaque sRGB colour: {s}")

def inspect(html, dest, preview=None, kind="slide", executable=None):
    from PIL import Image, ImageCms
    from playwright.sync_api import sync_playwright
    cfg = T[kind]
    w, h = cfg["width"], cfg["height"]
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=executable, args=["--force-color-profile=srgb"])
        context = browser.new_context(viewport={"width":w,"height":h}, device_scale_factor=1, offline=True)
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.set_content(html, wait_until="load")
        page.evaluate("document.fonts.ready.then(() => true)")
        out = page.evaluate("""() => {
          const rect = r => [r.left,r.top,r.right,r.bottom];
          const canvas = document.querySelector('.vx-canvas');
          const header = canvas?.querySelector('.vx-header');
          const footer = canvas?.querySelector('.vx-footer');
          const action = canvas?.querySelectorAll('.vx-action').length;
          const blocks = canvas ? [...canvas.querySelectorAll('[data-vx-box]')].map(e => ({label:e.dataset.vxBox,rect:rect(e.getBoundingClientRect())})) : [];
          const walker = canvas && document.createTreeWalker(canvas,NodeFilter.SHOW_TEXT);
          const text = [];
          if(walker) for(let n=walker.nextNode();n;n=walker.nextNode()){
            if(!n.textContent.trim()) continue;
            const e=n.parentElement, s=getComputedStyle(e);
            if(['SCRIPT','STYLE'].includes(e.tagName) || s.visibility==='hidden' || s.display==='none') continue;
            const range=document.createRange(); range.selectNodeContents(n);
            const rr=[...range.getClientRects()].map(rect);
            if(!rr.length) continue;
            const marker=e.closest('[data-vx-type]');
            const bg=e.closest('[data-vx-bg]');
            const pair=e.closest('[data-vx-contrast]');
            const selector=e.closest('[data-fdr]');
            let clip=false;
            for(let a=e; a && a!==canvas; a=a.parentElement) {
              const st=getComputedStyle(a);
              const bounds=a.getBoundingClientRect();
              clip ||= rr.some(r=>(st.overflowX==='hidden' && (r[0]<bounds.left-1||r[2]>bounds.right+1))||(st.overflowY==='hidden'&&(r[1]<bounds.top-1||r[3]>bounds.bottom+1)));
            }
            text.push({value:n.textContent.trim(),role:marker?.dataset.vxType,rr,clip,font:parseFloat(s.fontSize),
              weight:Number(s.fontWeight),style:s.fontStyle,color:s.color,background:bg?.dataset.vxBg ?? '',
              solid:s.backgroundColor,exception:pair?.dataset.vxContrast,tier:selector?.dataset.fdr,
              family:s.fontFamily, loaded:document.fonts.check(s.fontWeight+' '+s.fontSize+' '+s.fontFamily.split(',')[0],n.textContent)});
          }
          return {canvas:canvas&&rect(canvas.getBoundingClientRect()), blocks,text,
            header:header?.textContent, footer:footer?.textContent, action,
            dpr:devicePixelRatio,images:[...document.images].filter(i=>!i.complete||!i.naturalWidth).length,
            unresolved:[...document.images].some(i=>!i.getAttribute('src')?.startsWith('data:')),
            glows:canvas?.querySelectorAll('.vx-glow,.vx-glow-title').length};
        }""")
        failures = verify_inventory(out, kind)
        if failures:
            raise ValueError("\n".join(failures))
        raw = page.screenshot(type="png", animations="disabled")
        browser.close()
    with Image.open(io.BytesIO(raw)) as im:
        if im.size != (w,h):
            raise ValueError(f"Wrong screenshot dimensions {im.size}")
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        if kind == "thumbnail":
            for quality in (95, 92, 89):
                result = io.BytesIO()
                im.convert("RGB").save(result, format="JPEG", quality=quality, subsampling=0, icc_profile=icc)
                if result.tell() < cfg["size_bytes_exclusive"]:
                    dest.write_bytes(result.getvalue())
                    break
            else:
                raise ValueError("Thumbnail exceeds size limit")
        else:
            im.convert("RGB").save(dest, format="PNG", icc_profile=icc)
        if preview:
            size = tuple(T["phone"].values()) if kind == "slide" else (cfg["phone_width"],cfg["phone_height"])
            im.resize(size, Image.Resampling.LANCZOS).save(preview, format="PNG", icc_profile=icc)
    return out

def verify_inventory(out, kind):
    cfg = T[kind]
    w,h = cfg["width"],cfg["height"]
    inset = cfg.get("safe_margin",0)
    bad = []
    if out["canvas"] != [0,0,w,h] or out["dpr"] != 1:
        bad.append("Wrong native canvas or device scale")
    if out["images"] or out["unresolved"]:
        bad.append("Missing or non-embedded raster image")
    if out["glows"] is not None and out["glows"] > 2:
        bad.append("More than two background glows")
    if kind == "slide":
        if not re.search(r"GAMEWEEK (?:[1-9]|[12]\d|3[0-8])\b", out.get("header") or ""):
            bad.append("Missing gameweek badge")
        footer = out.get("footer") or ""
        if not all(h in footer for h in T["handles"].values()) or not re.search(r"UPDATED: \d{2}/\d{2}/\d{4} · \d{4}/\d{2} SEASON",footer):
            bad.append("Missing or malformed footer")
        if out.get("action") not in (0,1):
            bad.append("Multiple action bars")
    if not out["text"]:
        bad.append("No measurable canvas typography")
    def inside(r):
        return r[0]>=inset-.5 and r[1]>=inset-.5 and r[2]<=w-inset+.5 and r[3]<=h-inset+.5
    def overlaps(a,b):
        return min(a[2],b[2])-max(a[0],b[0])>1 and min(a[3],b[3])-max(a[1],b[1])>1
    for i,b in enumerate(out["blocks"]):
        if not inside(b["rect"]): bad.append(f"{b['label']}: box outside safe area")
        if kind=="thumbnail" and overlaps(b["rect"],[w-cfg["safe_timestamp_width"],h-cfg["safe_timestamp_height"],w,h]):
            bad.append(f"{b['label']}: thumbnail timestamp area is occupied")
        for other in out["blocks"][:i]:
            if overlaps(b["rect"],other["rect"]): bad.append(f"{b['label']}: box overlaps {other['label']}")
    sizes = T["font_sizes_min"]
    for i,x in enumerate(out["text"]):
        label = x["value"][:60]
        if x["role"] in ("title","subtitle","disclaimer") and len(x["rr"])>1:
            bad.append(f"{label}: role must remain on one line")
        if x["role"] is not None and x["role"] not in sizes:
            bad.append(f"{label}: unknown typography role")
        if x["font"] < sizes.get(x["role"],sizes["generic"]) or (x["font"] <80 and x["weight"]<600) or x["style"]!="normal":
            bad.append(f"{label}: typography floor/style")
        if not x["loaded"] or not any(f["family"] == x["family"].split(",")[0].strip(' "\'') for f in MANIFEST["fonts"]):
            bad.append(f"{label}: unapproved or unloaded font")
        if x["clip"] or not all(inside(r) for r in x["rr"]):
            bad.append(f"{label}: clipped or outside safe area")
        if kind=="thumbnail" and any(overlaps(r,[w-cfg["safe_timestamp_width"],h-cfg["safe_timestamp_height"],w,h]) for r in x["rr"]):
            bad.append(f"{label}: thumbnail text in timestamp area")
        for other in out["text"][:i]:
            if any(overlaps(a,b) for a in x["rr"] for b in other["rr"]):
                bad.append(f"{label}: text overlaps {other['value'][:40]}")
        try:
            fg = rgb(x["color"])
            bg = rgb(x["solid"] if x["solid"].startswith("rgb(") else x["background"])
            ratio = contrast(fg,bg)
            ok = ratio >= T["contrast"]["normal_min"]
            e = x["exception"]
            ok |= (e == "verdict_white_red" and x["role"] in ("verdict","action") and x["font"]>=90
                   and x["weight"]>=700 and (fg,bg)==(rgb("#FFFFFF"),rgb("#EF4444")))
            ok |= (e == "fdr_white_1_or_4" and x["role"]=="fdr_tile" and x["tier"] in ("1","4")
                   and x["font"]>=56 and x["weight"]>=700 and (bg,fg)==tuple(map(rgb,T["fdr"][x["tier"]])))
            ok |= (e == "red_on_navy" and x["font"]>=180 and fg==rgb("#EF4444")
                   and bg in (rgb("#070D1F"),rgb("#0B1B3A")) and ratio>=4.5)
            if not ok: bad.append(f"{label}: contrast {ratio:.2f}:1")
        except ValueError:
            bad.append(f"{label}: no measurable opaque contrast backdrop")
    return bad

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("template",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("--kind",choices=["slide","thumbnail"],default="slide")
    cli.add_argument("--html",type=Path,required=True)
    cli.add_argument("--preview",type=Path)
    cli.add_argument("--chromium")
    cli.add_argument("--assets",type=Path)
    cli.add_argument("--brief",type=Path,required=True)
    args = cli.parse_args()
    brief = json.loads(args.brief.read_text())
    mode = brief.get("mode","final")
    if mode not in ("final","sample"):
        cli.error("mode must be final or sample")
    if "players" not in brief or "clubs" not in brief:
        cli.error("list required players and clubs explicitly, even if empty")
    note = brief.get("data_note",[])
    if not isinstance(note,list) or not all(isinstance(s,str) and "\n" not in s for s in note) or len(note)>10:
        cli.error("DATA NOTE needs at most ten single lines")
    tags = ["VERIFIED:", "UNVERIFIED:", "ASSUMPTIONS:", "RULES BROKEN:"]
    if not all(any(l.startswith(k) for l in note) for k in tags):
        cli.error("missing required DATA NOTE labels")
    if mode=="sample" and not any(s.startswith("SAMPLE:") for s in note):
        cli.error("SAMPLE requires a DATA NOTE label")
    if mode=="final" and any(s.startswith("SAMPLE:") for s in note):
        cli.error("SAMPLE cannot be rendered as FINAL")
    required = asset_inventory(args.assets or Path("."), brief["players"], brief["clubs"],mode)
    if required:
        cli.error("; ".join(required))
    if args.kind=="slide" and not re.fullmatch(r"FPLV_GW(?:[1-9]|[12][0-9]|3[0-8])_[A-Za-z0-9_-]+_[0-9]{2}\.png",args.output.name):
        cli.error("slide output must use FPLV_GW{GW}_{TYPE}_{NN}.png")
    if args.kind=="thumbnail" and args.output.suffix.lower() not in (".jpg",".jpeg"):
        cli.error("thumbnail output must be JPEG")
    source = args.template.read_text()
    if source.count("<!-- VORTEX_STYLE -->") != 1:
        cli.error("template must have exactly one VORTEX_STYLE marker")
    source = embed_assets(source, args.assets or Path("."), brief, mode)
    html = source.replace("<!-- VORTEX_STYLE -->",embedded_style(args.kind))
    out = inspect(html,args.output,args.preview,args.kind,args.chromium)
    args.html.write_text(html)
    args.output.with_suffix(".data-note.txt").write_text("\n".join(note) + "\n")
    print(f"Checked {len(out['text'])} rendered text runs; {args.output.name}; mode={mode}; visual and data review still required.")

if __name__ == "__main__":
    main()
