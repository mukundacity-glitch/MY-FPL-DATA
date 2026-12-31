"""Generate generic decisions from an already enriched, immutable forecast."""
from copy import deepcopy
import pandas as pd

FIXTURE_COLUMNS = ("gameweek", "fixture_id", "player_id", "start_probability", "expected_minutes")


def finalize_generic_decisions(doc, source, *, budget_tenths, wildcard_weeks,
                               decide, wildcard, summarize, root=None):
    """Use the published rows without recalculating or mutating forecast values.

    The solver receives detached rows and the verified fixture inputs; output
    publication independently checks every shared top-level field against the
    provisional edition.
    """
    metadata = doc["metadata"]
    if source["cutoff"] != metadata["calculated_at"] or source["target_gw"] != metadata["start_gameweek"]:
        raise ValueError("Decision source differs from frozen forecast")
    weekly = deepcopy(doc["tables"]["player_gameweek"])
    fixtures = pd.DataFrame.from_records([
        {key: row[key] for key in FIXTURE_COLUMNS}
        for row in doc["tables"]["player_fixture"]
    ], columns=FIXTURE_COLUMNS)
    decisions = decide(root, source, weekly, budget_tenths)
    decisions["generic_wildcard_draft"] = wildcard(
        root, source, fixtures, weekly, budget_tenths=budget_tenths, horizon=wildcard_weeks)
    doc["decisions"] = decisions
    summarize(doc)
    return doc
