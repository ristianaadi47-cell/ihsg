import yfinance as yf
import pandas as pd
import matplotlib
matplotlib.use('Agg') # Penting! Agar bisa jalan di server tanpa layar (headless)
import matplotlib.pyplot as plt
import json
import os
from datetime import datetime

# Daftar Saham Pantauan
WATCHLIST = ["BBCA.JK", "BBRI.JK", "TLKM.JK", "ASII.JK", "ADRO.JK", "GOTO.JK"]

def fetch_data():
    market_data = []
    
    # Pastikan folder ada
    os.makedirs('data', exist_ok=True)
    os.makedirs('reports', exist_ok=True)

    for ticker in WATCHLIST:
        try:
            print(f"🔄 Mengambil data untuk {ticker}...")
            stock = yf.Ticker(ticker)
            
            # Ambil info dengan timeout dan retry implicit
            info = stock.info
            hist = stock.history(period="6mo")
            
            if hist.empty:
                print(f"⚠️ History kosong untuk {ticker}, skip.")
                continue

            current_price = info.get('currentPrice', info.get('regularMarketPrice', 0))
            pe_ratio = info.get('trailingPE', 0) or 0
            pb_ratio = info.get('priceToBook', 0) or 0
            dividend_yield = info.get('dividendYield', 0) or 0
            if dividend_yield: dividend_yield *= 100
            
            # Generate Chart Image
            plt.figure(figsize=(10, 4))
            plt.plot(hist['Close'], color='#3b82f6', linewidth=2)
            plt.title(f"{ticker} Price Movement (6 Months)")
            plt.grid(True, alpha=0.3)
            chart_path = f"reports/{ticker.split('.')[0]}_chart.png"
            plt.savefig(chart_path, dpi=100, bbox_inches='tight')
            plt.close()

            stock_obj = {
                "ticker": ticker.split('.')[0],
                "name": info.get('longName', info.get('shortName', ticker)),
                "price": round(float(current_price), 2),
                "change": round(float(((current_price - info.get('previousClose', current_price)) / max(info.get('previousClose', 1), 1)) * 100), 2),
                "pe": round(float(pe_ratio), 2),
                "pbv": round(float(pb_ratio), 2),
                "dy": round(float(dividend_yield), 2),
                "sector": info.get('sector', 'Unknown'),
                "chart_url": chart_path,
                "last_update": str(datetime.now())
            }
            market_data.append(stock_obj)
            print(f"✅ Success: {ticker}")

        except Exception as e:
            print(f"❌ Gagal mengambil {ticker}: {str(e)}")
            # Jangan stop semua proses kalau 1 saham error
            continue

    # Simpan ke JSON
    output = {"rows": market_data, "updated_at": str(datetime.now())}
    with open('data/market.json', 'w') as f:
        json.dump(output, f, indent=4)
        
    print(f"🚀 Selesai! {len(market_data)} saham berhasil diproses.")

if __name__ == "__main__":
    fetch_data()
