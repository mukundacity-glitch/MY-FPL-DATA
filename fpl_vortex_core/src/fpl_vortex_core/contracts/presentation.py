"""Saved presentation settings, with no media generation or publication."""
from hashlib import sha256
import json
from pathlib import Path
import re

from .shared_bundle import shared_manifest

HEX=re.compile(r"^#[0-9a-fA-F]{6}$")
PX_ORDER=("title","section","card_header","table_cell","caption")
FONT_ROLES=("display","body","numeric")
VOICE_KEYS=("provider","engine","voice","profiles","animated_visual_types","natural_pause_visual_types",
            "pause_processing","audio","requests","alignment")


def _canonical(doc):
    return json.dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def assemble(root):
    """Return a digested, read-only bundle from the existing shared sources."""
    root=Path(root).resolve()
    components=shared_manifest(root)["components"]
    chosen={name:components[name] for name in ("design_tokens","voice_profile")}

    def load(name):
        receipt=chosen[name]
        raw=(root/receipt["path"]).read_bytes()
        if sha256(raw).hexdigest()!=receipt["sha256"]:
            raise ValueError(f"Presentation source changed while opening: {name}")
        return json.loads(raw)

    design,voice=load("design_tokens"),load("voice_profile")
    tiers=design["heatmap"]
    if (any(type(r["tier"]) is not int for r in tiers) or [r["tier"] for r in tiers]!=list(range(1,6))
            or any(not HEX.fullmatch(r[k]) for r in tiers for k in ("bg","fg"))
            or any(not HEX.fullmatch(color) for color in design["colors"].values())):
        raise ValueError("Invalid saved FDR or brand colors")
    typography=design["typography"]
    px=typography["video_4k_px"]
    sizes=[px[k] for k in PX_ORDER]
    if (set(px)!=set(PX_ORDER) or any(type(v) is not int or v<=0 for v in sizes)
            or any(a<=b for a,b in zip(sizes,sizes[1:]))
            or any(not isinstance(typography[k],str) or not typography[k].strip() for k in FONT_ROLES)):
        raise ValueError("Missing or ill-ordered saved heading sizes/fonts")
    if (not voice["voice"] or not voice["engine"] or set(voice["profiles"])!={"default","animated"}
            or any(not re.fullmatch(r"[+-][0-9]+(?:%|Hz)",p[k])
                   for p in voice["profiles"].values() for k in ("rate","pitch","volume"))):
        raise ValueError("Invalid saved narration profile")
    out=dict(schema_version="vortex_presentation_settings_v1",source_versions=dict(design=design["version"],voice=voice["version"]),
             mode="saved_settings_only",audio_generated=False,publishing_enabled=False,
             inputs={key:item["sha256"] for key,item in chosen.items()},
             brand_colors=design["colors"],fdr_tiers=tiers,font_families={k:typography[k] for k in FONT_ROLES},
             numeric_variant=typography["numeric_variant"],video_4k_px=px,
             safe_zone_4k_px=typography["safe_zone_4k_px"],
             narration={key:voice[key] for key in VOICE_KEYS})
    out["settings_sha256"]=sha256(_canonical(out)).hexdigest()
    return out


if __name__=="__main__":
    print(json.dumps(assemble(Path.cwd()),indent=2,ensure_ascii=False))
