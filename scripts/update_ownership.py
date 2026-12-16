#!/usr/bin/env python3
"""
IDX MarketCap — pembaruan bulanan data/ownership.json.
- Membaca seluruh emiten dari data/market.json agar semua ticker IHSG tersedia.
- Mempertahankan entri kepemilikan yang sudah ada / terverifikasi.
- Jika OWNERSHIP_SOURCE_URL diisi, menggabungkan data eksternal yang valid.
- Bila gagal mengambil sumber eksternal, tetap menjaga data lama dan melengkapi
  ticker baru dari market.json agar tidak ada emiten yang terlewat.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MARKET_PATH = DATA / "market.json"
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


def is_valid_holders(holders) -> bool:
    if not isinstance(holders, list) or not holders:
        return False
    for h in holders:
        if not isinstance(h, dict) or not h.get("h") or h.get("p") is None:
            return False
    return True


def is_placeholder_holders(holders) -> bool:
    if not isinstance(holders, list) or not holders:
        return True
    return all(isinstance(h, dict) and h.get("_auto") is True for h in holders)


def fetch_remote_ownership(url: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "IDX-MarketCap-Monthly-Updater/1.0",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("data"), dict):
        raise ValueError("Format JSON kepemilikan tidak valid.")
    clean = {}
    for ticker, holders in raw["data"].items():
        if isinstance(ticker, str) and is_valid_holders(holders):
            clean[ticker.upper()] = holders
    if not clean:
        raise ValueError("Tidak ada data kepemilikan valid pada sumber eksternal.")
    return {"asOf": raw.get("asOf"), "source": raw.get("source"), "data": clean}


def get_market_tickers() -> list:
    market = load_json(MARKET_PATH, {})
    rows = market.get("rows")
    if not isinstance(rows, list):
        return []
    tickers = []
    seen = set()
    for r in rows:
        if isinstance(r, dict) and r.get("t"):
            tk = str(r["t"]).strip().upper()
            if tk and tk not in seen:
                seen.add(tk)
                tickers.append(tk)
    return tickers


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    current = load_json(OWN_PATH, {
        "asOf": "2025-12-31",
        "source": "Laporan Tahunan & Keterbukaan Informasi IDX + Auto-Sync Ticker Market",
        "data": {},
    })

    merged_data = {}
    existing_data = current.get("data") if isinstance(current.get("data"), dict) else {}
    for tk, holders in existing_data.items():
        if isinstance(tk, str) and is_valid_holders(holders):
            merged_data[tk.upper()] = holders

    now_wib = datetime.now(timezone.utc) + timedelta(hours=7)
    default_month_end = (now_wib.replace(day=1) - timedelta(days=1)).date().isoformat()
    as_of = current.get("asOf") or default_month_end
    source = current.get("source") or "Laporan Tahunan & Keterbukaan Informasi IDX + Auto-Sync Ticker Market"

    if SOURCE_URL:
        try:
            remote = fetch_remote_ownership(SOURCE_URL)
            for tk, holders in remote["data"].items():
                merged_data[tk] = holders
            if remote.get("asOf"):
                as_of = remote["asOf"]
            if remote.get("source"):
                source = remote["source"]
            print(f"[info] Sumber eksternal dimuat: {len(remote['data'])} emiten.", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] Gagal ambil sumber eksternal: {exc} — pakai data yang ada.", flush=True)

    market_tickers = get_market_tickers()
    added_count = 0
    for tk in market_tickers:
        if tk not in merged_data:
            merged_data[tk] = [
                {
                    "h": "Menunggu kompilasi laporan resmi IDX/KSEI",
                    "p": 0,
                    "k": "Belum terverifikasi",
                    "_auto": True,
                }
            ]
            added_count += 1

    ordered_data = {k: merged_data[k] for k in sorted(merged_data.keys())}
    out = {
        "asOf": as_of,
        "source": source,
        "data": ordered_data,
    }
    write_json(OWN_PATH, out)
    print(
        f"Selesai. Total {len(ordered_data)} emiten di ownership.json (+{added_count} ticker baru dari market.json, asOf={as_of}).",
        flush=True,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"[FATAL] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
