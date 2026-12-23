import time, threading, requests, traceback
from datetime import datetime
from flask import Flask, jsonify

app = Flask(__name__)

state = {
    "balance": 1000.0,
    "trades": [],
    "wins": 0,
    "losses": 0,
    "open": [],
    "gaps": [],
    "last_check": "Waiting...",
    "status": "Starting...",
}

HEADERS = {"User-Agent": "Mozilla/5.0"}

def get_json(url, timeout=6):
    r = requests.get(url, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    return r.json()

def fetch_binance():
    try:
        d = get_json("https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT")
        return {"binance": float(d["price"])}
    except Exception as e:
        print("Binance fail:", e, flush=True)
        return {}

def fetch_bybit():
    for url in [
        "https://api.bybit.com/v5/market/tickers?category=spot&symbol=BTCUSDT",
        "https://api.bytick.com/v5/market/tickers?category=spot&symbol=BTCUSDT",
    ]:
        try:
            d = get_json(url)
            p = d["result"]["list"][0]["lastPrice"]
            return {"bybit": float(p)}
        except Exception as e:
            print("Bybit fail:", url, e, flush=True)
            continue
    return {}

def fetch_bitget():
    try:
        d = get_json("https://api.bitget.com/api/v2/spot/market/tickers?symbol=BTCUSDT")
        p = d["data"][0]["lastPr"]
        return {"bitget": float(p)}
    except Exception as e:
        print("Bitget fail:", e, flush=True)
        return {}

def fetch_kucoin():
    try:
        d = get_json("https://api.kucoin.com/api/v1/market/stats?symbol=BTC-USDT")
        p = d["data"]["last"]
        return {"kucoin": float(p)}
    except Exception as e:
        print("Kucoin fail:", e, flush=True)
        return {}

def fetch_gateio():
    try:
        d = get_json("https://api.gateio.ws/api/v4/spot/tickers?currency_pair=BTC_USDT")
        p = d[0]["last"]
        return {"gateio": float(p)}
    except Exception as e:
        print("Gate.io fail:", e, flush=True)
        return {}

def fetch_okx():
    try:
        d = get_json("https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT")
        p = d["data"][0]["last"]
        return {"okx": float(p)}
    except Exception as e:
        print("OKX fail:", e, flush=True)
        return {}

def fetch_all():
    prices = {}
    for f in [fetch_binance, fetch_bybit, fetch_bitget, fetch_kucoin, fetch_gateio, fetch_okx]:
        try:
            prices.update(f())
        except Exception as e:
            print("fetch_all error:", e, flush=True)
    return prices

def watcher():
    print("Watcher started", flush=True)
    while True:
        try:
            state["last_check"] = datetime.now().strftime("%H:%M:%S")
            state["status"] = "Checking..."
            prices = fetch_all()
            print("Watcher prices:", prices, flush=True)
            state["status"] = f"Checked: {len(prices)} exchanges"
            gaps = []
            if len(prices) >= 2:
                mn = min(prices.values())
                mx = max(prices.values())
                gap_pct = (mx - mn) / mn * 100
                gaps.append({"pair": "BTC/USDT", "gap": round(gap_pct, 3), "low": mn, "high": mx, "prices": prices})
            state["gaps"] = gaps
            state["open"] = gaps
        except Exception as e:
            print("Watcher error:", e, flush=True)
            traceback.print_exc()
            state["status"] = f"Watcher error: {e}"
        time.sleep(30)

threading.Thread(target=watcher, daemon=True).start()

HTML = """
<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nester</title>
<style>body{font-family:sans-serif;background:#0f172a;color:white;padding:20px} .card{background:#1e293b;padding:15px;border-radius:12px;margin-bottom:12px} h1{font-size:22px} .big{font-size:32px;font-weight:bold} small{color:#94a3b8}</style>
</head><body>
<h1>Nester - Paper Trading</h1>
<div class="card"><small>Paper Balance</small><div class="big" id="bal">$1000.00</div></div>
<div class="card">Trades: <b id="trades">0</b> | Wins: <b id="wins">0</b> | Profit: <b id="profit">$0</b><br>Open: <b id="open">0 / 6</b></div>
<div class="card">Last Check: <b id="last">Waiting...</b><br><small id="status"></small><div id="gaps"></div></div>
<script>
async function load(){
  try{
    let r = await fetch('/api/state'); let s = await r.json();
    document.getElementById('bal').innerText = '$' + Number(s.balance||1000).toFixed(2);
    document.getElementById('trades').innerText = (s.trades||[]).length;
    document.getElementById('wins').innerText = s.wins||0;
    document.getElementById('open').innerText = (s.open||[]).length + ' / 6';
    document.getElementById('last').innerText = s.last_check||'Waiting...';
    document.getElementById('status').innerText = s.status||'';
    document.getElementById('gaps').innerText = JSON.stringify(s.gaps||[]);
  }catch(e){}
}
load(); setInterval(load, 5000);
</script></body></html>
"""

@app.route("/")
def home():
    return HTML

@app.route("/api/state")
def api_state():
    return jsonify(state)

@app.route("/health")
def health():
    return jsonify({"ok": True, "last_check": state["last_check"]})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
