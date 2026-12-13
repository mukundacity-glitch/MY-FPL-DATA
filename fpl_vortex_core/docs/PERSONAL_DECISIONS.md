# Private personal recommendation preview

This module uses the same MY-FPL-DATA gameweek xPts as the shared forecast. It
returns the best legal XI, captain, vice and ordered bench for the actual
15-player squad, and up to five legal one-transfer alternatives ranked by
captain-adjusted projected gain after point hits, against the hold baseline.
Each alternative is a separate choice, not a sequence of trades. An apparent
gain does not guarantee a better result or price movement. The cost of using a
free transfer now, autosubstitute probabilities and future transfers or chips
are not included. An active chip is explicitly rejected.

The standalone manual workflow is restricted to the private repository's main
branch. It accepts a successful main forecast run ID, verifies the upstream
workflow, run attempt and edition digest, then uses the private repository
secret PERSONAL_SQUAD_JSON. Do not commit the input, add it to a run form, dump
it to logs, or copy its output to any public repository or artifact. Neither
the shared edition nor the production Day 1 workflow is modified by this
preview. The exact gameweek and edition checksum accompany the result.

Input is a manager-confirmed JSON object: schema_version=1, season such as
2026-27, gameweek, captured_at (timezone-aware), source="manager_confirmed",
active_chip=null, bank_tenths, free_transfers, and squad (15 objects with
player_id and selling_price_tenths). Take sale prices and current free transfers
from the manager's current state. Public picks from the last deadline are not
a current state and must not be substituted. Do not store FPL login details in
the snapshot. The snapshot and edition must be within 12 hours and before the
target deadline. Each point value is read from the edition, not recalculated.

Local preview:
```sh
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.publishing.personal_decisions \
  --edition /private/current-predictions.json --receipt /private/receipt.json \
  --forecast-sha256 CHECKSUM_FROM_TRUSTED_EDITION \
  --state /private/current-squad.json --output /private/personal-decisions.json
```
