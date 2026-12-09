# Build and verify a slide

This folder is a reusable native-rendering profile, not a publishing workflow. It does not compute FPL metrics or auto-convert existing templates. Pick the applicable A–M recipe in the [master guide](README.md), use the classes in `theme.css` and a per-slide HTML layout. Fonts travel with the profile; the renderer embeds verified full TTF bytes in the output HTML. No OS font installation or network call at render time. See [exact source and hashes](fonts.json); each family includes its SIL Open Font License. Arial Narrow is a system fallback only, not redistributed. Missing embedded fonts fail preflight.

Use an offline-capable Python environment with Pillow and Playwright plus installed headless Chromium (or point to an existing compatible build with `--chromium`). When rendering outside that environment, install the official Playwright Chromium build as described in [Playwright browser setup](https://playwright.dev/python/docs/browsers). Use the renderer on trusted, local template source only.

1. Include one `<!-- VORTEX_STYLE -->` marker in the HTML document head, a single `.vx-canvas` frame, and the correct brand, typography, components, layout rules and safe inset for the deliverable. Set one message colour with `--vx-message:var(--vx-cyan)` (or the semantic variant). Use `.vx-fdr[data-fdr="1"]`–`5` for rated fixtures. Use `data-verdict="BUY"` etc. on badges/actions to bind exact palette pairs.
2. Annotate independent non-overlapping content groups with `data-vx-box="group name"`; put `data-vx-type="title"`, `"player_name"`, etc. on every text role. For gradient/photo contrast, measure the worst composited backdrop under each text region and record the measured opaque hex in `data-vx-bg` (opaque element backgrounds are checked directly); a single convenient sample is not enough. Only the exact labelled exceptions in the guide can use `data-vx-contrast`. Check the faint gloss remains behind, not under, its badge text. If an effect shifts a colour outside requirements, omit the effect and document it.
3. Use `<img src="{{ASSET:SURNAME_CLUB.png}}">` for supplied media; the compiler embeds the files. In the brief, identify required `players` as `[{"asset_name":"SURNAME","club":"CLB","hero":false}]` and `clubs` as a list of code strings; use empty lists for components without player/club assets. Mark only actual hero positions with `hero:true`. Template code still chooses crop, placement, downloadable logo or permitted live-vector fallback.
4. Use a real brief/snapshot. Example minimal **shape only** (fill from the real brief):

   ```json
   {
     "players": [],
     "clubs": [],
     "data_note": ["VERIFIED:", "UNVERIFIED:", "ASSUMPTIONS:", "RULES BROKEN:"]
   }
   ```

   `"mode":"sample"` is only for explicitly requested non-publishing previews and requires a `SAMPLE:` note. FINAL is default. No publisher is included.

```sh
python design_system/premium_4k/preflight.py slide.html FPLV_GW15_fixture_01.png \
  --brief brief.json --assets approved-assets --html fixture-source.html --preview phone.png
```

Add `--kind thumbnail` for 1280×720 JPEG; template uses its separate layout and timestamp exclusion. The command also emits the DATA NOTE. A successful code check does **not** replace checking real data, supplied asset rights/identity, actual face placement, colour meanings, correctly declared composite backgrounds, readable phone composition, text within the approximate zones, template density or action/word counts. Review screenshots and follow the complete guide before delivery.
