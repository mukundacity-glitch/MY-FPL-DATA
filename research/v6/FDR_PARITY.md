# V6 standalone FDR numerical parity

Scope: matched model-only goal rates; no market odds blending, lineup adjustment,
Dixon–Coles correlation or independent forecast fitting. This is not a predictive
accuracy study or a production cutover.

Use `from vortex_math import metrics; metrics.fdr_fixture(home_rate, away_rate)`
for the canonical continuous ratings, colour bands, projected goals, CS and W/D/L.
The immutable output uses hub field names. Standalone consumers must validate
edition freshness and fixture identity before supplying their rates.

Evidence: all 220 upcoming GW17–38 fixtures in hub main commit
`f4e207503a21b678f071f8645cbed1ae1da7d382`,
`exports/metrics_current/planning.json` blob
`c5ef959d1a90ef24c0e485827500d127777b40fe`.
Independent standalone predictions were evaluated with its actual
`fpl_fdr/probabilities.py` score_matrix and summary functions, at
`82652cbafdc9b893ebae94532e18ed25441717cd`, blob
`dd48db0dc23ccc14cd8a4c2ad7bd2364460934bb`, using its unchanged probability
configuration (blob `8e4ca9d770cb842f03d7f36f95c0168583ab0d1f`), rho=0.
The reference is a frozen numerical fixture, not a live input source.

Maximum absolute differences: projected goals 9.58e-9; CS 1.23e-10;
W/D/L 3.00e-10. All 440 continuous overall ratings and CS probabilities
agree with hub planning at 12 decimal places. All 440 legacy discrete overall
ratings differ from the canonical continuous scale (at 1e-10 tolerance).
The legacy discrete ratings are retained only in this evidence, not in the new API.
Different model inputs, market blending and availability effects remain separate
forecasts and are not claimed equal. Production activation remains gated.

Run: `PYTHONPATH=. python -m unittest discover -s research/v6 -p test_fdr_parity.py`.
