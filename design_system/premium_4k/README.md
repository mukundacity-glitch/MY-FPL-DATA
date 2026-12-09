# FPL VORTEX · Master Design v2 — Premium

**Active profile for new, native landscape FPL VORTEX graphics.** Consumers opt in to this version via `tokens.json`, `theme.css` and `preflight.py`. It overrides the legacy proposed visual tokens for this profile only. Existing 8K boards, vertical Shorts, unrelated projects and scheduled publishing are not changed by this package. Use it on future migrations deliberately. The submitted 2048×1152 screenshot is a data reference, not a layout or final image: it uses two rows, placeholder faces and earlier formatting.

## 1. Brief and priorities

Build like a sports-broadcast designer for FPL managers watching on phones. The brief supplies **what** (season, GW, slide type, message/action, source snapshot, applicable assets, ordering and output list); this guide supplies **how**. Ask once, up to three questions, if required details are absent. “Just go” permits sensible defaults documented under ASSUMPTIONS; it does not permit inventing data or substituting faces. Resolve conflicts in this order: data accuracy → legibility → brand elements → colour meaning → premium finish → style. Note any exception in the DATA NOTE.

Default FINAL: true data, supplied real player photos/crests, no placeholders. Explicit SAMPLE: made-up data and club-colour monograms may be used, mark SAMPLE in DATA NOTE, never publish. Keep drafts with UNVERIFIED data separate from verified ones. One slide, one message, one action (FULL DATA has none); message, verdict, action and key numbers must read in two seconds at 640×360. Cut content, not type size.

## 2. Output and rendering

- Slides: native **3840×2160**, 16:9, full-bleed PNG, sRGB. No bars or borders around the frame, watermark, stretching, skew, lossy or blurred output. Filename `FPLV_GW{GW}_{TYPE}_{NN}.png`.
- Thumbnails: **1280×720 JPG**, sRGB, strictly under 2,000,000 bytes; 320×180 reading check. One bright face (~45% of frame), club rim/glow and thin white outline; 3–4 words at 180px+ in yellow or white with a 10px black outline; one verdict-coloured SVG arrow or circle, small logo top-left, gold GW badge top-right, no other small text. Clear bottom-right 220×90 for timestamp. No footer.
- Build HTML/CSS/SVG using live text, vector shapes and icons. Only supplied photos/crests (and the supplied logo if PNG) may be raster. Use CSS shadows and glows. Headless Chromium, DPR 1, force sRGB. Embed the bundled, licensed fonts as base64; never rely on an online or system font install. If you cannot render in code, say so before starting. No generated digits, faces, text, logos or crests.
- Deliver only requested graphics plus their self-contained HTML and DATA NOTE (10 lines max): VERIFIED / UNVERIFIED / ASSUMPTIONS / RULES BROKEN / SAMPLE when used. Revisions change only what was requested; rerun QA and report changes.

## 3. Frame and typography

- 160px safe inset on all sides (backgrounds/glows may bleed). 12 columns, 40px gutters, 8px spacing unit. Cards 32px radius, 40px pad, 4px border, 48px gaps. Header y160–300; title y300–540; subtitle y550–640; content y680–1690; action y1710–1830; disclaimer y1845–1895; footer y1905–2000. These zones are approximate; hero cutouts may bleed into darkened title/content areas without hiding text or crossing the frame inset. If a 1300px visible hero does not fit with optional zones, remove them or split content; never shrink type or silently waive the hero rule.
- Same header/footer and grid across a series. Supplied logo (crest + wordmark) as-is, top-left with ink starting y160 and 120px+ tall. If logo unavailable, use explicitly authorised fallback: Bebas Neue “FPL” gold and “VORTEX” cyan, about 170px. Gameweek badge top-right: gold, navy “GAMEWEEK {GW}”, 72px bold, 130px tall, 24px corners. Series tag only if brief includes it, below logo and 48px+.
- Navy gradient #070D1F → #0B1B3A; at most two soft radial glows, each ≤10%, in message colour (behind hero and optionally title). Footer (not thumbnails) has 3px white 12% hairline, actual SVG YouTube/X icons and `@FPLVORTEX` / `@FPLVORTEXM`; right label `UPDATED: DD/MM/YYYY · SEASON` cyan. All footer text ≥48px without wrapping.
- Centre title and subtitle; left-align component labels and right-align tabular digits. Title white + message-colour accent, 220px minimum, one line ≤28 characters. Subtitle 80px, one line ≤60. Names 110px+ (FPL web name or surname), wrap up to two lines before cutting content; pitch names ≥72px. Key numbers ≥130px, verdict/action ≥90px, label/header ≥56px, chips/footer ≥48px; FULL DATA body ≥56px. Nothing under 48px. Weight ≥600 under 80px, except integral supplied graphics. No italics or serif. Bebas Neue or Barlow Condensed for display; Inter or Barlow for labels. Fallback Barlow Condensed → Oswald → Arial Narrow.
- Uppercase deliberately (not CSS transform): preserve xPTS, xMINS, xG and £15.8m. Every figure has a label/unit. Ownership 1dp %, trend signed 1dp %, transfers +129K / -141K / +1.2M, prices £0.0m, xPts 1dp with horizon, dates DD/MM/YYYY, GKP/DEF/MID/FWD and official 3-letter club IDs. Arrows/icons are SVG, never emoji or font glyphs.

