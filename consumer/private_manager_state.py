"""Read authenticated FPL state only; no writes, secrets in output, or public fallback."""
import hashlib
import json
import os
from datetime import datetime, timezone
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import URLError
from verify_forecast import validate
from fpl_vortex_core.decision_engine.planner import require, integer
from fpl_vortex_core.benchmark.transfer_replay import selling_price

API="https://fantasy.premierleague.com/api/"
CHIPS={"wildcard":"wildcard","freehit":"free_hit","bboost":"bench_boost","3xc":"triple_captain"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def get(route, cookie=None):
    headers={"User-Agent":"FPL VORTEX private planner","Cache-Control":"no-cache"}
    if cookie:
        headers["Cookie"]=cookie
    try:
        with build_opener(NoRedirect()).open(Request(API+route,headers=headers),timeout=25) as r:
            require(r.status==200,"Unexpected official response")
            data=r.read(20_000_001)
            require(len(data)<=20_000_000,"Official response too large")
            return json.loads(data)
    except (URLError,OSError,ValueError):
        raise ValueError("Official FPL authenticated data unavailable") from None


def capture(directory, manager_id, *, season, gameweek, deadline, load=get, cookie=None):
    receipt=validate(directory,season=season,gameweek=gameweek,deadline=deadline)
    raw=(directory/"current-predictions.json").read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    require(digest==receipt["forecast_sha256"],"Forecast changed after validation")
    doc=json.loads(raw)
    integer(manager_id,1)
    require(isinstance(cookie,str) and bool(cookie.strip()),"FPL_SESSION_COOKIE required")
    boot=load("bootstrap-static/")
    upcoming=[e for e in boot["events"] if e["is_next"]]
    require(len(upcoming)==1 and upcoming[0]["id"]==gameweek
            and datetime.fromisoformat(upcoming[0]["deadline_time"].replace("Z","+00:00"))==deadline,
            "Official gameweek or deadline changed")
    live={p["id"]:p for p in boot["elements"]}
    require(len(live)==len(boot["elements"]),"Duplicate official roster")
    for p in doc["roster"]:
        q=live.get(p["player_id"])
        require(q is not None and (q["code"],q["team"],q["now_cost"],q["status"],
                q.get("chance_of_playing_next_round"))==
                (p["player_code"],p["team_id"],round(p["price"]*10),p["status"],
                p.get("chance_of_playing_next_round")),
                "Market or availability changed; refresh canonical edition")
    entry=load(f"entry/{manager_id}/")
    require(entry["id"]==manager_id,"Manager identity mismatch")
    history=load(f"entry/{manager_id}/history/")
    private=load(f"my-team/{manager_id}/",cookie)
    t=private["transfers"]
    # The planner's state machine starts before any current-round transfer.
    # A mid-round or active-chip state requires separate cost/commitment handling.
    require(t["made"]==0 and type(t["made"]) is int and t["limit"] is not None,
            "Already-made transfers or unlimited allowance not supported")
    ft=integer(t["limit"],1,5); bank=integer(t["bank"],0)
    picks=private["picks"]
    require(len(picks)==15 and len({p["element"] for p in picks})==15,"Invalid squad")
    owned=[]
    for p in picks:
        i=integer(p["element"],1); bought=integer(p["purchase_price"],1)
        require(selling_price(bought,live[i]["now_cost"])==p["selling_price"],
                "Selling price mismatch")
        owned.append([i,bought])
    used=[]
    for c in history["chips"]:
        require(c["name"] in CHIPS,"Unknown historical chip")
        g=integer(c["event"],1,gameweek-1)
        used.append(dict(gameweek=g,chip=CHIPS[c["name"]]))
    expected={c for name,c in CHIPS.items()
              if not any(x["chip"]==c and (x["gameweek"]>=20)==(gameweek>=20) for x in used)}
    inventory=private["chips"]
    require(bool(inventory) and not any(c["status_for_entry"]=="active" for c in inventory),
            "Active or missing chip inventory")
    available={CHIPS[c["name"]] for c in inventory
               if c["status_for_entry"]=="available" and c["name"] in CHIPS}
    # FH can be unavailable in the week following a FH despite a new half.
    if any(x["chip"]=="free_hit" and x["gameweek"]==gameweek-1 for x in used):
        expected.discard("free_hit")
    require(available==expected,"Chip inventory differs from verified history")
    require(datetime.now(timezone.utc)<deadline,"Deadline passed")
    return dict(season=season,gameweek=gameweek,forecast_sha256=digest,
                state_source="caller_verified_private_state",squad=owned,
                bank_tenths=bank,free_transfers=ft,used_chips=used,
                checked_at=datetime.now(timezone.utc).isoformat(),
                authentication="official_my_team_read_only")
