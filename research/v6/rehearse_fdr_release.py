"""Read-only verification of the frozen GW17 planning edition and FDR parity."""
import argparse
import json
from pathlib import Path

from vortex_math.release import EditionError, FdrPins, open_fdr_rehearsal, verify_engine_policy

PINS = FdrPins(
    engine_ref="research/unified-math-v6",
    engine_commit="441af34f959830d9317bbeaf5141b14411fed2eb",
    edition_commit="f4e207503a21b678f071f8645cbed1ae1da7d382",
    producer_commit="194e458934ab282389d1cad6e3b95e95d269849b",
    provider_commit="bf1824cd5dd9288680436a8c0e3b287e64a64ef5",
    run_id="50584363547",
    run_attempt="1",
    policy_sha256="8ce4eca49ab53e21720a56018d8ab94e2a4eb16b7eac7cd365e1e80612461b6e",
    planning_sha256="1d50f00c632079f28f45fdace84925e53090b1de389172e5fe1b56d1f2fe84c2",
    official_archive_sha256="f9965f05c7b9b335c89a074b0a3f46efeb3c9d878d981ce09afe89932c2b40c7",
)
_PAIRS = (
    ("model_lambda_home", "home_rate", 1e-12),
    ("model_lambda_away", "away_rate", 1e-12),
    ("home_clean_sheet_probability", "hub_home_cs", 1e-12),
    ("away_clean_sheet_probability", "hub_away_cs", 1e-12),
    ("overall_fdr_home", "hub_home_fdr", 1e-12),
    ("overall_fdr_away", "hub_away_fdr", 1e-12),
    ("home_win_probability", "standalone_home_win", 1e-9),
    ("draw_probability", "standalone_draw", 1e-9),
    ("away_win_probability", "standalone_away_win", 1e-9),
)


def rehearse(policy, planning, archive):
    verified = open_fdr_rehearsal(
        policy, planning, archive, pins=PINS, season="2026-27", gameweek=17,
        deadline="2026-12-26T11:00:00Z", now="2026-12-20T05:15:00Z",
    )
    try:
        verify_engine_policy(policy, pins=PINS, purpose="production")
    except EditionError as error:
        if error.code != "SOURCE_UNAVAILABLE":
            raise
        gate = error.code
    else:
        raise RuntimeError("The pinned candidate policy must deny production")
    raw = json.loads(Path(__file__).with_name("fdr_parity_reference.json").read_text())
    refs = {}
    for row in raw["rows"]:
        r = dict(zip(raw["fields"], row, strict=True))
        if r["fixture_id"] in refs:
            raise ValueError("Duplicate standalone reference")
        refs[r["fixture_id"]] = r
    fixtures = verified["fixtures"]
    if verified["edition_commit"] != raw["planning_commit"] or refs.keys() != fixtures.keys():
        raise ValueError("Reference and rehearsal fixtures differ")
    gaps = dict.fromkeys((field for field, _, _ in _PAIRS), 0.0)
    for pid, actual in fixtures.items():
        reference = refs[pid]
        if any(actual[k] != reference[k] for k in ("gameweek", "home_team_id", "away_team_id")):
            raise ValueError(f"Reference and verified fixture identity differ for {pid}")
        for field, key, tolerance in _PAIRS:
            gap = abs(actual["fdr"][field] - reference[key])
            if gap > tolerance:
                raise ValueError(f"Fixture {pid} {field} differs beyond tolerance")
            gaps[field] = max(gaps[field], gap)
    receipt = {k: v for k, v in verified.items() if k != "fixtures"}
    receipt["deadline"] = receipt["deadline"].isoformat()
    return {
        "receipt": receipt, "production_gate": gate, "matched_fixtures": len(fixtures),
        "standalone_reference_commit": raw["standalone_commit"], "max_abs_differences": gaps,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("policy", "planning", "archive"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = rehearse(args.policy.read_bytes(), args.planning.read_bytes(), args.archive.read_bytes())
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
