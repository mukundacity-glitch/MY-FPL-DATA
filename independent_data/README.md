# Verified independent archive

This is an additive pipeline; existing analytics, graphics, sheets and publishing jobs are unchanged.

`refresh_archive.py` archives official FPL player/gameweek data, the verified MY-FPL-DATA next-GW forecast edition, sampled EO, and FPL-Core-Insights goal shots. It pins the upstream commit, filters Premier League fixtures, and validates every match identity, score and scoring side. Missing or inconsistent timelines are checked against FotMob then ESPN at ingestion only. Original provider attribution is preserved; this is an owned archive, not a claim that third-party facts were collected independently.

The generated archive includes every prior gameweek through the immediately preceding whole round and the next forecast. It refuses an older substitute. Failure leaves the prior archive untouched. `status.json` records freshness, coverage, checksum and per-provider counts. `game_state.csv` is a ready-to-import extra report sheet. `archive_reader.py` is an offline reader with no network/provider code.

The independent GitHub workflow refreshes every 30 minutes, best effort, without Google OAuth. The connected publishing automation mirrors the verified archive into the existing Colab Drive assets folder and the video project before the 13:00 Eastern post. Private repository access is handled by the connected GitHub tool; no access tokens are embedded in a notebook or committed files. Consumers must check freshness and complete coverage, never serve stale data after a failed refresh.

Data credit: https://github.com/olbauday/FPL-Core-Insights (README permits data reuse and requests attribution); official FPL API; original gap-provider receipts retained inside the archive. Calculation functions are copied from the user's existing Colab notebook. Forecast values are copied without recalculation from the selected MY-FPL-DATA artifact. The compatibility view preserves player identity, target deadline and provenance; it has no website-model fallback. EO is the observed top-50 sample for the completed GW, never predicted next-GW or global EO.
