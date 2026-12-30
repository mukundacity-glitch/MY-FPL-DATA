"""Offline Phase 1 tools; no provider reads, uploads, workflow runs, or promotion."""
import argparse
import json
from pathlib import Path

from .adapters.fdr_archive import run_archived_fdr
from .contracts.shared_bundle import shared_manifest
from .adapters.wcfh_research import run_fixture_squad
from .publishing.bundle import export_bundle, verify_bundle
from .publishing.team_shadow import export_archived_team


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("fdr", "wc-fh"):
        entry = commands.add_parser(name)
        entry.add_argument("--root", type=Path, default=Path.cwd())
        entry.add_argument("--archive", type=Path, required=True)
        entry.add_argument("--sha256", required=True)
    contract = commands.add_parser("shared-contract")
    contract.add_argument("--root", type=Path, default=Path.cwd())
    team = commands.add_parser("team-bundle")
    team.add_argument("--root", type=Path, default=Path.cwd())
    team.add_argument("--archive", type=Path, required=True)
    team.add_argument("--sha256", required=True)
    team.add_argument("--output", type=Path, required=True)
    export = commands.add_parser("export")
    export.add_argument("--snapshot", type=Path, required=True)
    export.add_argument("--schema", type=Path, required=True)
    export.add_argument("--output", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--schema", type=Path, required=True)
    verify.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command in ("fdr", "wc-fh"):
        run = run_archived_fdr if args.command == "fdr" else run_fixture_squad
        result = run(args.root, args.archive, expected_sha256=args.sha256)
    elif args.command == "shared-contract":
        result = shared_manifest(args.root)
    elif args.command == "team-bundle":
        result = {"bundle": str(export_archived_team(args.root, args.archive, args.sha256, args.output))}
    else:
        schema = json.loads(args.schema.read_bytes())
        if args.command == "export":
            snapshot = json.loads(args.snapshot.read_bytes())
            result = {"bundle": str(export_bundle(snapshot, schema, args.output))}
        else:
            snapshot = verify_bundle(args.bundle, schema)
            result = {"snapshot_id": snapshot["snapshot_id"], "snapshot_sha256": args.bundle.name, "verified": True}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
