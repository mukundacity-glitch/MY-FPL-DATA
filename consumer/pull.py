"""Fetch a private, verified MY-FPL-DATA snapshot for a consumer job."""
import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import tempfile
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
REPOSITORY = "mukundacity-glitch/MY-FPL-DATA"
CATALOG = json.loads((ROOT / "consumer.json").read_text())
API = "https://api.github.com/repos/" + REPOSITORY
MAX_BODY = 32 * 1024 * 1024
PRIVATE_ONLY = {"fixtures_research", "workbook_review"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def strict_json(content):
    def bad_constant(value):
        raise ValueError(f"Non-finite JSON token {value}")
    return json.loads(content, parse_constant=bad_constant)


def requester(token):
    opener = build_opener(NoRedirect())
    def get(path):
        req = Request(API + path, headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "fpl-vortex-snapshot-reader/1",
        })
        try:
            with opener.open(req, timeout=25) as response:
                body = response.read(MAX_BODY + 1)
        except HTTPError as exc:
            raise ValueError(f"GitHub returned HTTP {exc.code}; check authorized read access and ref") from None
        if len(body) > MAX_BODY:
            raise ValueError("GitHub response exceeded size limit")
        return strict_json(body)
    return get


def file_at(get, sha, path):
    row = get("/contents/" + quote(path, safe="/") + "?ref=" + sha)
    if row.get("path") != path or row.get("type") != "file" or row.get("encoding") != "base64":
        raise ValueError(f"GitHub did not return file bytes for {path}")
    content = base64.b64decode("".join(row["content"].split()), validate=True)
    blob = hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
    if row.get("size") != len(content) or row.get("sha") != blob:
        raise ValueError(f"Git blob identity mismatch: {path}")
    return content


def stamp(value):
    if not isinstance(value, str):
        raise ValueError("Timestamp is missing")
    date = datetime.fromisoformat(value.replace("Z","+00:00"))
    if date.utcoffset() is None:
        raise ValueError("Timezone required")
    return date


def validate_payload(file, contents, policy, season, target_gw, now, age, *, allow_retain=True):
    product = policy["file"]
    with gzip.GzipFile(fileobj=io.BytesIO(file)) if product.endswith(".gz") else io.BytesIO(file) as stream:
        raw = stream.read(MAX_BODY + 1)
    if len(raw) > MAX_BODY:
        raise ValueError(f"Data expands beyond size limit: {product}")
    bundle = strict_json(raw)
    meta = bundle["metadata"]
    if type(meta["schema_version"]) is not type(policy["schema"]) or meta["schema_version"] != policy["schema"]:
        raise ValueError(f"Unexpected product schema: {product}")
    if meta["season"] != season or not bundle[policy["root"]]:
        raise ValueError(f"Wrong season or empty payload: {product}")
    generated = stamp(meta["generated_at"])
    if generated > now + timedelta(minutes=5):
        raise ValueError(f"Stale or future-dated snapshot: {product}")
    if now - generated > age and not allow_retain:
        raise ValueError(f"Stale or future-dated snapshot: {product}")
    receipt = policy.get("receipt")
    if receipt:
        rc = strict_json(contents[receipt])
        k = "json_sha256" if policy["use"] == "private_research_only" else "bundle_sha256"
        if (rc["season"], rc["generated_at"], rc["schema_version"]) != (season, meta["generated_at"], meta["schema_version"]):
            raise ValueError("Receipt metadata does not match snapshot")
        if (hashlib.sha256(file).hexdigest(), hashlib.sha256(raw).hexdigest()) != (rc["gzip_sha256"], rc[k]):
            raise ValueError("Receipt hashes do not match snapshot")
    target_name = "start_gameweek" if "start_gameweek" in meta else "next_gameweek"
    if target_gw is not None and target_name in meta and meta[target_name] != target_gw:
        raise ValueError("Snapshot target does not match requested gameweek")
    if policy["use"] == "private_research_only":
        if target_gw is None or meta["production_release_enabled"] is not False or stamp(meta["target_deadline"]) <= now:
            raise ValueError("Research requires the explicit target GW and a pre-deadline snapshot")
        if rc["start_gameweek"] != target_gw or rc["target_deadline"] != meta["target_deadline"]:
            raise ValueError("Forecast target/deadline conflicts with its receipt")
    if policy["use"] == "private_workbook_review_and_research_only":
        if target_gw is None or meta["production_release_enabled"] is not False:
            raise ValueError("Workbook review requires explicit target GW and research-only state")
    if policy.get("csv"):
        rows = list(csv.DictReader(io.StringIO(contents[policy["csv"]].decode("utf-8-sig"))))
        identities = [str(t["team_id"]) for t in bundle["teams"]]
        expected = {(i,v) for i in identities for v in ("all","home","away")}
        actual = {(r["team_id"],r["venue"]) for r in rows}
        if len(identities) != len(set(identities)) or len(rows) != len(expected) or actual != expected:
            raise ValueError("Club JSON/CSV view count differs")
    return meta


