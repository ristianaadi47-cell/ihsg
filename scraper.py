import yfinance as yf
import pandas as pd
import matplotlib.pyplot as plt
import json
import os
from datetime import datetime

# Daftar Saham Pantauan
WATCHLIST = ["BBCA.JK", "BBRI.JK", "TLKM.JK", "ASII.JK", "ADRO.JK", "GOTO.JK"]

def fetch_data():
    market_data = []
    
    # Pastikan folder ada
    if not os.path.exists('data'): os.makedirs('data')
    if not os.path.exists('reports'): os.makedirs('reports')

    for ticker in WATCHLIST:
        try:
            stock = yf.Ticker(ticker)
            info = stock.info
            hist = stock.history(period="6mo")
            
            # 1. Ambil Data Fundamental Real
            current_price = info.get('currentPrice', 0)
            pe_ratio = info.get('trailingPE', 0)
            pb_ratio = info.get('priceToBook', 0)
            dividend_yield = info.get('dividendYield', 0)
            if dividend_yield: dividend_yield *= 100 # Convert to percent
            
            # 2. Generate Chart Image (Real Grafik)
            plt.figure(figsize=(10, 4))
            plt.plot(hist['Close'], color='#3b82f6', linewidth=2)
            plt.title(f"{ticker} Price Movement (6 Months)")
            plt.grid(True, alpha=0.3)
            chart_path = f"reports/{ticker.split('.')[0]}_chart.png"
            plt.savefig(chart_path)
            plt.close()

            # 3. Simpan Link Laporan Keuangan (Contoh Logic)
            # Di real-world, kita bisa scrape link PDF dari idx.co.id tapi rumit.
            # Kita simpan metadata saja dulu.
            
            stock_obj = {
                "ticker": ticker.split('.')[0],
                "name": info.get('longName', ticker),
                "price": round(current_price, 2),
                "change": round(((current_price - info.get('previousClose', 1)) / info.get('previousClose', 1)) * 100, 2),
                "pe": round(pe_ratio, 2) if pe_ratio else 0,
                "pbv": round(pb_ratio, 2) if pb_ratio else 0,
                "dy": round(dividend_yield, 2) if dividend_yield else 0,
                "sector": info.get('sector', 'Unknown'),
                "chart_url": chart_path,
                "last_update": str(datetime.now())
            }
            market_data.append(stock_obj)
            print(f"✅ Success: {ticker}")

        except Exception as e:
            print(f"❌ Error on {ticker}: {e}")

    # Simpan ke JSON untuk dibaca HTML
    with open('data/market.json', 'w') as f:
        json.dump({"rows": market_data}, f, indent=4)
    print("🚀 Data updated successfully!")

if __name__ == "__main__":
    fetch_data()
