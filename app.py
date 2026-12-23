import time, threading, requests
from datetime import datetime
from flask import Flask, jsonify

app = Flask(__name__)

state = {
    "balance": 1000.0, "trades": [], "wins": 0,
    "open": [], "gaps": [],
    "last_check": "Waiting...", "status": "Starting..."
}

def get_json(url):
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
    r.raise_for_status()
    return r.json()

def fetch_all():
    p = {}
    try:
        d = get_json("https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT")
        p["binance"] = float(d["price"])
    except Exception as e: print("Binance fail:", e, flush=True)
    try:
        d = get_json("https://api.bitget.com/api/v2/spot/market/tickers?symbol=BTCUSDT")
        p["bitget"] = float(d["data"][0]["lastPr"])
    except Exception as e: print("Bitget fail:", e, flush=True)
    try:
        d = get_json("https://api.kucoin.com/api/v1/market/stats?symbol=BTC-USDT")
        p["kucoin"] = float(d["data"]["last"])
    except Exception as e: print("Kucoin fail:", e, flush=True)
    try:
        d = get_json("https://api.gateio.ws/api/v4/spot/tickers?currency_pair=BTC_USDT")
        p["gateio"] = float(d[0]["last"])
    except Exception as e: print("Gate.io fail:", e, flush=True)
    try:
        d = get_json("https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT")
        if d.get("data"): p["okx"] = float(d["data"][0]["last"])
    except Exception as e: print("OKX fail:", e, flush=True)
    return p

def watcher():
    print("Watcher started", flush=True)
    while True:
        try:
            state["last_check"] = datetime.now().strftime("%H:%M:%S")
            prices = fetch_all()
            print("Prices:", prices, flush=True)
            state["status"] = f"Checked: {len(prices)} exchanges"
            state["gaps"] = []
            state["open"] = []
            if len(prices) >= 2:
                mn, mx = min(prices.values()), max(prices.values())
                if mn > 0:
                    gap = (mx - mn) / mn * 100
                    state["gaps"] = [{"pair": "BTC/USDT", "gap": round(gap, 3), "low": mn, "high": mx, "prices": prices}]
                    state["open"] = state["gaps"]
        except Exception as e:
            print("Watcher error:", e, flush=True)
            state["status"] = f"Error: {e}"
        time.sleep(30)

threading.Thread(target=watcher, daemon=True).start()

HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nester</title><style>body{font-family:sans-serif;background:#0f172a;color:#fff;padding:20px}.card{background:#1e293b;padding:15px;border-radius:12px;margin-bottom:12px}.big{font-size:32px;font-weight:bold}small{color:#94a3b8}</style></head>
<body><h1>Nester - Paper Trading</h1>
<div class="card"><small>Paper Balance</small><div class="big" id="bal">$1000.00</div></div>
<div class="card">Trades: <b id="trades">0</b> | Wins: <b id="wins">0</b> | Open: <b id="open">0 / 5</b></div>
<div class="card">Last Check: <b id="last">Waiting...</b><br><small id="status"></small><div id="gaps"></div></div>
<script>async function load(){try{let r=await fetch('/api/state');let s=await r.json();
document.getElementById('bal').innerText='$'+Number(s.balance).toFixed(2);
document.getElementById('trades').innerText=(s.trades||[]).length;
document.getElementById('wins').innerText=s.wins||0;
document.getElementById('open').innerText=(s.open||[]).length+' / 5';
document.getElementById('last').innerText=s.last_check||'Waiting...';
document.getElementById('status').innerText=s.status||'';
document.getElementById('gaps').innerText=JSON.stringify(s.gaps||[]);}catch(e){}}
load();setInterval(load,5000);</script></body></html>"""

@app.route("/")
def home(): return HTML

@app.route("/api/state")
def api_state(): return jsonify(state)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
