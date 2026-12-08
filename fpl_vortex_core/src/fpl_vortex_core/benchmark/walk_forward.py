"""Reusable harness: predictions are collected before outcomes are loaded."""
from ..ingestion.point_in_time import load_as_of, instant

def walk_forward(deadlines, archive, candidates, settle):
    ordered = sorted(deadlines, key=instant)
    if len(set(ordered)) != len(ordered):
        raise ValueError("Duplicate deadlines")
    results = []
    for deadline in ordered:
        evidence = load_as_of(archive, deadline)
        predictions = {}
        for factory in candidates:
            model = factory()  # independent fold instance
            if model.model_id in predictions:
                raise ValueError("Duplicate candidate")
            predictions[model.model_id] = model.predict(evidence)
        outcomes = settle(deadline)
        results.append({"deadline": deadline, "predictions": predictions, "outcomes": outcomes})
    return results
