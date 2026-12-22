import os, time, threading, requests
from flask import Flask, jsonify, request, render_template_string
from datetime import datetime

app = Flask(__name__)

COINS = ["BTC","ETH","SOL","XRP","DOGE","ADA","AVAX","LINK","DOT","MATIC","LTC","BCH","ATOM","NEAR","APT","ARB","OP","PEPE","SHIB","LUNC","ZIL","TRX","XLM","VET","ALGO","FIL","HBAR","ICP","EGLD","SAND","MANA","AXS","GALA","CHZ","FLOW","KAVA","THETA","XTZ","EOS","AAVE","MKR","SNX","COMP","UNI","SUSHI","CRV","LDO","RNDR","FET","AGIX","OCEAN","INJ","SEI","SUI","TIA","STX","IMX","GRT","ENJ","BAT","ZRX","1INCH","BAL","YFI","ZEC","DASH","XMR","ETC","KAS","RUNE","LUNA","USTC","BONK","WIF","FLOKI","BABYDOGE","JASMY","HOT","ONE","CELO","IOTA","WAVES","QTUM","OMG","ANKR","SKL","STORJ","DENT","WIN","BTT","SUN","JST","NKN","SC","DGB","RVN","KSM"]
FEE_TOTAL = 0.2
MIN_NET = 0.3
MAX_NET = 10.0  # 2.3 - Reject gap >10% = fake / stale
MIN_VOLUME = 100000  # $100k 24h volume - need liquidity
COOLDOWN = 15 * 60
WITHDRAW_FEE = 0.50
MAX_OPEN = 5
STALE_TIME = 10 * 60  # 10 mins no change = stale
state = {"balance": 1000.0, "trades": [], "wins": 0, "last_check": "", "top_gaps": [], "max_per_trade": 20.0, "status": "", "open_positions": 0, "skipped_fake": 0}
last_trade = {}
open_positions = {}
price_history = {}  # (coin, ex) -> (last_price, last_change_time)
skipped_fake = 0
lock = threading.Lock()

def fetch_all():
    prices = {}
    volumes = {}
    # Binance - with volume
    try:
        r = requests.get("https://data-api.binance.vision/api/v3/ticker/24hr", timeout=10).json()
        for x in r:
            if x["symbol"].endswith("USDT"):
                c = x["symbol"][:-4]
                if c in COINS:
                    prices.setdefault(c, {})["Binance"] = float(x["lastPrice"])
                    volumes.setdefault(c, {})["Binance"] = float(x["quoteVolume"])
    except Exception as e: print("Binance fail:", e)
    try:
        r = requests.get("https://api.bybit.com/v5/market/tickers?category=spot", timeout=10, headers={"User-Agent":"Mozilla/5.0"}).json()["result"]["list"]
        for x in r:
            c = x["symbol"][:-4] if x["symbol"].endswith("USDT") else None
            if c in COINS:
                prices.setdefault(c, {})["Bybit"] = float(x["lastPrice"])
                volumes.setdefault(c, {})["Bybit"] = float(x.get("turnover24h", 0))
    except Exception as e: print("Bybit fail:", e)
    try:
        r = requests.get("https://api.kucoin.com/api/v1/market/allTickers", timeout=10).json()["data"]["ticker"]
        for x in r:
            if x["symbol"].endswith("-USDT"):
                c = x["symbol"][:-5]
                if c in COINS:
                    prices.setdefault(c, {})["KuCoin"] = float(x["last"])
                    volumes.setdefault(c, {})["KuCoin"] = float(x.get("volValue", 0))
    except Exception as e: print("KuCoin fail:", e)
    try:
        r = requests.get("https://api.gateio.ws/api/v4/spot/tickers", timeout=10).json()
        for x in r:
            if x["currency_pair"].endswith("_USDT"):
                c = x["currency_pair"][:-5]
                if c in COINS:
                    prices.setdefault(c, {})["Gate"] = float(x["last"])
                    volumes.setdefault(c, {})["Gate"] = float(x.get("quote_volume", 0))
    except Exception as e: print("Gate fail:", e)
    try:
        requests.get("https://www.okx.com/api/v5/market/tickers?instType=SPOT", timeout=10).json()["data"]
        for x in r:
            if x["instId"].endswith("-USDT"):
                c = x["instId"][:-5]
                if c in COINS:
                    prices.setdefault(c, {})["OKX"] = float(x["last"])
                    volumes.setdefault(c, {})["OKX"] = float(x.get("volCcy24h", 0)) * float(x["last"])
    except Exception as e: print("OKX fail:", e)
    try:
        r = requests.get("https://api.bitget.com/api/v2/spot/market/tickers", timeout=10).json()["data"]
        for x in r:
            if x["symbol"].endswith("USDT"):
                c = x["symbol"][:-4]
                if c in COINS:
                    prices.setdefault(c, {})["Bitget"] = float(x["lastPr"])
                    volumes.setdefault(c, {})["Bitget"] = float(x.get("quoteVolume", 0))
    except Exception as e: print("Bitget fail:", e)
    return prices, volumes

