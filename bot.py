import os
import sys
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

# Constants
BASKET = {
    "SPY": 0.40,
    "QQQ": 0.20,
    "XLP": 0.15,
    "XLV": 0.15,
    "XLU": 0.10
}

SESSIONS = {
    "2026-12-23": (dtime(9, 30), dtime(16, 0)),
    "2026-12-24": (dtime(9, 30), dtime(13, 0)),
    "2026-12-28": (dtime(9, 30), dtime(16, 0)),
    "2026-12-29": (dtime(9, 30), dtime(16, 0)),
    "2026-12-30": (dtime(9, 30), dtime(16, 0))
}

CHROME_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
MOZILLA_UA = "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"

API_KEY = os.environ.get("CT_API_KEY")
RACE_COMMIT8 = os.environ.get("RACE_COMMIT8", "unknown")
API_URL = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
STATE_PATH = os.environ.get("BOT_STATE", "state.json")
LOG_PATH = os.environ.get("BOT_LOG", "bot.log")

def log_json(data):
    line = json.dumps(data)
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a") as f:
            f.write(line + "\n")
    except Exception:
        pass

def api_request(path, method="GET", body=None):
    url = f"{API_URL}{path}"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": CHROME_UA
    }
    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        log_json({"event": "api_error", "url": url, "code": e.code, "resp": e.read().decode("utf-8")})
        raise
    except Exception as e:
        log_json({"event": "api_exception", "url": url, "error": str(e)})
        raise

def get_quote(symbol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=5m"
    headers = {"User-Agent": MOZILLA_UA}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["chart"]["result"][0]["meta"]["regularMarketPrice"]
    except Exception as e:
        log_json({"event": "quote_error", "symbol": symbol, "error": str(e)})
        return None

def load_state():
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"n": 0, "actions": []}

def save_state(state):
    try:
        with open(STATE_PATH, "w") as f:
            json.dump(state, f)
    except Exception:
        pass

MAX_SINGLE_ORDER_PCT = 0.20

def main():
    """
    Main execution loop for the trading bot.
    Handles session timing, phase detection, account/position polling,
    and basket rebalancing based on exposure rules.
    """
    if not API_KEY:
        print("Missing CT_API_KEY", file=sys.stderr)
        return

    tz = ZoneInfo("America/New_York")
    now = datetime.now(tz)
    date_str = now.strftime("%Y-%m-%d")
    
    if date_str not in SESSIONS:
        log_json({"event": "no_session_day", "date": date_str})
        return

    open_time, close_time = SESSIONS[date_str]
    current_time = now.time()

    if current_time < dtime(9, 40):
        log_json({"event": "too_early", "time": current_time.isoformat()})
        return
    
    if current_time >= close_time:
        log_json({"event": "after_close", "time": current_time.isoformat()})
        return

    # Determine phase
    phase = "early"
    if date_str == "2026-12-24":
        if current_time >= dtime(12, 15):
            phase = "late"
    else:
        if current_time >= dtime(15, 15):
            phase = "late"
    
    if date_str == "2026-12-30" and current_time >= dtime(15, 40):
        phase = "flatten"

    state = load_state()
    action_key = f"{date_str}:{phase}"
    if action_key in state["actions"]:
        log_json({"event": "phase_already_done", "phase": phase})
        return

    # Execute run
    try:
        account = api_request("/v1/account")
        positions_resp = api_request("/v1/positions")
        positions = {p["symbol"]: p["qty"] for p in positions_resp.get("items", [])}
    except Exception:
        return

    equity = float(account["equity"])
    
    # Exposure rules
    if phase == "flatten":
        exposure = 0.0
    elif equity < 98500:
        exposure = 0.05
    elif equity < 99200:
        exposure = 0.15
    elif equity > 100400 and date_str >= "2026-12-29":
        exposure = 0.45
    else:
        exposure = 0.35

    held_values = {}
    quotes = {}
    for sym in BASKET:
        price = get_quote(sym)
        if price is None:
            log_json({"event": "abort_run", "reason": f"missing quote for {sym}"})
            return
        quotes[sym] = price
        held_values[sym] = float(positions.get(sym, 0)) * price

    log_json({
        "event": "plan",
        "date": date_str,
        "phase": phase,
        "equity": equity,
        "exposure": exposure,
        "held": held_values
    })

    for sym, weight in BASKET.items():
        target = equity * exposure * weight
        held_qty = float(positions.get(sym, 0))
        price = quotes[sym]
        delta = target - held_qty * price
        
        if abs(delta) < 200:
            continue
            
        notional = min(abs(delta), equity * MAX_SINGLE_ORDER_PCT)
        qty = round(notional / price, 6)
        
        if qty <= 0:
            continue

        side = "buy" if delta > 0 else "sell"
        state["n"] += 1
        client_id = f"mf1.{RACE_COMMIT8}.{state['n']}"
        
        order_body = {
            "client_order_id": client_id,
            "symbol": sym,
            "asset_class": "stock",
            "side": side,
            "qty": f"{qty:.6f}",
            "type": "market",
            "time_in_force": "gtc"
        }
        
        try:
            resp = api_request("/v1/orders", method="POST", body=order_body)
            log_json({"event": "order_placed", "order": order_body, "response": resp})
        except Exception as e:
            log_json({"event": "order_failed", "order": order_body, "error": str(e)})
        
        save_state(state) # Update n even if order fails
        time.sleep(1)

    state["actions"].append(action_key)
    save_state(state)

if __name__ == "__main__":
    main()
