"""Conservative FDR gate; coverage and all required horizons must pass."""
def team_gate(report):
    return (
        report["matched_fixtures"] >= 100
        and report["gameweeks"] >= 10
        and report["coverage_complete"] is True
        and report["relative_cs_logloss_gain"] >= .01
        and report["cs_brier_delta"] <= 0
        and report["goal_rmse_delta"] <= .02
        and report["paired_ci_lower"] > 0
        and report["point_in_time_verified"] is True
    )