## 4. Colour and finish

- AVOID/SELL #EF4444 white, WATCH #FACC15 black, BUY/APPROVED #22C55E black, HOLD #94A3B8 black. Trends use signed values plus green up SVG, red down SVG or grey dash. HIGH #22D3EE, MED #F5C542, LOW #F87171 with dark navy. Use red for avoid/sell, green buy, yellow watch, cyan info/trends, gold captain/chips; one message colour for title accent/glow/card borders. Action bar uses verb colour (BUY green, AVOID/SELL red, WATCH yellow, HOLD grey, otherwise gold with navy). No colour-only meaning.
- FDR exact 1–5 palette and text pairs in the tokens; rounded squares with official opponent, H/A, visible number, all 56px+ bold. Order chronologically. Blank GW dark outlined tile marked BLANK; double GW one tile split with both opponents, venues and ratings. Fixture ticker is limited to next five GWs; a layout calling for five fixtures must state its date-based horizon separately.
- Projection heat: lower bound inclusive; projected goals/team xG per match bins 0 / 0.5 / 1.0 / 1.5 / 2.0; xPts per GW via total divided by the actual count of GWs, bins 0 / 2 / 3.5 / 5 / 6.5. Both progress red → orange → yellow → lime → green, exact hex in tokens. Heat only on numbers/bars and always with labelled legend ≥48px, never badges. When coloured numbers cannot meet contrast, colour a bar and keep the number white. Otherwise numbers remain white.
- Measure 7:1 minimum vs actual background, including gradients/overlays. Only designated exceptions: white on #EF4444 at 90px+ bold; white on #FF005A/#257D5A in 56px+ bold FDR tiles; red on navy at 180px+ (scope to actual navy and confirm ≥4.5:1). Small red text #FCA5A5; small grey text #CBD5E1. #94A3B8 is for non-text accents or the HOLD background, not ordinary type. Use at least a 70% dark overlay over busy imagery. Do not round measured contrast up.
- Card finish: white 8% → navy 50% vertical gradient, inset 3px white 14%, black 55% shadow 0 50px 110px, 90px message glow 14%, top club radial glow ≤28% behind cutout. Badge/GW: 3–4px white 30–40% top highlight, 50–60px own-colour 55% glow, small shadow. Hero and title: 0 10px 50px black 50%, optional message glow 90px at 45% on accent. Action: exact flat fill, inset highlight, same-colour 80px glow 35%. Swap band: dark, green 7% fade and 4px hairline, glowing arrow. Footer 3px hairline. One bright hero against calm layers. No text gradients, bevels/chrome, glass blurring type, grids, lens flare, particles, noise, textures or mixed-colour glows per element.

## 5. Asset pack

Use only owner-supplied photos and crests; stop and name missing files before building FINAL. `SURNAME_CLUB3.png` transparent bust cutout, 500px+ source (1000px+ hero); `CLUB3.png` (transparent 256px+ square) or `CLUB3.svg`; `FPLV_logo.png` or `.svg` (transparent, as-is). The text-only logo fallback above is the only logo exception. A screenshot is not an asset pack. Do not upscale photos under 500px; photos must also be sharp enough at actual rendered size. Use consistent assets across a series. Lift or replace dark cutouts, keep head fully visible; face is brightest, with soft club-colour one-sided 6–10px rim at 40–60% opacity and lower 70%+ fade behind text. Visible player heights for 1/2/3/4/5 cards: 1300/640/640/560/480px. Crest 96px+ on card, 72px+ in row; round face ≥120px in rows, ≥140px on pitch. No sourcing, AI redraw or club substitutes in FINAL.

