
import time, threading, requests
from datetime import datetime
from flask import Flask, jsonify, request
from concurrent.futures import ThreadPoolExecutor, as_completed

app = Flask(__name__)
state = {"balance": 1000.0, "trades": [], "wins": 0, "open": [], "gaps": [], "prices": {}, "last_check": "Waiting...", "status": "Starting..."}
_watcher_started = False
_watcher_lock = threading.Lock()

COINS = ["SOL","XRP","DOGE","ADA","AVAX","LINK","DOT","TRX","MATIC","LTC","BCH","ATOM","NEAR","APT","ARB","OP","PEPE","SHIB","UNI","FIL","HBAR","VET","ICP","FET","AAVE","SUI","INJ","GRT","STX","RUNE","FLOKI","BONK","WIF","TIA","SEI","JUP","PYTH","ONDO","ORDI","SAND","MANA","GALA","CHZ","ENJ","ALGO","EGLD","LDO","CRV","COMP"]
WD_FEES = {"SOL":0.01,"XRP":0.02,"DOGE":0.20,"ADA":0.20,"AVAX":0.10,"LINK":0.80,"DOT":0.10,"TRX":0.01,"MATIC":0.50,"LTC":0.10,"BCH":0.05,"ATOM":0.05,"NEAR":0.05,"APT":0.05,"ARB":0.50,"OP":0.50,"PEPE":0.50,"SHIB":0.30,"UNI":0.80,"FIL":0.10,"HBAR":0.01,"VET":0.10,"ICP":0.10,"FET":0.30,"AAVE":1.00,"SUI":0.05,"INJ":0.10,"GRT":0.30,"STX":0.10,"RUNE":0.10,"FLOKI":0.30,"BONK":0.10,"WIF":0.10,"TIA":0.10,"SEI":0.05,"JUP":0.10,"PYTH":0.10,"ONDO":0.50,"ORDI":0.30,"SAND":0.50,"MANA":0.50,"GALA":0.30,"CHZ":0.30,"ENJ":0.50,"ALGO":0.01,"EGLD":0.05,"LDO":0.50,"CRV":0.50,"COMP":1.00}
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
                if len(p) >= 3:
                    buy_ex = min(p, key=p.get); sell_ex = max(p, key=p.get)
                    low, high = p[buy_ex], p[sell_ex]
                    if low > 0:
                        gap = (high-low)/low*100
                        if gap < 5:
                            gaps.append({"pair": f"{coin}/USDT", "coin": coin, "gap": round(gap, 3), "buy": buy_ex, "sell": sell_ex, "low": low, "high": high, "wd": WD_FEES.get(coin, 0.3)})
            gaps.sort(key=lambda x: x["gap"], reverse=True)
            state["gaps"] = gaps
            state["open"] = gaps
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
#gaps{overflow-x:auto}.btn{background:#22c55e;border:none;padding:8px 14px;border-radius:8px;font-weight:bold;cursor:pointer}
.btn:disabled{background:#475569;color:#94a3b8}
</style></head><body>
<h1>Nester - Paper Trading</h1>
<div class="card"><small>Paper Balance</small><div class="big" id="bal">$1000.00</div>
<div>Trades: <b id="trades">0</b> | Wins: <b id="wins">0</b> | Signals: <b id="open">0</b></div>
<div id="history" style="margin-top:8px;font-size:13px;color:#94a3b8"></div></div>
<div class="card"><b>Settings</b>
<div class="row"><div><label>Max per trade ($)</label><input id="maxtrade" type="number" value="100" oninput="draw()"></div>
<div><label>Trading fee % (buy+sell)</label><input id="tradefee" type="number" value="0.2" step="0.05" oninput="draw()"></div></div>
<small>Net = (Gap% x Max) - Trading Fee - Coin Withdrawal Fee. Click BUY to take paper trade.</small></div>
<div class="card"><b>Last Check: <span id="last">Waiting...</span></b> <span class="badge" id="status"></span>
<br><small>Nearest 10 signals - Top 10 by Net Profit</small>
<input id="search" placeholder="Search coin... e.g. SOL, XRP, RUNE" oninput="draw()">
<div id="gaps"></div></div>
<script>
let S=null; let taken=new Set();
async function load(){try{let r=await fetch('/api/state');S=await r.json();
document.getElementById('bal').innerText='$'+Number(S.balance).toFixed(2);
document.getElementById('trades').innerText=(S.trades||[]).length;
document.getElementById('wins').innerText=S.wins||0;
document.getElementById('open').innerText=(S.open||[]).length;
document.getElementById('last').innerText=S.last_check||'Waiting...';
document.getElementById('status').innerText=S.status||'';
let hst=(S.trades||[]).slice(-3).reverse().map(t=>`${t.pair} ${t.buy}→${t.sell} <b style="color:#22c55e">+$${Number(t.net).toFixed(2)}</b>`).join(' | ');
document.getElementById('history').innerHTML=hst?('Recent: '+hst):'';
draw();}catch(e){}}
function draw(){if(!S)return;
let maxTrade=parseFloat(document.getElementById('maxtrade').value)||100;
let tf=parseFloat(document.getElementById('tradefee').value)||0.2;
let q=(document.getElementById('search').value||'').toUpperCase();
let rows=(S.gaps||[]).map(x=>{let gross=maxTrade*x.gap/100;let fee=maxTrade*tf/100+(x.wd||0);let net=gross-fee;return {...x,gross,fee,net};});
rows.sort((a,b)=>b.net-a.net);
let top=rows.filter(x=>!q||x.pair.includes(q)).slice(0,10);
let h='<table><tr><th>Coin</th><th>Buy At</th><th>Sell At</th><th>Gap %</th><th>Gross</th><th>WD Fee</th><th>Net Profit</th><th></th></tr>';
top.forEach((x,i)=>{let cls=x.net>0?'good':'bad';let key=x.pair+'_'+x.buy+'_'+x.sell;let done=taken.has(key);
h+=`<tr><td><b>${x.pair}</b></td><td class="buy">${x.buy} @ $${x.low}</td><td class="sell">${x.sell} @ $${x.high}</td><td><b>${x.gap}%</b></td><td>$${x.gross.toFixed(2)}</td><td>$${(x.wd||0).toFixed(2)}</td><td class="${cls}">$${x.net.toFixed(2)}</td><td><button class="btn" ${done?'disabled':''} onclick="buyTrade(${i},'${x.pair}','${x.buy}','${x.sell}',${x.gap},${x.net})">${done?'Taken ✅':'BUY'}</button></td></tr>`;});
h+='</table>';
document.getElementById('gaps').innerHTML=h;
window._rows=top;}
async function buyTrade(i,pair,buy,sell,gap,net){
let maxTrade=parseFloat(document.getElementById('maxtrade').value)||100;
let r=await fetch('/api/trade',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pair,buy,sell,gap,net,amount:maxTrade})});
let d=await r.json(); taken.add(pair+'_'+buy+'_'+sell); alert(`Trade taken! ${pair} ${buy}→${sell} Net +$${Number(net).toFixed(2)} | New Balance: $${Number(d.balance).toFixed(2)}`); load();}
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
@app.route("/api/trade", methods=["POST"])
def api_trade():
    ensure_watcher()
    d = request.get_json(force=True)
    net = float(d.get("net", 0))
    state["balance"] = round(state["balance"] + net, 2)
    if net > 0: state["wins"] += 1
    state["trades"].append({"pair": d.get("pair"), "buy": d.get("buy"), "sell": d.get("sell"), "gap": d.get("gap"), "net": net, "amount": d.get("amount"), "time": datetime.now().strftime("%H:%M:%S")})
    return jsonify({"balance": state["balance"], "wins": state["wins"], "trades": len(state["trades"])})
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
