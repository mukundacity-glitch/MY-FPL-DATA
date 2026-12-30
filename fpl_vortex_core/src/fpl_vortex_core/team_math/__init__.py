"""Shared team math. The original FPL-FDR source remains the incumbent reference.

The Day 3 replay and raw FDR comparator below are separately named; neither
automatically substitutes for the FPL-FDR incumbent.
"""
from ..adapters.day3_team_goal_components import project as project_day3_team_goals
from ..adapters.day3_team_odds import project as project_day3_team_probabilities
from ..adapters.fdr_planner import plan as plan_raw_fdr_research
from ..master import normalize_team_sources as verify_selected_team_edition

__all__ = ["project_day3_team_goals", "project_day3_team_probabilities",
           "plan_raw_fdr_research", "verify_selected_team_edition"]
