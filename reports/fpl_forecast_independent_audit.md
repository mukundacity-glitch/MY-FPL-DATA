# GW15–38 forecast model audit

**Verdict: implementation verified, predictive superiority not established.** The private GW15–38 export and V3 context remain research-only. This commit does not swap out any selected model, rebrand the research output as production V3, edit any other repository, or call a paid market API.

## What the original export already did
- The archived team model already uses MAP/ridge regularization, shrinking separate home/away attack and defence coefficients toward each other. The audit's concern about four separate team blocks fit from only 14 rounds is still valid. The raw archive model's prior depends on absence from earlier-season training evidence; with the one-season capture, **all 20 teams**, not just the promoted clubs, lack prior-season evidence. No change to archived formulas.
- The exact four Dixon–Coles multipliers already exist: 00: `1−λμρ`; 01: `1+λρ`; 10: `1+μρ`; 11: `1−ρ`. Fixture-specific bounds protect non-negativity. The adaptive normalized grid targets an omitted mass below approximately `1e-8`; it is not a coarse fixed grid. Independent fixture-141 verification matched the analytical clean-sheet marginal within `3.4e-12`.
- The export used actual league goals, not bookmaker data or retrospective xG. FDR is an ordinal display layer, not a target or calibration claim. The watched schedule being enabled is not evidence of a later scheduled run completing.

## What was added
- A separate Dixon–Coles challenger: log-link model, centered team effects, partial pooling, decayed prior PL seasons, and explicit conservative priors for clubs absent from the preceding PL season. Its goal intensities are exact marginal expectations. Clean sheets use `exp(−opponent rate)`; H/D/A uses the infinite-support Skellam difference plus the canonical low-score correction. This avoids truncated-grid renormalization for these outputs. Two-stage estimation fits penalized Poisson goal rates, then a penalized DC dependence parameter; this is not a joint Bayesian posterior.
- A chronological replay on **3,800 pinned OpenFootball results**. Refit monthly with only strictly earlier match dates; validation 2022–24, held out 2024–26. Nine combinations of half-life, shrinkage and pooling; lock selection on exact-score log loss before holdout. The simpler pooled team effects, with separate home/away baselines and 120-day decay, won this validation set. The candidate does **not** apply a fixed dismissal discount: the normalized source has no dismissal event data. The original 35% assumption remains unproven and unchanged in its legacy model.
- Added exact-score and 1X2 log loss, 1X2 and clean-sheet Brier scores, clean-sheet log loss, goal RMSE and calibration bin output. Published forecasts now explicitly label team probabilities as **conditional point estimates**, FDR as ordinal display, and market data as not used. No new claim of parameter uncertainty or player-model accuracy.
- Added a separate market quote validator: basic multiplicative de-vig on complete H/D/A or non-push half-goal totals, same bookmaker and timestamp. Rejects stale, incomplete, integer-push and Asian/quarter-line markets. No provider calls, odds blending or automatic deployment.

## Held-out comparison (760 matches; lower is better)
Metric | Constrained challenger | Expanding league-rate Poisson
--- | ---: | ---:
Exact-score log loss | 2.9302 | 3.0097
1X2 log loss | 1.0099 | 1.0809
1X2 Brier | 0.6051 | 0.6549
Clean-sheet Brier | 0.1755 | 0.1852
Clean-sheet log loss | 0.5300 | 0.5576
Goals RMSE | 1.1359 | 1.1841

[Machine-readable evidence and calibration bins](../historical_evidence/phase1_validation/constrained_dc_audit.json). The underlying source records match days (not publication timestamps or authenticated historical FPL deadline snapshots), so this is a **date-ordered retrospective benchmark**, not an authenticated historical live replay. Beating a league-rate baseline alone does not justify replacing the selected FDR or V3. It still needs a paired comparison against the selected model on equivalent verified data and, separately, contemporaneous market quotes where authorized. The [primary Dixon–Coles paper](https://doi.org/10.1111/1467-9876.00065) and [Odds API market reference](https://the-odds-api.com/liveapi/guides/v4/) define the underlying model and market distinctions.
