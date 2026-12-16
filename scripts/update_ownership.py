#!/usr/bin/env python3
"""
IDX MarketCap — pembaruan bulanan data/ownership.json.
Dijalankan sekali per bulan via GitHub Actions. Bila sumber eksternal tidak
diset atau gagal, file ownership.json yang sudah ada tetap aman dan tidak rusak.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OWN_PATH = DATA / "ownership.json"
SOURCE_URL = os.environ.get("OWNERSHIP_SOURCE_URL", "").strip()


def load_json(path: Path, fallback: dict) -> dict:
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else fallback
    except Exception:  # noqa: BLE001
        return fallback


def write_json(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def validate_payload(obj: dict) -> bool:
    if not isinstance(obj, dict):
        return False
    data = obj.get("data")
    if not isinstance(data, dict) or not data:
        return False
    for ticker, holders in data.items():
        if not isinstance(ticker, str) or not isinstance(holders, list) or not holders:
            return False
        for h in holders:
            if not isinstance(h, dict) or not h.get("h") or h.get("p") is None:
                return False
    return True


def fetch_remote_ownership(url: str):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "IDX-MarketCap-Monthly-Updater/1.0",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    if not validate_payload(raw):
        raise ValueError("Format JSON kepemilikan tidak valid.")
    return raw


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    current = load_json(OWN_PATH, {"asOf": "2025-12-31", "source": "", "data": {}})

    if SOURCE_URL:
        try:
            remote = fetch_remote_ownership(SOURCE_URL)
            merged_data = dict(current.get("data") or {})
            merged_data.update(remote["data"])
            now_wib = datetime.now(timezone.utc) + timedelta(hours=7)
            default_month_end = (now_wib.replace(day=1) - timedelta(days=1)).date().isoformat()
            out = {
                "asOf": remote.get("asOf") or default_month_end,
                "source": remote.get("source") or current.get("source") or "Update bulanan otomatis",
                "data": merged_data,
            }
            write_json(OWN_PATH, out)
            print(f"OK: ownership.json diperbarui ({len(merged_data)} emiten, asOf={out['asOf']}).", flush=True)
            return
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] Gagal ambil sumber ownership eksternal: {exc} — pertahankan data lama.", flush=True)

    if not validate_payload(current):
        print("[warn] ownership.json belum memiliki data valid; tidak ada perubahan ditulis.", flush=True)
        return

    print(f"Mode bulanan: mempertahankan {len(current['data'])} emiten (asOf={current.get('asOf')}).", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"[FATAL] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
