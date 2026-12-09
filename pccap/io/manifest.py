"""Download helper that records every raw file in data/raw/MANIFEST.csv.

Each row holds: file, url, retrieved_utc, sha256, bytes, notes.
"""
from __future__ import annotations

import csv
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
MANIFEST = RAW / "MANIFEST.csv"
FIELDS = ["file", "url", "retrieved_utc", "sha256", "bytes", "notes"]

# SEC asks automated clients to identify themselves. Set PCCAP_USER_AGENT to
# "name contact" before running the SEC loaders.
USER_AGENT = os.environ.get("PCCAP_USER_AGENT", "pccap-capital-model-research/0.1")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _read() -> list[dict]:
    if not MANIFEST.exists():
        return []
    with open(MANIFEST, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write(rows: list[dict]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["file"]))


def record(path: Path, url: str, notes: str = "") -> dict:
    rel = path.resolve().relative_to(RAW.resolve()).as_posix()
    row = {
        "file": rel,
        "url": url,
        "retrieved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sha256": sha256_of(path),
        "bytes": path.stat().st_size,
        "notes": notes,
    }
    rows = [r for r in _read() if r["file"] != rel]
    rows.append(row)
    _write(rows)
    return row


def download(url: str, rel_path: str, notes: str = "", force: bool = False,
             timeout: int = 120) -> Path:
    """Download url to data/raw/<rel_path> (skipped if present) and record it."""
    dest = RAW / rel_path
    if dest.exists() and dest.stat().st_size > 0 and not force:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    resp.raise_for_status()
    dest.write_bytes(resp.content)
    record(dest, url, notes)
    return dest
