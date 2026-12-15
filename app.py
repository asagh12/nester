import os, time, threading, requests
from flask import Flask, jsonify, render_template_string
from datetime import datetime

app = Flask(__name__)

COINS = ["BTC","ETH","SOL","XRP","DOGE","ADA","AVAX","LINK","DOT","MATIC","LTC","BCH","ATOM","NEAR","APT","ARB","OP","PEPE","SHIB","LUNC","ZIL","TRX","XLM","VET","ALGO","FIL","HBAR","ICP","EGLD","SAND","MANA","AXS","GALA","CHZ","FLOW","KAVA","THETA","XTZ","EOS","AAVE","MKR","SNX","COMP","UNI","SUSHI","CRV","LDO","RNDR","FET","AGIX","OCEAN","INJ","SEI","SUI","TIA","STX","IMX","GRT","ENJ","BAT","ZRX","1INCH","BAL","YFI","ZEC","DASH","XMR","ETC","KAS","RUNE","LUNA","USTC","BONK","WIF","FLOKI","BABYDOGE","JASMY","HOT","ONE","CELO","IOTA","WAVES","QTUM","OMG","ANKR","SKL","STORJ","DENT","WIN","BTT","SUN","JST","NKN","SC","DGB","RVN","KSM"]
FEE_TOTAL = 0.2

state = {"opportunities": [], "last_check": "", "prices": {}}
lock = threading.Lock()

def get_binance(symbol):
    try:
        r = requests.get(f"https://api.binance.com/api/v3/ticker/price?symbol={symbol}USDT", timeout=5)
        return float(r.json()["price"])
    except: return None

def get_bybit(symbol):
    try:
        r = requests.get(f"https://api.bybit.com/v5/market/tickers?category=spot&symbol={symbol}USDT", timeout=5)
        return float(r.json()["result"]["list"][0]["lastPrice"])
    except: return None

def get_kucoin(symbol):
    try:
        r = requests.get(f"https://api.kucoin.com/api/v1/market/orderbook/level1?symbol={symbol}-USDT", timeout=5)
        return float(r.json()["data"]["price"])
    except: return None

def watcher():
    while True:
        try:
            opps = []
            prices = {}
            for coin in COINS:
                b = get_binance(coin)
                y = get_bybit(coin)
                k = get_kucoin(coin)
                if not b or not y or not k: continue
                prices[coin] = {"Binance": b, "Bybit": y, "KuCoin": k}
                ex = {"Binance": b, "Bybit": y, "KuCoin": k}
                for buy_ex, buy_p in ex.items():
                    for sell_ex, sell_p in ex.items():
                        if buy_ex == sell_ex: continue
                        gap = (sell_p - buy_p) / buy_p * 100
                        net = round(gap - FEE_TOTAL, 4)
                        if net > 0.3:
                            opps.append({"time": datetime.now().strftime("%I:%M %p"), "coin": coin, "buy": buy_ex, "sell": sell_ex, "buy_price": buy_p, "sell_price": sell_p, "gap": round(gap, 4), "net": net})
            opps = sorted(opps, key=lambda x: x["net"], reverse=True)[:20]
            with lock:
                state["opportunities"] = opps
                state["prices"] = prices
                state["last_check"] = datetime.now().strftime("%I:%M:%S %p")
        except Exception as e:
            print("Watcher error:", e)
        time.sleep(30)

threading.Thread(target=watcher, daemon=True).start()

HTML = """
<!DOCTYPE html><html><head><title>NESTER</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{font-family:Arial;background:#0f172a;color:white;padding:15px}
.card{background:#1e293b;padding:15px;border-radius:12px;margin-bottom:15px}
table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #334155;text-align:left;font-size:13px}
.green{color:#22c55e}</style></head><body>
<h2>🤖 NESTER — Real Price Watcher — 100 Coins — Stage 1</h2>
<div class="card"><b>Last Check: <span id="lc"></span> | Real Opportunities (Net > 0.3% after fees): <span id="count"></span></b><br>
<small>Binance vs Bybit vs KuCoin — 100 coins — NO trades yet, only watching real prices.</small></div>
<div class="card"><table><thead><tr><th>Time</th><th>Coin</th><th>Buy</th><th>Sell</th><th>Gap %</th><th>Net %</th></tr></thead><tbody id="rows"></tbody></table></div>
<script>
async function load(){let r=await fetch('/api/state');let d=await r.json();
document.getElementById('lc').innerText=d.last_check;
document.getElementById('count').innerText=d.opportunities.length;
document.getElementById('rows').innerHTML=d.opportunities.length?d.opportunities.map(o=>`<tr><td>${o.time}</td><td>${o.coin}</td><td>${o.buy} $${o.buy_price}</td><td>${o.sell} $${o.sell_price}</td><td>${o.gap}%</td><td class="green">${o.net}%</td></tr>`).join(''):'<tr><td colspan=6>No real opportunity yet — gap too small after fees. Na normal.</td></tr>';}
load();setInterval(load,5000);
</script></body></html>
"""

@app.route("/")
def home(): return render_template_string(HTML)
@app.route("/ping")
def ping(): return "alive", 200
@app.route("/api/state")
def api_state():
    with lock: return jsonify(state)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
