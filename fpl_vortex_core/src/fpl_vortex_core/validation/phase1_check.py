"""Check Phase 1 against current official FPL data without a production write.

The original selected bundle and fresh comparison have different scopes.
Passing the comparison can never authorize release of the selected profile.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from urllib.error import URLError

from ..benchmark.fdr_cycle import _write_once, canonical
from ..contracts.presentation import assemble
from ..ingestion.master_live_admission import run as verify_selected
from ..ingestion.official_team_feed import ROUTES, coherent_pair, fetch
from ..live_comparison import run as compare_fresh
from ..publishing.comparison_tables import export_tables
from ..publishing import v3_player_context


def run(root, bundle, pinned_roster, output, *, expected_sha256, load=fetch, budget_tenths=1000, with_player_context=False):
    """Run both tests against one coherent official capture, retaining evidence."""
    root, output = Path(root), Path(output)
    replies = dict(zip(ROUTES, coherent_pair(load), strict=True))
    selected = verify_selected(bundle, expected_edition_sha256=expected_sha256,
                               roster=pinned_roster, load=replies.__getitem__)
    compare = compare_fresh(root, output / "comparison", load=replies.__getitem__,
                            budget_tenths=budget_tenths)
    for role, key in (("bootstrap", "bootstrap-static"), ("fixtures", "fixtures")):
        if selected["sources"][key]["sha256"] != compare["sources"][role]["sha256"]:
            raise ValueError("Selected and comparison checks used different official captures")
    if (selected["season"], selected["gameweek"], selected["target_deadline"]) != (
            compare["season"], compare["gameweek"], compare["target_deadline"]):
        raise ValueError("Selected and comparison checks target different editions")
    typed = export_tables(output / "comparison" / compare["edition_sha256"],
                          expected_sha256=compare["edition_sha256"])
    p = assemble(root)
    if p["publishing_enabled"] is not False:
        raise ValueError("Production presentation cannot enter Phase 1 check")
    report = {
        "schema_version": "phase1-fresh-readiness-v1",
        "status": "blocked",
        "reason_codes": list(selected["reason_codes"]) +
                        ["selected_v3_not_regenerated", "complete_current_decision_exports_not_verified"],
        "selected_v3": selected,
        "fresh_research_comparison": compare,
        "comparison_typed_tables": typed,
        "presentation_settings_sha256": p["settings_sha256"],
        "production_release_enabled": False,
        "model_promotion_allowed": False,
    }
    if with_player_context:
        context=v3_player_context.build(root, load=replies.__getitem__, selected_admission=selected)
        report["v3_player_context"]=v3_player_context.export(context, output/"v3-player-context")
    raw = canonical(report)
    _write_once(output / "checks" / sha256(raw).hexdigest() / "receipt.json", raw + b"\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--roster", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--budget-tenths", type=int, default=1000)
    p.add_argument("--with-player-context", action="store_true")
    a = p.parse_args()
    try:
        result = run(a.root, a.bundle, a.roster, a.output,
                     expected_sha256=a.sha256, budget_tenths=a.budget_tenths,
                     with_player_context=a.with_player_context)
    except (URLError, TimeoutError, ConnectionResetError) as error:
        result = dict(schema_version="phase1-fresh-readiness-v1", status="blocked",
                      reason_codes=["official_source_unavailable"], error_class=type(error).__name__,
                      observed_at=datetime.now(timezone.utc).isoformat(),
                      production_release_enabled=False, model_promotion_allowed=False)
        raw = canonical(result)
        _write_once(a.output / "checks" / sha256(raw).hexdigest() / "receipt.json", raw + b"\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 2 if result["status"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
