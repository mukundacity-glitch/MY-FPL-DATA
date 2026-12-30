"""Shadow-only bridge to the archived website's actual computePlayerXPts.

Node 22.15+ (or 24+) runs a byte-verified local copy in a temporary directory;
no npm, package installation, network, or website checkout is needed. This is
the player projection kernel, NOT the site's ingestion, lineup, or strategy UI.
Supply a pre-deadline FPL snapshot, never a reconstructed end-of-season table.
"""
import gzip
import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..ingestion.point_in_time import instant

_SOURCE = "legacy_benchmarks/v1/website/src/lib/repoModel"
_HASHES = {
    "xpts": "917385a0a3f21ccc1db8d4745413628d60359c0ea5b942922b8ab7b11700ae3b",
    "scoring": "63085b49c259aaf1dd0903b31cec1ac9e14cbf3d093bb38ec843b5c484fcc0a9",
    "minutes": "63b0390606f634c4f804b5f4081785175f6fb95b7a1dbad551b5c55bdd48bf11",
    "playerModel": "db558957ec1735b6fc65a832c25b9e0e4fb1c8751388f40f7621e8bce5135a6f",
    "probability": "1b88de853c179aa8ec520a52b3ea8352c0ab4ab9b82516ac0b2eb301c530e460",
    "types": "b6f54946abe2aaa331d74ed7e7527f2bfba74e46af6d13653de62b21879081e1",
}
_BRIDGE = """
import { registerHooks } from 'node:module';
import { readFileSync } from 'node:fs';
registerHooks({ resolve(s,ctx,next) {
  return next(s.startsWith('./') && !s.endsWith('.ts') ? s + '.ts' : s,ctx);
}});
const {computePlayerXPts,computePositionPriors} = await import('./xpts.ts');
const {expectedFixturePoints} = await import('./playerModel.ts');
const p=JSON.parse(readFileSync(0,'utf8'));
if (p.kind === 'historical-minutes') {
  const {estimateMinutesDistribution}=await import('./minutes.ts');
  process.stdout.write(JSON.stringify(p.cases.map(c=>estimateMinutesDistribution(
    c.el,c.completed,c.offset))));
} else {
const priors=computePositionPriors(p.players);
const teams=new Map(p.teams.map(t=>[t.id,t]));
const start = p.target_gameweek;
function one(el, gw, detailed) {
  const bd=computePlayerXPts(el,gw,p.fixtures,teams,p.completed_events,gw-start,priors);
  const result = {player_id:el.id,gameweek:gw,xpts:bd.xPts,
    expected_minutes:bd.fixtureModels.reduce((a,f)=>a+f.minutes.expectedMinutes,0),
    fixture_count:bd.fixtureCount};
  if (detailed) result.fixtures=bd.fixtureModels.map(f=>{
    const points=expectedFixturePoints(f);
    return {fixture_id:f.fixtureId,expected_minutes:f.minutes.expectedMinutes,
            xg:f.goals90*f.minutes.expectedMinutes/90,
            xa:f.assists90*f.minutes.expectedMinutes/90,
            xpts:Object.values(points).reduce((a,v)=>a+v,0)};
  });
  return result;
}
const out = p.through_gameweek === undefined ? p.players.map(el=>one(el,start,false)) :
  Array.from({length:p.through_gameweek-start+1},(_,i)=>i+start)
  .flatMap(gw=>p.players.map(el=>one(el,gw,true)));
process.stdout.write(JSON.stringify(out));
}
"""
_COUNT_FIELDS = ("minutes starts goals_scored assists clean_sheets saves bonus bps "
                 "defensive_contribution yellow_cards red_cards").split()
_RATE_FIELDS = ("expected_goals", "expected_assists", "expected_goals_conceded")


