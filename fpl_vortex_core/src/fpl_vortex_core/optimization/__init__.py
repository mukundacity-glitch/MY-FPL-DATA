"""Pinned acquisition solvers. Caller supplies the actual budget in tenths."""
from ..adapters.original_freehit_acquisition import run_freehit
from ..adapters.original_wildcard_acquisition import MAX_WILDCARD_GAMEWEEKS, run_wildcard

__all__ = ["run_freehit", "run_wildcard", "MAX_WILDCARD_GAMEWEEKS"]
