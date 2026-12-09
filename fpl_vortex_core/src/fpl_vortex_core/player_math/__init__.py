"""Explicit, source-named player math, not interchangeable fallbacks."""
from ..adapters.original_day1 import fixture_projection as project_day1_fixture
from ..adapters.original_day2 import day2_usage_projection as project_day2_usage
from ..adapters.original_day3 import minutes_distribution as day3_minutes_distribution
from ..adapters.original_day3 import bonus_awards as day3_bonus_awards
from ..ingestion.original_day3_feature_evidence import capture_role_inputs

__all__ = ["project_day1_fixture", "project_day2_usage", "day3_minutes_distribution",
           "day3_bonus_awards", "capture_role_inputs"]