## 6. Components and recipes

- Card order: cutout, name, crest + POS | TEAM, key value/label, one-word verdict, one six-word-max evidence-based reason, then optional chips and swap. Three chips maximum (48px label / 56px value); on five cards one xPts chip or none, reason may use two lines. Swap uses SVG arrow, alternative name ≥80px and xPts ≥100px; unique, same position unless specified, higher xPts on same horizon.
- Rows: gold rank ≥130px, face, player/team/pos/price, right-aligned values and impact; ≥170px height with 4% white zebra. No repeated columns. Action bar full width, exactly one, ≤6 words at ≥90px; optional 12-word insight at ≥56px above. Disclaimer single line ≤70 characters, 48px grey directly above footer. Legend chips only if all shown colours are used.
- Cards run in one row. Six or more players → split slides or use 5-row table(s), not a second row of cards. Use only these components for custom briefs.

| Template | Rules |
|---|---|
| A Avoid/Traps | Red. 3–5 cards, official ownership ≥5%, threshold in subtitle; highest ownership first. Face, crest, POS, owned %, AVOID/WATCH, reason and swap. Title count equals cards. Optional brief-supplied green APPROVED exception separately labelled THE EXCEPTION; omit and note if it does not fit. |
| B Targets/Buy | Green. 3–5 cards; face, name, badge, POS, price, ownership, BUY, reason, next-five FDR. |
| C Movers/Rank Matrix | Cyan. Five rows max; rank, player details, ownership, signed trend, net transfers, impact. SORT BY from brief and name pick in action. |
| D Captain | Gold. One ≥1300px hero and two backup cards; xPts, ownership, next opponent tile and reason. |
| E Differentials | Cyan. 3–5 cards strictly below 10% owned; ownership, xPts, next-three FDR, WATCH/BUY. |
| F Fixture Ticker | Cyan. At most five teams × next five gameweeks; sort best to worst run; label best/worst. |
| G Price Changes | Up to four risers and four fallers in two columns: price, ±£0.1m change, ownership, SVG arrow. |
| H Team News | Five max; OUT red, DOUBTFUL yellow with chance % when given; one official news line. |
| I My Team/Transfer Plan | Pitch XI + bench, up to three OUT → IN pairs, C/V, bank £m and points hit; faces ≥140px, names ≥72px. |
| J Chip Strategy | Five GWs max; exact FPL chip names, highlight recommended GW. |
| K Recap | Top five scorers, points/bonus/ownership, one headline stat. |
| L Full Data | Companion, 14 rows max in two blocks of seven, 56px+ body, secondary metrics allowed, no action. |
| M Custom | Reuse listed components and cite which; preserve hierarchy. |

## 7. Data and QA

1. Data priority: brief first, then official FPL bootstrap/fixtures for verifiable facts. Model xPts, xMins, Model EO, trend %, impact, verdicts and alternatives only from brief or its attachments; never recompute or guess. Official ownership isn't Model EO (support index, not observed ownership). Read screenshot numbers twice and record uncertain digits; screenshots are data only. Lock one source snapshot per GW across all slides (price, ownership, team/position identical).
2. Verify current GW, ownership, price, team, position, fixtures/FDR and net transfers. Record UNVERIFIED rather than inventing numbers, news, injuries or quotes. Data QA: title count, signed arrows, FDR number-to-colour, same-position/higher-xPts swaps, requested sort, and unique players/swaps. Keep diagnostics (confidence, route flags, 10W/30W, internal scores) to FULL DATA.
3. Before delivery, run browser preflight for dimensions, fonts, bounds, overlaps, colour and header/footer geometry; check exact template limits, provenance, labels and units, data lock, overlays and licensed real assets. Visually inspect the rendered file and 640×360 slide or 320×180 thumbnail, especially hero/verdict/numbers/action. A code check alone is not certification of data or visual quality. If there are no supplied photos/crests for a player slide, FINAL remains blocked.
4. No dashboard density, tiny type, unlabelled colours, arbitrary fonts/styles, AI assets, placeholders, stretched faces, black bars or generic stock effects. Match grid, header/footer, card style and finishes across the series for clean cross-fades.

See [renderer instructions](USAGE.md) for embedded fonts, the inventory check and local proof. No external publishing is performed here.