def is_stale(coin, ex, price, now):
    key = (coin, ex)
    if key not in price_history:
        price_history[key] = (price, now)
        return False
    last_price, last_change = price_history[key]
    if price != last_price:
        price_history[key] = (price, now)
        return False
    # Price no change for >10 mins = stale
    if now - last_change > STALE_TIME:
        return True
    return False

def watcher():
    global skipped_fake
    while True:
        try:
            prices, volumes = fetch_all()
            all_gaps = []
            now = time.time()
            fake_count = 0
            for coin, ex in prices.items():
                if len(ex) < 2: continue
                for buy_ex, buy_p in ex.items():
                    for sell_ex, sell_p in ex.items():
                        if buy_ex == sell_ex: continue
                        gap = (sell_p - buy_p) / buy_p * 100
                        net = round(gap - FEE_TOTAL, 4)
                        # 2.3 FILTER 1: Gap too big = fake
                        if net > MAX_NET:
                            fake_count += 1
                            continue
                        # 2.3 FILTER 2: Volume too low = no liquidity
                        bv = volumes.get(coin, {}).get(buy_ex, 0)
                        sv = volumes.get(coin, {}).get(sell_ex, 0)
                        if bv < MIN_VOLUME or sv < MIN_VOLUME:
                            continue
                        # 2.3 FILTER 3: Stale price
                        if is_stale(coin, buy_ex, buy_p, now) or is_stale(coin, sell_ex, sell_p, now):
                            fake_count += 1
                            continue
                        all_gaps.append({"coin": coin, "buy": buy_ex, "sell": sell_ex, "buy_price": buy_p, "sell_price": sell_p, "gap": round(gap,4), "net": net})
            all_gaps = sorted(all_gaps, key=lambda x: x["net"], reverse=True)
            for coin in list(open_positions.keys()):
                if now > open_positions[coin]:
                    del open_positions[coin]
            best = None
            if len(open_positions) < MAX_OPEN:
                for g in all_gaps:
                    if g["net"] <= MIN_NET: break
                    last = last_trade.get(g["coin"], 0)
                    if now - last < COOLDOWN: continue
                    if g["coin"] in open_positions: continue
                    gross = float(state["max_per_trade"]) * g["net"] / 100
                    real_profit = round(gross - WITHDRAW_FEE, 2)
                    if real_profit <= 0: continue
                    best = g
                    best["real_profit"] = real_profit
                    break
            with lock:
                state["top_gaps"] = all_gaps[:10]
                state["last_check"] = datetime.now().strftime("%I:%M:%S %p")
                state["open_positions"] = len(open_positions)
                state["skipped_fake"] = fake_count
                state["status"] = f"Checked {len(prices)} coins | Open: {len(open_positions)}/5 | Skipped fake >10%: {fake_count} | Vol >$100k | Stale 10m | Fee $0.50 | Max $20"
                if best and state["balance"] >= state["max_per_trade"]:
                    profit = best["real_profit"]
                    state["balance"] = round(state["balance"] + profit, 2)
                    state["wins"] += 1
                    last_trade[best["coin"]] = now
                    open_positions[best["coin"]] = now + COOLDOWN
                    trade = {"time": datetime.now().strftime("%m/%d %I:%M %p"), "coin": best["coin"], "buy": best["buy"], "sell": best["sell"], "buy_price": best["buy_price"], "sell_price": best["sell_price"], "net": best["net"], "amount": state["max_per_trade"], "profit": profit, "balance": state["balance"]}
                    state["trades"].insert(0, trade); state["trades"] = state["trades"][:100]
                    print(f"PAPER TRADE {best['coin']} Net {best['net']}% Real Profit ${profit} Bal ${state['balance']} Open {len(open_positions)}/5")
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
.green{color:#22c55e}.red{color:#f87171}input{padding:8px;border-radius:8px;border:none;width:100px}button{padding:10px 15px;border:none;border-radius:8px;background:#22c55e;color:white;font-weight:bold}</style></head><body>
<h2>🤖 NESTER — Stage 2.3 — Anti-Fake Filter — Max 10% Gap</h2>
<div class="card"><b>Paper Balance: $<span id="bal"></span> | Trades: <span id="tc"></span> | Wins: <span id="w"></span> | Profit: $<span id="p"></span> | Open: <span id="op"></span>/5 | Last Check: <span id="lc"></span></b><br>
<small id="st"></small><br><small>Real prices — 6 exchanges. Fake money only. Gap >10% = rejected as fake. Volume must be >$100k. Stale price >10mins = rejected. Profit = Gross - $0.50 fee.</small><br><br>
Max per trade: $ <input id="max" type="number"> <button onclick="save()">Save</button></div>
<div class="card"><h3>Top 10 Real Gaps Right Now (After Fake Filter)</h3><table><thead><tr><th>Coin</th><th>Buy</th><th>Sell</th><th>Gap %</th><th>Net %</th></tr></thead><tbody id="gaps"></tbody></table></div>
<div class="card"><h3>Paper Trades (Real Only)</h3><table><thead><tr><th>Time</th><th>Coin</th><th>Buy</th><th>Sell</th><th>Net %</th><th>Amount</th><th>Profit (after fee)</th><th>Balance</th></tr></thead><tbody id="rows"></tbody></table></div>
<script>
async function load(){let r=await fetch('/api/state');let d=await r.json();
document.getElementById('bal').innerText=d.balance.toFixed(2);
document.getElementById('tc').innerText=d.trades.length;
document.getElementById('w').innerText=d.wins;
document.getElementById('p').innerText=(d.balance-1000).toFixed(2);
document.getElementById('op').innerText=d.open_positions;
document.getElementById('lc').innerText=d.last_check;
document.getElementById('st').innerText=d.status;
document.getElementById('max').value=d.max_per_trade;
document.getElementById('gaps').innerHTML=d.top_gaps.length?d.top_gaps.map(g=>`<tr><td>${g.coin}</td><td>${g.buy} $${g.buy_price}</td><td>${g.sell} $${g.sell_price}</td><td>${g.gap}%</td><td>${g.net}%</td></tr>`).join(''):'<tr><td colspan=5>No real gap now — all gaps either too small, fake >10%, low volume, or stale.</td></tr>';
document.getElementById('rows').innerHTML=d.trades.length?d.trades.map(t=>`<tr><td>${t.time}</td><td>${t.coin}</td><td>${t.buy}</td><td>${t.sell}</td><td>${t.net}%</td><td>$${t.amount}</td><td class="green">$${t.profit}</td><td>$${t.balance}</td></tr>`).join(''):'<tr><td colspan=8>No paper trade yet — waiting for real gap 2.5% - 10% with good volume.</td></tr>';}
async function save(){let m=parseFloat(document.getElementById('max').value);await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({max_per_trade:m})});load();}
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
@app.route("/api/settings", methods=["POST"])
def api_settings():
    d = request.get_json()
    with lock:
        if "max_per_trade" in d: state["max_per_trade"] = float(d["max_per_trade"])
    return jsonify(state)

threading.Thread(target=watcher, daemon=True).start()
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
