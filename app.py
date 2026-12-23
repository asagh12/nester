import time, threading, requests
from datetime import datetime
from flask import Flask, jsonify
from concurrent.futures import ThreadPoolExecutor, as_completed

app = Flask(__name__)

state = {
    "balance": 1000.0, "trades": [], "wins": 0,
    "open": [], "gaps": [],
    "last_check": "Waiting...", "status": "Starting..."
}

_watcher_started = False
_watcher_lock = threading.Lock()

def one_fetch(name, url, parse):
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
        r.raise_for_status()
        return {name: float(parse(r.json()))}
    except Exception as e:
        print(name, "fail:", e, flush=True)
        return {}

def fetch_all():
    jobs = [
        ("binance", "https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT", lambda d: d["price"]),
        ("bitget", "https://api.bitget.com/api/v2/spot/market/tickers?symbol=BTCUSDT", lambda d: d["data"][0]["lastPr"]),
        ("kucoin", "https://api.kucoin.com/api/v1/market/stats?symbol=BTC-USDT", lambda d: d["data"]["last"]),
        ("gateio", "https://api.gateio.ws/api/v4/spot/tickers?currency_pair=BTC_USDT", lambda d: d[0]["last"]),
        ("okx", "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT", lambda d: d["data"][0]["last"]),
    ]
    p = {}
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(one_fetch, n, u, fn) for n, u, fn in jobs]
        for fut in as_completed(futs, timeout=12):
            try: p.update(fut.result(timeout=2))
            except Exception: pass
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

def ensure_watcher():
    global _watcher_started
    with _watcher_lock:
        if not _watcher_started:
            _watcher_started = True
            threading.Thread(target=watcher, daemon=True).start()
            print("Watcher started after fork", flush=True)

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
def home():
    ensure_watcher()
    return HTML

@app.route("/api/state")
def api_state():
    ensure_watcher()
    return jsonify(state)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
