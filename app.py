
import time, threading, requests
from datetime import datetime
from flask import Flask, jsonify
from concurrent.futures import ThreadPoolExecutor, as_completed

app = Flask(__name__)
state = {"balance": 1000.0, "trades": [], "wins": 0, "open": [], "gaps": [], "prices": {}, "last_check": "Waiting...", "status": "Starting..."}
_watcher_started = False
_watcher_lock = threading.Lock()

COINS = ["BTC","ETH","SOL","XRP","DOGE","ADA","AVAX","LINK","DOT","TRX","MATIC","LTC","BCH","ATOM","NEAR","APT","ARB","OP","PEPE","SHIB","UNI","FIL","HBAR","IMX","VET","ICP","FET","RNDR","MKR","AAVE","SUI","INJ","GRT","STX","RUNE","FLOKI","BONK","WIF","TIA","SEI","JUP","PYTH","ONDO","ORDI","CFX","SAND","MANA","AXS","GALA","CHZ","ENJ","FLOW","KAVA","ZIL","EOS","XTZ","THETA","ALGO","EGLD","KSM","LDO","CRV","SNX","COMP","YFI","BAL","SUSHI","1INCH","ZRX","BAT","ZEC","DASH","XMR","XLM","BTT","HOT","ONE","CELO","MINA","ROSE","AUDIO","GMT","APE","DYDX","GMX","LUNC","USTC","KLAY","WAVES","QTUM","ICX","OMG","STORJ","ANKR","IOST","SC","DGB","RVN","NEXO","KDA"]
SYMBOLS = {c: {"binance": f"{c}USDT", "bitget": f"{c}USDT", "kucoin": f"{c}-USDT", "gateio": f"{c}_USDT", "okx": f"{c}-USDT"} for c in COINS}

def one_fetch(ex, coin, sym):
    try:
        H = {"User-Agent": "Mozilla/5.0"}
        if ex == "binance":
            r = requests.get(f"https://data-api.binance.vision/api/v3/ticker/price?symbol={sym}", headers=H, timeout=5).json()
            return coin, ex, float(r["price"])
        if ex == "bitget":
            r = requests.get(f"https://api.bitget.com/api/v2/spot/market/tickers?symbol={sym}", headers=H, timeout=5).json()
            return coin, ex, float(r["data"][0]["lastPr"])
        if ex == "kucoin":
            r = requests.get(f"https://api.kucoin.com/api/v1/market/stats?symbol={sym}", headers=H, timeout=5).json()
            return coin, ex, float(r["data"]["last"])
        if ex == "gateio":
            r = requests.get(f"https://api.gateio.ws/api/v4/spot/tickers?currency_pair={sym}", headers=H, timeout=5).json()
            return coin, ex, float(r[0]["last"])
        if ex == "okx":
            r = requests.get(f"https://www.okx.com/api/v5/market/ticker?instId={sym}", headers=H, timeout=5).json()
            return coin, ex, float(r["data"][0]["last"])
    except Exception: pass
    return coin, ex, None

def fetch_all():
    prices = {c: {} for c in COINS}
    for i in range(0, len(COINS), 20):
        batch = COINS[i:i+20]
        jobs = [(ex, coin, sym) for coin in batch for ex, sym in SYMBOLS[coin].items()]
        with ThreadPoolExecutor(max_workers=20) as pool:
            futs = [pool.submit(one_fetch, ex, coin, sym) for ex, coin, sym in jobs]
            try:
                for fut in as_completed(futs, timeout=20):
                    try:
                        coin, ex, p = fut.result(timeout=2)
                        if p: prices[coin][ex] = p
                    except Exception: pass
            except Exception: pass
        print(f"Batch {i//20+1} done", flush=True)
    return prices

def watcher():
    print("Watcher started", flush=True)
    while True:
        try:
            state["last_check"] = datetime.now().strftime("%H:%M:%S")
            prices = fetch_all()
            total = sum(len(v) for v in prices.values())
            state["prices"] = prices
            state["status"] = f"Checked: {total} prices"
            gaps = []
            for coin, p in prices.items():
                if len(p) >= 2:
                    buy_ex = min(p, key=p.get); sell_ex = max(p, key=p.get)
                    low, high = p[buy_ex], p[sell_ex]
                    if low > 0:
                        gap = (high-low)/low*100
                        gaps.append({"pair": f"{coin}/USDT", "gap": round(gap, 3), "buy": buy_ex, "sell": sell_ex, "low": low, "high": high})
            gaps.sort(key=lambda x: x["gap"], reverse=True)
            state["gaps"] = gaps
            state["open"] = gaps
            print("Checked", total, flush=True)
        except Exception as e:
            print("Watcher error:", e, flush=True)
            state["status"] = f"Error: {e}"
        time.sleep(90)

