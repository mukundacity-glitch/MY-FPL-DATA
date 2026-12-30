"""Inventory settled weeks and write an out-of-sample calibration availability report.

Count selected live forecast/settlement pairs from the archive each run.
Report a diagnostic hold-out when enough scoreable weeks exist. Corrections
are never applied here. Website research forecasts are a different model
family and are excluded from live-hub calibration.
"""
import json
from pathlib import Path

try:
    from .accuracy_ledger import load, run
    from .calibration import MIN_SCORED_GAMEWEEKS, calibration_status
except ImportError:
    from accuracy_ledger import load, run
    from calibration import MIN_SCORED_GAMEWEEKS, calibration_status

ROOT = Path(__file__).resolve().parents[1]


def inventory(root=ROOT):
    root = Path(root)
    selected = sorted((root / "forecast_archive/selected").glob("*/gw*.json.gz"))
    settlements = sorted((root / "forecast_archive/settlements").glob("*/gw*.json.gz"))
    paired = []
    for path in settlements:
        saved = root / "forecast_archive/selected" / path.parent.name / path.name
        if saved.exists():
            paired.append(f"{path.parent.name} {path.name.split('.')[0].upper()}")
    website = sorted((root / "historical_evidence/website_forecasts/2026-27").glob("gw*"))
    return dict(
        selected_forecasts=[f"{p.parent.name} {p.name.split('.')[0].upper()}" for p in selected],
        settlements=[f"{p.parent.name} {p.name.split('.')[0].upper()}" for p in settlements],
        paired_selected_weeks=paired,
        website_research_weeks=[p.name.upper() for p in website],
        official_history_receipt="historical_evidence/phase1_validation/settlement_gw1_14_receipt.json",
        excluded_from_live_calibration=[
            "website research forecasts GW10-GW14: different model family",
            "official GW1-GW14 settlements: no matching selected live pre-deadline forecast archive",
        ],
    )


def holdout_diagnostic(ledger):
    weeks = [k for k in ledger if k != "calibration"]
    weeks = sorted(weeks)
    if len(weeks) < 2:
        return dict(status="insufficient_paired_weeks", fit_week=None, holdout_week=None)
    fit, holdout = weeks[0], weeks[-1]
    fit_row, hold_row = ledger[fit], ledger[holdout]
    return dict(
        status="diagnostic_only_not_applied",
        fit_week=fit,
        holdout_week=holdout,
        fit_points_mae=fit_row.get("points_mae"),
        holdout_points_mae=hold_row.get("points_mae"),
        holdout_baseline_points_mae=hold_row.get("baseline_points_mae"),
        holdout_minutes_mae=hold_row.get("minutes_mae"),
        note="Hold-out scores are reported only. No correction is applied.",
    )


def build_report(root=ROOT):
    root = Path(root)
    ledger = run(root)
    scored = {k: v for k, v in ledger.items() if k != "calibration"}
    status = calibration_status(scored)
    holdout = holdout_diagnostic(ledger)
    count = len(scored)
    if count < MIN_SCORED_GAMEWEEKS:
        conclusion = (
            f"{count} selected live Gameweeks have scoreable settlements. "
            "That is not enough to calibrate minutes buckets, position bias or "
            f"distribution spread (minimum {MIN_SCORED_GAMEWEEKS}). "
        )
        if holdout["status"] == "diagnostic_only_not_applied":
            conclusion += (
                f'{holdout["fit_week"]} / {holdout["holdout_week"]} '
                "can be used as a diagnostic hold-out only."
            )
        else:
            conclusion += "Too few scored weeks for a hold-out diagnostic."
    else:
        conclusion = (
            f"{count} scored Gameweeks: enough paired weeks exist to trial a hold-out "
            "correction; do not apply automatically."
        )
    report = dict(
        inventory=inventory(root),
        scored_selected_weeks=sorted(scored),
        scored_count=count,
        minimum_required_to_apply=MIN_SCORED_GAMEWEEKS,
        calibration=status,
        holdout=holdout,
        apply_corrections=False,
        distribution_spread_validation=(
            "unavailable_until_published_distributions_have_settled_outcomes"
        ),
        conclusion=conclusion,
    )
    return report


if __name__ == "__main__":
    report = build_report(ROOT)
    out = ROOT / "reports/calibration_availability.json"
    out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
