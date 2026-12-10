"""Reusable harness: isolate candidates and capture predictions before settlement."""
from copy import deepcopy
from ..ingestion.point_in_time import load_as_of, instant


def walk_forward(deadlines, archive, candidates, settle):
    ordered = sorted(deadlines, key=instant)
    if not ordered:
        raise ValueError("No deadlines")
    if len({instant(d) for d in ordered}) != len(ordered):
        raise ValueError("Duplicate deadlines")
    factories = tuple(candidates)
    if not factories:
        raise ValueError("No candidates")
    results = []
    expected_ids = None
    for deadline in ordered:
        evidence = load_as_of(archive, deadline, match_target=True)
        target_deadline = evidence["payload"].get("target_deadline")
        if target_deadline is not None and instant(target_deadline) != instant(deadline):
            raise ValueError("Evidence targets a different benchmark deadline")
        predictions = {}
        for factory in factories:
            model = factory()
            model_id = model.model_id
            if not isinstance(model_id, str) or not model_id.strip():
                raise ValueError("Invalid candidate identity")
            if model_id in predictions:
                raise ValueError("Duplicate candidate")
            if expected_ids is not None and model_id != expected_ids[len(predictions)]:
                raise ValueError("Candidate identity changed")
            predictions[model_id] = deepcopy(model.predict(deepcopy(evidence)))
        if expected_ids is None:
            expected_ids = tuple(predictions)
        outcomes = deepcopy(settle(deadline))
        results.append({"deadline": deadline, "predictions": predictions, "outcomes": outcomes})
    return results