def _ids(rows, label):
    ids = [row["id"] for row in rows]
    if any(type(i) is not int or i < 1 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Invalid or duplicate " + label + " ID")
    return set(ids)


def _number(x):
    if isinstance(x, bool) or not isinstance(x, (float, int, str)):
        return False
    try:
        return math.isfinite(float(x)) and float(x) >= 0
    except ValueError:
        return False


class OriginalWebsitePlayer:
    model_id = "archived_website_player_xpts_917385a0"

    def __init__(self, repo_root=None):
        self.source = Path(repo_root or Path(__file__).resolve().parents[4]) / _SOURCE

    def predict(self, evidence):
        p = evidence["payload"]
        raw = json.dumps(p, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if hashlib.sha256(raw).hexdigest() != evidence["sha256"]:
            raise ValueError("Website snapshot checksum mismatch")
        if evidence["evidence_class"] not in ("original", "point_in_time") or not (
            instant(evidence["effective_at"]) <= instant(evidence["observed_at"]) < instant(p["target_deadline"])
        ):
            raise ValueError("Website snapshot is not pre-deadline evidence")
        if "kind" in p:
            raise ValueError("Unexpected website snapshot discriminator")
        gw = p["target_gameweek"]
        if type(gw) is not int or not 1 <= gw <= 38:
            raise ValueError("Invalid target gameweek")
        if type(p["completed_events"]) is not int or not 0 <= p["completed_events"] < gw:
            raise ValueError("Invalid completed event count for next GW")
        teams = _ids(p["teams"], "team")
        if not teams or not _ids(p["players"], "player"):
            raise ValueError("Missing players or teams")
        _ids(p["fixtures"], "fixture")
        end = p.get("through_gameweek", gw)
        if type(end) is not int or not gw <= end <= 38:
            raise ValueError("Invalid final player forecast gameweek")
        for f in p["fixtures"]:
            if f["team_h"] not in teams or f["team_a"] not in teams or f["team_h"] == f["team_a"]:
                raise ValueError("Invalid fixture participants")
            if f["event"] is not None and (type(f["event"]) is not int or not 1 <= f["event"] <= 38):
                raise ValueError("Invalid fixture gameweek")
            if f["event"] is not None and gw <= f["event"] <= end and any(type(f.get(k)) is not int or not 1 <= f[k] <= 5
                                        for k in ("team_h_difficulty", "team_a_difficulty")):
                raise ValueError("Invalid fixture difficulty")
        for el in p["players"]:
            if type(el["element_type"]) is not int or el["element_type"] not in (1, 2, 3, 4) or el["team"] not in teams:
                raise ValueError("Invalid player position or team")
            for k in _COUNT_FIELDS:
                # BPS is a signed score (negative contributions can exceed positive).
                if type(el.get(k)) is not int or (k != "bps" and el[k] < 0):
                    raise ValueError(f"Missing or invalid player {el['id']} model input: {k}")
            for k in _RATE_FIELDS:
                if not _number(el.get(k)):
                    raise ValueError(f"Missing or invalid player {el['id']} model input: {k}")
            if el.get("status") not in ("a", "s", "u", "n", "i", "d"):
                raise ValueError("Missing or invalid player availability")
            chance = el.get("chance_of_playing_next_round")
            if chance is not None and (type(chance) not in (int, float) or not 0 <= chance <= 100):
                raise ValueError("Invalid availability percentage")
        out = self._run_original(raw)
        if any(r[k] is None or not math.isfinite(r[k]) for r in out for k in ("xpts", "expected_minutes")):
            raise ValueError("Nonfinite original website model output")
        return sorted(out, key=lambda r: r["player_id"])

    def _run_original(self, raw):
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Archived website player model needs Node 22.15+ or 24+")
        with tempfile.TemporaryDirectory(prefix="fpl-website-") as directory:
            dest = Path(directory)
            for module, digest in _HASHES.items():
                name = module + ".ts"
                content = (self.source / name).read_bytes()
                if hashlib.sha256(content).hexdigest() != digest:
                    raise ValueError("Archived website source mismatch: " + name)
                (dest / name).write_bytes(content)
            (dest / "package.json").write_text('{"type":"module"}', encoding="utf-8")
            (dest / "bridge.mjs").write_text(_BRIDGE, encoding="utf-8")
            proc = subprocess.run([node, "bridge.mjs"], cwd=dest, input=raw, capture_output=True,
                                  timeout=90, env={"PATH": os.defpath})
        if proc.returncode:
            raise RuntimeError("Original website projection failed: " + proc.stderr.decode(errors="replace")[:500])
        return json.loads(proc.stdout)

    def audit_archived_minutes(self, path, expected_sha256):
        """Recompute minutes from original snapshot fields; compare all frozen horizons.

        This is producer/adapter parity, not a performance score against outcomes.
        Do not feed the frozen predictions back as input to the minutes estimator.
        """
        buf = Path(path).read_bytes()
        if hashlib.sha256(buf).hexdigest() != expected_sha256:
            raise ValueError("Website forecast archive checksum mismatch")
        archive = json.loads(gzip.decompress(buf))
        snap = archive["snapshot"]
        target = archive["targetGw"]
        event = next((g for g in snap["gameweeks"] if g["id"] == target), None)
        if (archive["source"] != "prospective-only" or event is None or event["finished"]
                or target != snap["meta"]["nextEventId"] or archive["season"] != snap["meta"]["season"]
                or instant(archive["deadlineAt"]) != instant(event["deadlineTime"])
                or not instant(snap["meta"]["generatedAt"]) == instant(archive["retrievedAt"])
                <= instant(archive["computedAt"]) < instant(archive["deadlineAt"])):
            raise ValueError("Invalid prospective website forecast")
        completed = sum(g["finished"] for g in snap["gameweeks"])
        clubs = {}
        for f in snap["fixtures"]:
            if f["finished"]:
                for team in (f["teamH"], f["teamA"]):
                    clubs[team] = clubs.get(team, 0) + 1
        _ids(snap["players"], "player")
        players = {p["id"]: p for p in snap["players"]}
        cases, expected, keys = [], [], []
        for pred in archive["predictions"]:
            p = players[pred["playerId"]]
            el = {"minutes": p["minutes"], "starts": p["starts"], "status": p["status"],
                  "chance_of_playing_next_round": p["chance"]}
            for g in pred["gameweeks"]:
                ev = g.get("minutesEvidence")
                if ev is None:
                    continue
                for label, played in (("baseline", completed), ("clubAdjusted", clubs[p["teamId"]])):
                    cases.append({"el": el, "completed": played, "offset": g["gw"] - target})
                    expected.append(ev[label])
                    keys.append((p["id"], g["gw"], label))
        if not cases or len(set(keys)) != len(keys):
            raise ValueError("Missing or duplicated website minutes controls")
        results = self._run_original(json.dumps({"kind": "historical-minutes", "cases": cases},
                                                allow_nan=False).encode())
        mismatches = [k for k, actual, want in zip(keys, results, expected, strict=True) if actual != want]
        return {"checked": len(cases), "players": len({k[0] for k in keys}),
                "horizons": len({k[1] for k in keys}), "mismatches": mismatches,
                "season": archive["season"], "gameweek": target, "sha256": expected_sha256}