def pull(get, names, output, season, target_gw=None, allow_research=False, now=None, fixed_sha=None,
         allow_retain=True):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", season):
        raise ValueError("Expected season must be YYYY-YY")
    if target_gw is not None and not 1 <= target_gw <= 38:
        raise ValueError("Expected gameweek must be 1–38")
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output directory; prior snapshots are never overwritten")
    names = list(dict.fromkeys(names))
    if set(names) & PRIVATE_ONLY and not allow_research:
        raise ValueError("Research or workbook review requires --allow-research")
    now = now or datetime.now(timezone.utc)
    scope = CATALOG["snapshots"]
    if fixed_sha is not None and not re.fullmatch(r"[0-9a-f]{40}", fixed_sha):
        raise ValueError("Invalid fixed commit")
    # Freeze one commit for this entire pull, including every receipt.
    sha = fixed_sha or get("/branches/" + quote(scope["ref"],safe="/"))["commit"]["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid snapshot commit")
    products = {}
    files = {}
    for name in names:
        policy = scope["products"][name]
        paths = [policy[k] for k in ("file","receipt","csv") if k in policy]
        content = {path:file_at(get,sha,path) for path in paths}
        meta = validate_payload(content[policy["file"]],content,policy,season,target_gw,now,timedelta(hours=scope["maximum_age_hours"]),allow_retain=allow_retain)
        products[name] = {"schema":policy["schema"],"use":policy["use"],"generated_at":meta["generated_at"],"paths":paths}
        generated = stamp(meta["generated_at"])
        if now - generated > timedelta(hours=scope["maximum_age_hours"]):
            products[name]["freshness"] = dict(status="partial", code="STALE_EDITION",
                                               retained=True, current=False,
                                               reason="retaining_last_verified_snapshot")
        files.update(content)
    receipt = {"repository":REPOSITORY,"commit":sha,"season":season,"expected_gameweek":target_gw,
               "products":products,"sha256":{p:hashlib.sha256(b).hexdigest() for p,b in files.items()}}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".fpl-vortex-", dir=output.parent) as staging:
        stage = Path(staging) / "snapshot"
        for path, data in files.items():
            dst = stage / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
        (stage / "snapshot-lock.json").write_text(json.dumps(receipt,indent=2)+"\n")
        stage.rename(output)
    return receipt


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--product", action="append", required=True, choices=CATALOG["snapshots"]["products"])
    cli.add_argument("--season",required=True)
    cli.add_argument("--gameweek",type=int)
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--commit", help="Optional exact snapshot commit, still subject to freshness")
    cli.add_argument("--allow-research",action="store_true")
    args = cli.parse_args()
    token = os.environ.get("FPL_DATA_READ_TOKEN")
    if not token:
        cli.error("Set FPL_DATA_READ_TOKEN using authorized MY-FPL-DATA Contents: Read access")
    try:
        lock = pull(requester(token),args.product,args.output,args.season,args.gameweek,args.allow_research,fixed_sha=args.commit)
    except (ValueError, OSError, KeyError, TypeError, EOFError) as exc:
        cli.error(str(exc))
    print(json.dumps(lock,indent=2))


if __name__ == "__main__":
    main()
