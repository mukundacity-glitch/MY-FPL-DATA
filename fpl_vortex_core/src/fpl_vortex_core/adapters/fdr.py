"""Offline FDR challenger using the archived strength and score equations.

This is a research-only candidate, not the full existing FDR production pipeline.
It accepts timestamped results and schedules; no live feeds, odds, or fallbacks.
"""
from copy import deepcopy
from importlib import import_module
import json
from pathlib import Path

from ..ingestion.point_in_time import instant


class FdrResearchCandidate:
    model_id = "fdr_archived_strength_raw_v1"

    def __init__(self, root: Path):
        package = "legacy_benchmarks.v1.youtube.fpl_fdr"
        self.strength = import_module(package + ".strength")
        self.prob = import_module(package + ".probabilities")
        self.temporal = import_module(package + ".temporal")
        self.config = json.loads((Path(root) / "legacy_benchmarks/v1/youtube/fpl_fdr/config.json").read_text())

    def predict(self, evidence):
        cutoff = instant(evidence["observed_at"])
        if evidence["evidence_class"] not in ("original", "point_in_time") or instant(evidence["effective_at"]) > cutoff:
            raise ValueError("Unverified FDR evidence")
        data = evidence["payload"]
        teams = data["fdr_team_ids"]
        if not teams or any(type(t) is not int or t <= 0 for t in teams) or len(set(teams)) != len(teams):
            raise ValueError("Invalid team roster")
        history = self.temporal.training_rows(data["fdr_history"], cutoff, strict=True)
        if not history:
            raise ValueError("No eligible timestamped training records")
        buffer_hours = self.config["strength"]["completion_buffer_hours"]
        from datetime import timedelta
        history = [r for r in history if instant(r["kickoff"]) + timedelta(hours=buffer_hours) < cutoff]
        if not history:
            raise ValueError("No completed pre-cutoff training records")
        schedule = self.temporal.asof_rows(data["fdr_fixtures"], cutoff, ("id",),
                                           ("event", "kickoff", "deadline", "home", "away"))
        target = data["fdr_target_gameweek"]
        if type(target) is not int or not 1 <= target <= 38:
            raise ValueError("Invalid target gameweek")
        selected = [r for r in schedule if r["event"] == target]
        if not selected:
            raise ValueError("No observed target fixtures")
        for row in selected:
            if (type(row["id"]) is not int or row["id"] <= 0 or row["home"] not in teams
                    or row["away"] not in teams or row["home"] == row["away"]
                    or not cutoff < instant(row["deadline"]) <= instant(row["kickoff"])):
                raise ValueError("Invalid or post-deadline fixture")
        state = self.strength.fit(history, cutoff, list(teams), deepcopy(self.config["strength"]), data["season"])
        cfg = self.config["probability"]
        output = []
        for row in sorted(selected, key=lambda r: r["id"]):
            rates = state.rates(row["home"], row["away"])
            values = self.prob.summary(self.prob.score_matrix(*rates, state.rho, cfg))
            for side, other in (("home", "away"), ("away", "home")):
                attack = self.prob.band(values[side + "_xg"], cfg["attack_thresholds"])
                defence = self.prob.band(values[side + "_cs"], cfg["defence_thresholds"])
                output.append(dict(fixture_id=row["id"], gameweek=target, team_id=row[side],
                                   opponent_id=row[other], venue="H" if side == "home" else "A",
                                   projected_goals=values[side + "_xg"], projected_goals_against=values[other + "_xg"],
                                   cs_probability=values[side + "_cs"], win_probability=values[side + "_win"],
                                   draw_probability=values["draw"], loss_probability=values[other + "_win"],
                                   expected_league_points=values[side + "_expected_points"],
                                   attack_fdr=attack, defence_fdr=defence, overall_fdr=(attack + defence) / 2,
                                   status="research_only"))
        return output