def ensure_watcher():
    global _watcher_started
    with _watcher_lock:
        if not _watcher_started:
            _watcher_started = True
            threading.Thread(target=watcher, daemon=True).start()

HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nester</title><style>
body{font-family:sans-serif;background:#0f172a;color:#fff;padding:14px;margin:0}
h1{font-size:22px}.card{background:#1e293b;padding:14px;border-radius:12px;margin-bottom:12px}
.big{font-size:30px;font-weight:bold}small{color:#94a3b8}
table{width:100%;border-collapse:collapse;margin-top:8px}th,td{padding:8px 5px;text-align:left;border-bottom:1px solid #334155;font-size:13px;white-space:nowrap}th{color:#94a3b8}
.buy{color:#22c55e;font-weight:bold}.sell{color:#f87171;font-weight:bold}.badge{background:#22c55e;color:#000;padding:2px 8px;border-radius:20px;font-size:12px;font-weight:bold}
label{font-size:13px;color:#94a3b8}input{padding:10px;border-radius:8px;border:none;margin:4px 0 8px;width:100%;box-sizing:border-box}
.row{display:flex;gap:10px}.row>div{flex:1}.good{color:#22c55e;font-weight:bold}.bad{color:#f87171;font-weight:bold}
#gaps{overflow-x:auto}
</style></head><body>
<h1>Nester - Paper Trading</h1>
<div class="card"><small>Paper Balance</small><div class="big" id="bal">$1000.00</div>
<div>Trades: <b id="trades">0</b> | Wins: <b id="wins">0</b> | Signals: <b id="open">0</b></div></div>
<div class="card"><b>Settings</b>
<div class="row"><div><label>Max per trade ($)</label><input id="maxtrade" type="number" value="20" oninput="draw()"></div>
<div><label>Withdrawal fee ($)</label><input id="wdfee" type="number" value="1" step="0.1" oninput="draw()"></div>
<div><label>Trading fee % (buy+sell)</label><input id="tradefee" type="number" value="0.2" step="0.05" oninput="draw()"></div></div>
<small>Net Profit = (Gap% x Max Trade) - Trading Fee - Withdrawal Fee</small></div>
<div class="card"><b>Last Check: <span id="last">Waiting...</span></b> <span class="badge" id="status"></span>
<br><small>Nearest 10 signals - Top 10 by Net Profit</small>
<input id="search" placeholder="Search coin... e.g. BTC, SOL, PEPE" oninput="draw()">
<div id="gaps"></div></div>
<script>
let S=null;
async function load(){try{let r=await fetch('/api/state');S=await r.json();
document.getElementById('bal').innerText='$'+Number(S.balance).toFixed(2);
document.getElementById('trades').innerText=(S.trades||[]).length;
document.getElementById('wins').innerText=S.wins||0;
document.getElementById('open').innerText=(S.open||[]).length;
document.getElementById('last').innerText=S.last_check||'Waiting...';
document.getElementById('status').innerText=S.status||''; draw();}catch(e){}}
function draw(){if(!S)return;
let maxTrade=parseFloat(document.getElementById('maxtrade').value)||20;
let wd=parseFloat(document.getElementById('wdfee').value)||0;
let tf=parseFloat(document.getElementById('tradefee').value)||0.2;
let q=(document.getElementById('search').value||'').toUpperCase();
let rows=(S.gaps||[]).map(x=>{let gross=maxTrade*x.gap/100;let fee=maxTrade*tf/100+wd;let net=gross-fee;return {...x,gross,fee,net};});
rows.sort((a,b)=>b.net-a.net);
let top=rows.filter(x=>!q||x.pair.includes(q)).slice(0,10);
let h='<table><tr><th>Coin</th><th>Buy At</th><th>Sell At</th><th>Gap %</th><th>Gross</th><th>Fees</th><th>Net Profit</th></tr>';
top.forEach(x=>{let cls=x.net>0?'good':'bad';h+=`<tr><td><b>${x.pair}</b></td><td class="buy">${x.buy} @ $${x.low}</td><td class="sell">${x.sell} @ $${x.high}</td><td><b>${x.gap}%</b></td><td>$${x.gross.toFixed(2)}</td><td>$${x.fee.toFixed(2)}</td><td class="${cls}">$${x.net.toFixed(2)}</td></tr>`;});
h+='</table><small>Green Net = profitable after fees. Red Net = fees chop am, skip am.</small>';
document.getElementById('gaps').innerHTML=h;}
load();setInterval(load,10000);
</script></body></html>"""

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
