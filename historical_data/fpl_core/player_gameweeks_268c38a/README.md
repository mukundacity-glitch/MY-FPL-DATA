# Frozen FPL-Core player gameweek archive

A private MY-FPL-DATA archival snapshot independent of the original URL.
It retains 39,279 rows across 52 published weeks:
2025–26 GW1–38 and 2026–27 GW1–14. No commercial-site scraping, extra
provider charges, or executable upstream code.

Source: [FPL-Core-Insights data](https://github.com/olbauday/FPL-Core-Insights#using-the-data),
pinned tree `268c38a3bf71f12c6fd8bc617e6a5f32ed0f91d2`. The manifest lists original and derived Git blob IDs.
All 52 source blobs were matched byte for byte to that tree before parsing.
Both seasons, gameweeks, numeric ranges, nulls and per-week unique player IDs were checked.
The preserved numeric arrays follow the `columns` array printed in each file.
Player IDs are season-local; do not reuse an ID across seasons without verified mapping.

These are **observed end-of-gameweek rows as published**, not forecast inputs
with proven pre-deadline availability. Do not infer EO or reuse official
`ep_next` as VORTEX xPts. A missing value stays null; only an observed zero is zero.
No current prices, URLs, permissions, credential data, FotMob model code or
FotMob bulk dataset were copied. Keep this research archive separate from
the admitted production inputs.

## Mathematics and use

- **xMins:** use older settled starts and minutes to fit or test playing-time
  estimates, validate on later weeks, and handle blank and double gameweeks
  by fixture. Do not train on an upcoming week's observed minutes.
- **xPts:** use a minutes distribution and VORTEX fixture/scoring components.
  Compare the official `ep_next` only where its original availability is proven.
- **EO:** calculate the mean selected-player scoring multiplier across a
  defined collection of manager picks. Ordinary ownership is not EO.
- **xG and league xPts:** independently model chance quality on permissioned
  shot data; league expected points are 3×P(win)+P(draw), not FPL player xPts.

[FPL-Core publisher reuse notice](https://github.com/olbauday/FPL-Core-Insights#using-the-data)
· [FotMob glossary and automated-use notice](https://www.fotmob.com/en-GB/faq)
