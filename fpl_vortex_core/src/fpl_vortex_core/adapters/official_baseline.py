"""Archived official ep_next comparator, never a live-data fallback."""
import hashlib
import json
from math import isfinite
from ..ingestion.point_in_time import instant


class OfficialBaseline:
    model_id = "official_baseline"

    def predict(self, evidence):
        payload = evidence["payload"]
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if hashlib.sha256(raw).hexdigest() != evidence["sha256"]:
            raise ValueError("Evidence checksum mismatch")
        if evidence["evidence_class"] not in ("original", "point_in_time"):
            raise ValueError("Unverified baseline evidence")
        cutoff = instant(payload["target_deadline"])
        if not instant(evidence["effective_at"]) <= instant(evidence["observed_at"]) < cutoff:
            raise ValueError("Baseline evidence is not pre-deadline")
        target = payload["target_gameweek"]
        if type(target) is not int or not 1 <= target <= 38:
            raise ValueError("Invalid gameweek")
        seen, output = set(), []
        for row in payload["archived_ep_next"]:
            pid = row["player_id"]
            if type(pid) is not int or pid <= 0 or pid in seen:
                raise ValueError("Invalid or duplicate player ID")
            if type(row["gameweek"]) is not int or row["gameweek"] != target:
                raise ValueError("Mixed baseline gameweeks")
            seen.add(pid)
            value = row["ep_next"]
            if value is None:
                continue
            if type(value) not in (str, int, float):
                raise ValueError("Invalid ep_next")
            value = float(value)
            if not isfinite(value):
                raise ValueError("Nonfinite ep_next")
            output.append({"player_id": pid, "gameweek": target, "xpts": value})
        if not output:
            raise ValueError("No eligible archived baseline predictions")
        return sorted(output, key=lambda row: row["player_id"])
