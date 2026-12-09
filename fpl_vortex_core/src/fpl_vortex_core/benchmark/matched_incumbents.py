"""Paired fixture xPts benchmark on externally authenticated archive records.

Inputs are normalized, preverified research records, not an archive authenticator.
A fold must replay both models on the same frozen input digest and scoring rules.
Scores are descriptive, never a promotion decision.
"""
from datetime import datetime
from math import isfinite
from re import fullmatch
from .metrics import mae, rmse


def _time(raw):
    t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("timestamp requires offset")
    return t


def _digest(value):
    if not isinstance(value, str) or not fullmatch("[a-f0-9]{64}", value):
        raise ValueError("expected SHA-256 digest")


def _index(rows, field, origin, *, observed=False):
    table = {}
    for row in rows:
        key = tuple(row[k] for k in ("gameweek", "fixture_id", "player_id"))
        if any(type(i) is not int or i < 1 for i in key) or not origin <= key[0] <= 38:
            raise ValueError("invalid identity or target gameweek")
        if key in table:
            raise ValueError("duplicate fixture/player outcome or prediction")
        value = row[field]
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not isfinite(value):
            raise ValueError("invalid points")
        if observed and (row.get("settled") is not True or type(value) is not int):
            raise ValueError("settled integer FPL points required")
        table[key] = value
    return table


def compare(left, right, outcomes):
    """One pre-deadline origin; per-lead metrics on common settled rows only.

    Outcomes must be validated official results from the same season/rules.
    Missing records are counted, never imputed. Fixtures in doubles stay distinct.
    """
    for pack in (left, right):
        _digest(pack["input_sha256"])
        if not pack["model_version"] or not pack["season"] or not pack["rules_version"]:
            raise ValueError("model, season and rules identity required")
        if type(pack["origin_gw"]) is not int or not 1 <= pack["origin_gw"] <= 38:
            raise ValueError("invalid origin")
        if not _time(pack["data_cutoff"]) <= _time(pack["forecast_at"]) < _time(pack["deadline"]):
            raise ValueError("forecast not pre-deadline")
    keys = ("season", "origin_gw", "rules_version", "input_sha256")
    if any(left[k] != right[k] for k in keys) or any(
        _time(left[k]) != _time(right[k]) for k in ("data_cutoff", "deadline")
    ):
        raise ValueError("different information sets, rules or origins")
    if any(outcomes[k] != left[k] for k in ("season", "rules_version")):
        raise ValueError("outcome identity mismatch")
    _digest(outcomes["source_sha256"])
    origin = left["origin_gw"]
    a, b = [_index(p["rows"], "xpts", origin) for p in (left, right)]
    actual = _index(outcomes["rows"], "points", origin, observed=True)
    report = {}
    for target in sorted({k[0] for k in a.keys() | b.keys() | actual.keys()}):
        ak, bk, yk = ({k for k in d if k[0] == target} for d in (a,b,actual))
        common = ak & bk & yk
        row = dict(left=len(ak), right=len(bk), settled=len(yk), paired=len(common),
                   left_only=len(ak-bk), right_only=len(bk-ak), awaiting_outcome=len((ak&bk)-yk),
                   settled_without_pair=len(yk-common))
        for name, d in (("left", a), ("right", b)):
            pairs = [(d[k],actual[k]) for k in sorted(common)]
            row[name+"_mae"] = mae(pairs) if pairs else None
            row[name+"_rmse"] = rmse(pairs) if pairs else None
        report[target-origin+1] = row
    return report
