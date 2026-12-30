"""Public-domain OpenFootball results normalized as a portable outcomes warehouse."""
from collections import Counter
from contextlib import closing
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

from ..benchmark.fdr_cycle import _write_once, canonical

SEASONS = tuple(f"{y}-{(y+1)%100:02}" for y in range(2016,2026))
PROVIDER = "OpenFootball football.json"
LICENSE = "public domain per publisher"
# Only explicit provider spelling changes are admitted; no fuzzy joins.
ALIASES = {
    "AFC Bournemouth": "Bournemouth", "Brighton & Hove Albion": "Brighton and Hove Albion",
    "Brighton and Hove Albion FC": "Brighton and Hove Albion",
    "Wolverhampton Wanderers": "Wolverhampton", "Newcastle Utd": "Newcastle United",
    "Manchester Utd": "Manchester United", "Man United": "Manchester United",
    "Man City": "Manchester City", "Tottenham": "Tottenham Hotspur",
    "West Bromwich Albion": "West Bromwich Albion", "Sheffield Utd": "Sheffield United",
    "Nott'm Forest": "Nottingham Forest",
}


def club_id(label):
    if not isinstance(label,str) or not label.strip():
        raise ValueError("Invalid club name")
    explicit = label.strip()
    if explicit.endswith(" FC"):
        explicit = explicit[:-3]
    if explicit == "Sunderland AFC":
        explicit = "Sunderland"
    visible=ALIASES.get(explicit,explicit)
    key=unicodedata.normalize("NFKD",visible).encode("ascii","ignore").decode().lower()
    ident=re.sub(r"[^a-z0-9]+","-",key).strip("-")
    if not ident:
        raise ValueError("Missing normalized club identity")
    return ident,visible


def normalize(source, pins):
    """Archive final goals and match day only, never backfill historical forecasts."""
    source=Path(source)
    if (pins["provider"]!=PROVIDER or pins["license_verified"]!=LICENSE
            or set(pins["seasons"])!=set(SEASONS) or not re.fullmatch("[0-9a-f]{40}",pins["commit"])):
        raise ValueError("Missing allowed public-domain source manifest")
    rows, names = [], {}
    for season in SEASONS:
        raw=(source/(season+".json")).read_bytes()
        expected=pins["seasons"][season]
        if (sha256(raw).hexdigest()!=expected["sha256"] or expected["match_count"]!=380):
            raise ValueError("Unequal pinned OpenFootball bytes or match count")
        parsed=json.loads(raw)
        if not parsed["name"].endswith(season.replace("-","/")) or len(parsed["matches"])!=380:
            raise ValueError("Wrong league season or incomplete results")
        year=int(season[:4])
        matches=[]
        for m in parsed["matches"]:
            day=date.fromisoformat(m["date"])
            if not date(year,7,1)<=day<date(year+1,8,1):
                raise ValueError("Fixture date outside season")
            home, hname = club_id(m["team1"])
            away, aname = club_id(m["team2"])
            for key,shown in ((home,hname),(away,aname)):
                if key in names and names[key]!=shown:
                    raise ValueError("Ambiguous normalized club alias")
                names[key]=shown
            score=m["score"]["ft"] if isinstance(m["score"],dict) else m["score"]
            if home==away or len(score)!=2 or any(type(g) is not int or g<0 for g in score):
                raise ValueError("Invalid final football result")
            matches.append(dict(season=season,competition="eng-premier-league",date_local=day.isoformat(),
                              fixture_id=f"{season}/{home}/{away}",home_club_id=home,away_club_id=away,
                              home_goals=score[0],away_goals=score[1]))
        home,away=(Counter(m[k] for m in matches) for k in ("home_club_id","away_club_id"))
        if (len(home)!=20 or home!=away or set(home.values())!={19}
                or len({m["fixture_id"] for m in matches})!=380):
            raise ValueError("Invalid or incomplete Premier League double round-robin")
        rows.extend(matches)
    return dict(metadata=dict(schema_version="openfootball-outcomes-v1",source=pins,
                  date_semantics="local match day; no kickoff timestamp or historical deadline evidence",
                  usage="team_outcomes_and_date_ordered_research_only",
                  no_player_data=True,production_release_enabled=False),
                clubs=[dict(club_id=k,name=v) for k,v in sorted(names.items())],
                fixtures=sorted(rows,key=lambda d:(d["date_local"],d["fixture_id"])))


def export_archive(source, pins, archive):
    doc=normalize(source,pins)
    raw=gzip.compress(canonical(doc),mtime=0)
    _write_once(Path(archive),raw)
    result=read_archive(archive,expected_sha256=sha256(raw).hexdigest())
    if result!=doc:
        raise ValueError("OpenFootball archive did not round-trip")
    return dict(sha256=sha256(raw).hexdigest(),seasons=len(SEASONS),fixtures=len(doc["fixtures"]),clubs=len(doc["clubs"]))


def read_archive(archive, *, expected_sha256):
    data=Path(archive).read_bytes()
    if sha256(data).hexdigest()!=expected_sha256:
        raise ValueError("Wrong historical warehouse checksum")
    doc=json.loads(gzip.decompress(data))
    if doc["metadata"]["schema_version"]!="openfootball-outcomes-v1" or doc["metadata"]["production_release_enabled"] is not False:
        raise ValueError("Wrong historical warehouse profile")
    return doc


def create_sqlite(archive, db_filename, *, expected_sha256):
    """Create normalized clubs/fixtures/lineage tables from the verified offline copy."""
    import os
    from tempfile import TemporaryDirectory
    doc=read_archive(archive,expected_sha256=expected_sha256)
    db_filename=Path(db_filename)
    db_filename.parent.mkdir(parents=True,exist_ok=True)
    if db_filename.exists() or db_filename.is_symlink():
        raise FileExistsError("Refusing to replace historical warehouse")
    with TemporaryDirectory(dir=db_filename.parent) as tmp:
        staged=Path(tmp)/"db"
        with closing(sqlite3.connect(staged)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript("""
            CREATE TABLE clubs (club_id TEXT PRIMARY KEY, name TEXT NOT NULL) STRICT;
            CREATE TABLE fixtures (fixture_id TEXT PRIMARY KEY, season TEXT NOT NULL, competition TEXT NOT NULL,
               date_local TEXT NOT NULL, home_club_id TEXT NOT NULL REFERENCES clubs,
               away_club_id TEXT NOT NULL REFERENCES clubs, home_goals INTEGER NOT NULL CHECK(home_goals>=0),
               away_goals INTEGER NOT NULL CHECK(away_goals>=0), CHECK(home_club_id<>away_club_id)) STRICT;
            CREATE INDEX fixtures_by_season_day ON fixtures (season,date_local);
            CREATE TABLE provenance (archive_sha256 TEXT PRIMARY KEY, metadata_json TEXT NOT NULL) STRICT;
            """)
            db.executemany("INSERT INTO clubs VALUES (:club_id,:name)",doc["clubs"])
            db.executemany("""INSERT INTO fixtures VALUES (:fixture_id,:season,:competition,:date_local,
                            :home_club_id,:away_club_id,:home_goals,:away_goals)""",doc["fixtures"])
            db.execute("INSERT INTO provenance VALUES (?,?)",(expected_sha256,canonical(doc["metadata"]).decode()))
        os.link(staged,db_filename)
    return db_filename


if __name__=="__main__":
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source",required=True)
    cli.add_argument("--pins",type=Path,required=True)
    cli.add_argument("--output",required=True)
    args=cli.parse_args()
    print(json.dumps(export_archive(args.source,json.loads(args.pins.read_bytes()),args.output),sort_keys=True))
