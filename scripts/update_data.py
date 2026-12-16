#!/usr/bin/env python3
"""
IDX MarketCap — penarik snapshot pasar.
Mengambil seluruh saham IDX dari TradingView Scanner (endpoint publik yang
dipakai widget screener TradingView), lalu menulis data/*.json yang dibaca
frontend. Hanya stdlib — tanpa dependensi pip. Bila gagal, file lama tidak
disentuh sehingga situs tetap memakai snapshot terakhir yang valid.
"""
import json
import math
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SCAN_URL = "https://scanner.tradingview.com/indonesia/scan?label-product=screener-stock"
GLOBAL_SCAN_URL = "https://scanner.tradingview.com/global/scan"
HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Origin": "https://www.tradingview.com",
    "Referer": "https://www.tradingview.com/",
    "Accept": "application/json",
}
COLUMNS = [
    "name", "description", "close", "change", "volume", "Value.Traded",
    "market_cap_basic", "price_earnings_ttm", "price_book_fq",
    "dividends_yield_current", "dividends_yield", "earnings_per_share_basic_ttm",
    "sector", "industry", "Perf.W", "Perf.1M", "Perf.YTD", "Perf.Y",
    "Recommend.All", "RSI", "price_52_week_high", "price_52_week_low",
    "type", "currency",
]
HISTORY_CAP = 400  # titik riwayat maksimum per emiten


def post_scan_url(url: str, payload: dict, tries: int = 4) -> dict:
    last = None
    for attempt in range(1, tries + 1):
        try:
            req = urllib.request.Request(
                url, data=json.dumps(payload).encode("utf-8"), headers=HEADERS
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            last = exc
            wait = 4 * attempt
            print(f"[retry {attempt}/{tries}] {exc} — tunggu {wait}s", flush=True)
            time.sleep(wait)
    raise RuntimeError(f"Scanner tidak merespons setelah {tries} percobaan ({url}): {last}")


def post_scan(payload: dict, tries: int = 4) -> dict:
    return post_scan_url(SCAN_URL, payload, tries=tries)


def num(value, digits=None):
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, digits) if digits is not None else f


def fetch_stocks() -> list:
    payload = {
        "columns": COLUMNS,
        "filter": [{"left": "type", "operation": "equal", "right": "stock"}],
        "ignore_unknown_fields": True,
        "options": {"lang": "en"},
        "range": [0, 1500],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "markets": ["indonesia"],
        "symbols": {"query": {"types": []}, "tickers": []},
    }
    raw = post_scan(payload)
    total = raw.get("totalCount", 0)
    data = raw.get("data", [])
    if total < 400 or len(data) < 400:
        raise RuntimeError(
            f"Snapshot tidak wajar (totalCount={total}, rows={len(data)}) — batalkan agar data lama tetap dipakai."
        )
    idx = {c: i for i, c in enumerate(COLUMNS)}

    def g(d, col):
        i = idx.get(col)
        return d[i] if i is not None and i < len(d) else None

    rows = []
    for item in data:
        symbol = item.get("s", "")
        if not symbol.startswith("IDX:"):
            continue
        d = item.get("d", [])
        ticker = symbol.split(":", 1)[1]
        if not ticker.isalnum():
            continue
        mc = num(g(d, "market_cap_basic"))
        price = num(g(d, "close"))
        if mc is None and price is None:
            continue
        dy = num(g(d, "dividends_yield_current"), 2)
        if dy is None:
            dy = num(g(d, "dividends_yield"), 2)
        shares = int(mc / price) if mc and price else None
        rows.append({
            "t": ticker,
            "n": g(d, "description") or g(d, "name") or ticker,
            "s": g(d, "sector") or "—",
            "i": g(d, "industry"),
            "p": price,
            "ch": num(g(d, "change"), 2),
            "mc": int(mc) if mc is not None else None,
            "sh": shares,
            "pe": num(g(d, "price_earnings_ttm"), 2),
            "pb": num(g(d, "price_book_fq"), 2),
            "dy": dy,
            "eps": num(g(d, "earnings_per_share_basic_ttm"), 2),
            "vt": int(g(d, "Value.Traded")) if num(g(d, "Value.Traded")) is not None else None,
            "vol": int(g(d, "volume")) if num(g(d, "volume")) is not None else None,
            "pw": num(g(d, "Perf.W"), 2),
            "pm": num(g(d, "Perf.1M"), 2),
            "pytd": num(g(d, "Perf.YTD"), 2),
            "py": num(g(d, "Perf.Y"), 2),
            "rec": num(g(d, "Recommend.All"), 3),
            "rsi": num(g(d, "RSI"), 1),
            "h52": num(g(d, "price_52_week_high")),
            "l52": num(g(d, "price_52_week_low")),
        })
    rows.sort(key=lambda r: (r["mc"] is None, -(r["mc"] or 0)))
    if not any(r["t"] == "BBCA" for r in rows):
        raise RuntimeError("Sanity check gagal: BBCA tidak ditemukan di snapshot.")
    return rows


