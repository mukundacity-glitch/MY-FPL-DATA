"""Verify the immutable, inactive legacy source inventory without importing it."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

INDEX = "archive_index.json"
ROOT = Path("legacy_benchmarks/v1")
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


def _git_blob(path: Path, size: int) -> str:
    h = hashlib.sha1(f"blob {size}\0".encode(), usedforsecurity=False)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_path(value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("Invalid archive path")
    p = PurePosixPath(value)
    if p.is_absolute() or ".." in p.parts or p.as_posix() != value or value == INDEX:
        raise ValueError("Invalid archive path")
    return value


def verify_archive(repo_root: Path):
    root = Path(repo_root) / ROOT
    if not root.is_dir() or root.is_symlink() or (root / INDEX).is_symlink():
        raise ValueError("Missing or unsafe archive root")
    index = json.loads((root / INDEX).read_bytes())
    if index.get("schema_version") != 1 or index.get("status") != "reference_only":
        raise ValueError("Invalid archive index")
    entries = {}
    for item in index["files"]:
        path = _safe_path(item["path"])
        if (path in entries or type(item["size"]) is not int or item["size"] < 0
                or not isinstance(item["git_blob"], str) or not HEX40.fullmatch(item["git_blob"])):
            raise ValueError("Invalid or duplicate archive index entry")
        entries[path] = item
    if not entries:
        raise ValueError("Empty archive index")
    actual = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Symlink in legacy archive")
        if path.is_file():
            relative = path.relative_to(root).as_posix()
            if relative != INDEX:
                actual.add(relative)
    if set(entries) != actual:
        raise ValueError("Legacy archive inventory mismatch")
    for name, item in entries.items():
        path = root / name
        if path.stat().st_size != item["size"] or _git_blob(path, item["size"]) != item["git_blob"]:
            raise ValueError("Legacy archive blob mismatch: " + name)
    receipt = json.loads((root / "notebooks/source_receipt.json").read_bytes())
    notebooks = receipt["files"]
    if {item["name"] for item in notebooks} != {"DAY2", "DAY3", "WC_FH"} or len(notebooks) != 3:
        raise ValueError("Missing or duplicate notebook source receipt")
    for item in notebooks:
        name = item["name"]
        path = root / "notebooks" / (name + "_source.ipynb")
        if item["destination"] != (ROOT / "notebooks" / path.name).as_posix():
            raise ValueError("Notebook path mismatch")
        raw = path.read_bytes()
        if not HEX64.fullmatch(item["original_sha256"]) or hashlib.sha256(raw).hexdigest() != item["archive_sha256"]:
            raise ValueError("Notebook SHA-256 mismatch: " + name)
        nb = json.loads(raw)
        cells = nb["cells"]
        if len(cells) != item["cells"] or sum(c["cell_type"] == "code" for c in cells) != item["code_cells"]:
            raise ValueError("Notebook cell coverage mismatch: " + name)
        metadata = nb["metadata"]["fpl_vortex_archive"]
        if (metadata["status"] != "reference_only_not_executable" or metadata["original_sha256"] != item["original_sha256"]
                or metadata["removed_embedded_png_count"] != len(item["removed_pngs"])):
            raise ValueError("Notebook provenance mismatch: " + name)
        if any(c.get("outputs") or c.get("metadata") or c.get("execution_count") is not None or c.get("attachments") for c in cells):
            raise ValueError("Stored notebook outputs or metadata are forbidden: " + name)
    return {"status": "verified_reference_only", "files": len(entries), "notebooks": len(notebooks),
            "code_cells": sum(item["code_cells"] for item in notebooks)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    print(json.dumps(verify_archive(args.root), indent=2))


if __name__ == "__main__":
    main()
