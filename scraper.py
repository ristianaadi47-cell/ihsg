import requests
import json
import os
from datetime import datetime

# Konfigurasi Saham & Indikator
# Kita minta: Harga, Perubahan, PER, PBV, Dividen, RSI(14), Volume
SYMBOLS = ["IDX:BBCA", "IDX:BBRI", "IDX:TLKM", "IDX:ASII", "IDX:ADRO", "IDX:GOTO"]
COLUMNS = [
    "name", "close", "change_abs", "change_abs%|60", 
    "price_earnings_ttm", "price_book_fq", "dividend_yield_recent", 
    "RSI|14", "volume", "sector"
]

def fetch_tradingview_data():
    market_data = []
    
    # Endpoint Widget Screener TradingView (Public)
    url = "https://scanner.tradingview.com/indonesia/scan"
    
    payload = {
        "symbols": {"tickers": SYMBOLS},
        "columns": COLUMNS,
        "filter": [],
        "options": {"lang": "id"}
    }
    
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/json"
    }

    try:
        print("🔄 Mengambil data dari TradingView Scanner...")
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        response.raise_for_status()
        data = response.json()
        
        if 'data' not in data:
            raise ValueError("Format respon TradingView tidak sesuai")

        for item in data['data']:
            d = item.get('d', {})
            ticker_raw = item.get('s', '').replace('IDX:', '')
            
            # Mapping Data ke Format Frontend
            stock_obj = {
                "ticker": ticker_raw,
                "name": d.get(0, ticker_raw),
                "price": round(d.get(1, 0), 2),
                "change": round(d.get(2, 0), 2),
                "change_pct": round(d.get(3, 0), 2),
                "pe": round(d.get(4, 0), 2) if d.get(4) else 0,
                "pbv": round(d.get(5, 0), 2) if d.get(5) else 0,
                "dy": round(d.get(6, 0), 2) if d.get(6) else 0,
                "rsi": round(d.get(7, 50), 2) if d.get(7) else 50,
                "volume": int(d.get(8, 0)),
                "sector": d.get(9, "Unknown"),
                "chart_url": f"https://s3.tradingview.com/snapshots/{ticker_raw[0].lower()}/{ticker_raw.lower()}.png", # Fallback chart URL
                "last_update": str(datetime.now())
            }
            market_data.append(stock_obj)
            
        # Simpan ke JSON
        os.makedirs('data', exist_ok=True)
        output = {"rows": market_data, "source": "TradingView", "updated_at": str(datetime.now())}
        
        with open('data/market.json', 'w') as f:
            json.dump(output, f, indent=4)
            
        print(f"✅ Sukses! {len(market_data)} saham berhasil diambil dari TradingView.")

    except Exception as e:
        print(f"❌ Error saat scraping TradingView: {e}")
        raise

if __name__ == "__main__":
    fetch_tradingview_data()