def fetch_indices() -> dict:
    out = {}
    # 1. Ambil IHSG dari scanner indonesia
    try:
        raw_idx = post_scan(
            {
                "symbols": {"tickers": ["IDX:COMPOSITE"]},
                "columns": ["close", "change"],
            },
            tries=2,
        )
        for item in raw_idx.get("data", []):
            d = item.get("d", [])
            p = num(d[0], 2) if len(d) > 0 else None
            ch = num(d[1], 2) if len(d) > 1 else None
            if p is not None:
                out["ihsg"] = {"p": p, "ch": ch}
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] IHSG gagal diambil: {exc}", flush=True)

    # 2. Ambil USD/IDR dari scanner global TradingView
    try:
        raw_fx = post_scan_url(
            GLOBAL_SCAN_URL,
            {
                "symbols": {"tickers": ["FX_IDC:USDIDR", "OANDA:USDIDR"]},
                "columns": ["close", "change"],
            },
            tries=3,
        )
        for item in raw_fx.get("data", []):
            sym = item.get("s", "")
            d = item.get("d", [])
            p = num(d[0], 2) if len(d) > 0 else None
            ch = num(d[1], 2) if len(d) > 1 else None
            if p is not None and p > 1000:
                out["usdidr"] = {"p": p, "ch": ch}
                if sym == "FX_IDC:USDIDR":
                    break
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] USD/IDR via TradingView gagal: {exc}", flush=True)

    return out


def load_json(path: Path, fallback):
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return fallback


def write_json(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def append_history(history: dict, rows: list, ihsg, day: str) -> dict:
    points = history.setdefault("points", {})
    for r in rows:
        if r["mc"] is None:
            continue
        series = points.setdefault(r["t"], [])
        if series and series[-1][0] == day:
            series[-1][1] = r["mc"]
        else:
            series.append([day, r["mc"]])
        del series[:-HISTORY_CAP]
    if ihsg and ihsg.get("p") is not None:
        series = history.setdefault("ihsg", [])
        if series and series[-1][0] == day:
            series[-1][1] = ihsg["p"]
        else:
            series.append([day, ihsg["p"]])
        del series[:-HISTORY_CAP]
    # buang emiten yang sudah delisting dari riwayat
    live = {r["t"] for r in rows}
    for key in list(points.keys()):
        if key not in live:
            del points[key]
    return history


def valid_rec(val) -> bool:
    return isinstance(val, dict) and val.get("p") is not None


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    generated = now.isoformat(timespec="seconds")
    wib_day = (now + timedelta(hours=7)).date().isoformat()

    print("Mengambil snapshot saham IDX…", flush=True)
    rows = fetch_stocks()
    print(f"OK: {len(rows)} emiten.", flush=True)

    indices = fetch_indices()
    old_meta = load_json(DATA / "meta.json", {})
    ihsg = indices.get("ihsg") if valid_rec(indices.get("ihsg")) else (
        old_meta.get("ihsg") if valid_rec(old_meta.get("ihsg")) else None
    )
    usdidr = indices.get("usdidr") if valid_rec(indices.get("usdidr")) else (
        old_meta.get("usdidr") if valid_rec(old_meta.get("usdidr")) else None
    )

    adv = sum(1 for r in rows if (r["ch"] or 0) > 0 and r["ch"] is not None)
    dec = sum(1 for r in rows if (r["ch"] or 0) < 0 and r["ch"] is not None)
    unc = sum(1 for r in rows if r["ch"] == 0)
    total_mc = sum(r["mc"] or 0 for r in rows)

    history = load_json(DATA / "history.json", {"points": {}, "ihsg": []})
    history = append_history(history, rows, ihsg, wib_day)

    write_json(DATA / "market.json", {
        "generatedAt": generated,
        "source": "TradingView Scanner (IDX)",
        "mode": "live",
        "count": len(rows),
        "rows": rows,
    })
    write_json(DATA / "meta.json", {
        "generatedAt": generated,
        "mode": "live",
        "count": len(rows),
        "ihsg": ihsg,
        "usdidr": usdidr,
        "adv": adv,
        "dec": dec,
        "unc": unc,
        "totalMc": total_mc,
    })
    write_json(DATA / "history.json", history)
    print(f"Selesai. {len(rows)} emiten · IHSG {ihsg} · USD/IDR {usdidr} · total mc {total_mc:,}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"[FATAL] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
