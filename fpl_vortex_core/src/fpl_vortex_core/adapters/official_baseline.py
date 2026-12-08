"""Baseline uses archived next-GW ep_next only, not present-day bootstrap."""
class OfficialBaseline:
    model_id = "official_baseline"
    def predict(self, evidence):
        rows = evidence["payload"]["archived_ep_next"]
        return [{"player_id": r["player_id"], "gameweek": r["gameweek"], "xpts": float(r["ep_next"])} for r in rows if r["ep_next"] is not None]
