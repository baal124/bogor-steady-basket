"""Bogor Steady Basket — live bot for predicted-stocks-week-01 (stdlib only).

Strategy: cash-ballasted diversified ETF basket sized for MPPM(gamma=10).
Base exposure 35% of equity across SPY/QQQ/XLP/XLV/XLU; the rest stays cash.
De-risk on drawdown, modest scale-up only after confirmed gains late in the
window, full flatten into the final close. No leverage, no shorts, no options.

Runs outside the make.fun sandbox on the entrant's machine against
https://api.predicted.gg. Env: CT_API_KEY, RACE_COMMIT8 (first 8 hex of the
submitted commit), optional BOT_STATE (state file path), BOT_LOG.
Invoke repeatedly during NYSE hours (e.g. cron every 15 min); the bot is
stateful and no-ops outside its action windows.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, time as dtime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
KEY = os.environ.get("CT_API_KEY", "")
COMMIT8 = os.environ.get("RACE_COMMIT8", "00000000")
STATE_PATH = Path(os.environ.get("BOT_STATE", str(Path.home() / ".bogor_steady_state.json")))
LOG_PATH = Path(os.environ.get("BOT_LOG", str(Path.home() / ".bogor_steady_log.jsonl")))
ET = ZoneInfo("America/New_York")

BASKET = {"SPY": 0.40, "QQQ": 0.20, "XLP": 0.15, "XLV": 0.15, "XLU": 0.10}
BASE_EXPOSURE = 0.35
START_EQUITY = 100_000.0
# date -> (open, close) ET; Dec 24 early close
SESSIONS = {
    "2026-12-23": (dtime(9, 30), dtime(16, 0)),
    "2026-12-24": (dtime(9, 30), dtime(13, 0)),
    "2026-12-28": (dtime(9, 30), dtime(16, 0)),
    "2026-12-29": (dtime(9, 30), dtime(16, 0)),
    "2026-12-30": (dtime(9, 30), dtime(16, 0)),
}
FINAL_DAY = "2026-12-30"


def log(event: dict) -> None:
    event["ts"] = datetime.now(ET).isoformat()
    with LOG_PATH.open("a") as fh:
        fh.write(json.dumps(event) + "\n")
    print(json.dumps(event))


def api(path: str, payload: dict | None = None) -> dict:
    req = Request(
        API + path,
        data=None if payload is None else json.dumps(payload).encode(),
        method="GET" if payload is None else "POST",
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json",
                 "Accept": "application/json",
                 "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"},
    )
    try:
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except HTTPError as exc:
        body = exc.read().decode(errors="replace")
        raise RuntimeError(f"HTTP {exc.code} {path}: {body[:300]}") from exc


def quote(symbol: str) -> float:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=5m"
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=20) as resp:
        meta = json.loads(resp.read().decode())["chart"]["result"][0]["meta"]
    return float(meta["regularMarketPrice"])


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"n": 0, "actions": []}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state))


def place(state: dict, symbol: str, side: str, notional: float, price: float) -> None:
    qty = notional / price
    state["n"] += 1
    coid = f"mf1.{COMMIT8}.{state['n']}"
    payload = {"client_order_id": coid, "symbol": symbol, "asset_class": "stock",
               "side": side, "qty": f"{qty:.6f}", "type": "market", "time_in_force": "gtc"}
    try:
        resp = api("/v1/orders", payload)
        order = resp.get("order", resp)
        log({"event": "order", "coid": coid, "symbol": symbol, "side": side,
             "notional": round(notional, 2), "qty": qty,
             "status": order.get("status"), "filled_qty": order.get("filled_qty")})
    except Exception as exc:  # keep racing; next run retries via drift check
        log({"event": "order_error", "coid": coid, "symbol": symbol, "error": str(exc)[:300]})
    save_state(state)


def main() -> int:
    if not KEY:
        print("CT_API_KEY missing", file=sys.stderr)
        return 1
    now = datetime.now(ET)
    today = now.date().isoformat()
    if today not in SESSIONS:
        log({"event": "noop", "reason": "not a session day", "date": today})
        return 0
    open_t, close_t = SESSIONS[today]
    t = now.time()
    # action windows: establish/rebalance after 09:40, late rebalance last 45m,
    # final-day flatten last 20m
    final_flatten = today == FINAL_DAY and t >= dtime(15, 40)
    if t < dtime(9, 40) or t >= close_t:
        log({"event": "noop", "reason": "outside action window", "time": str(t)})
        return 0

    state = load_state()
    phase = "flatten" if final_flatten else ("late" if t >= dtime(15, 15) or (today == "2026-12-24" and t >= dtime(12, 15)) else "early")
    action_key = f"{today}:{phase}"
    if action_key in state["actions"]:
        log({"event": "noop", "reason": "phase done", "action": action_key})
        return 0

    account = api("/v1/account")
    equity = float(account.get("equity") or account.get("cash") or START_EQUITY)
    # equity field may be nested; fall back to cash + positions value
    positions = api("/v1/positions")
    pos_list = positions.get("positions", positions if isinstance(positions, list) else [])
    held: dict[str, float] = {}
    for p in pos_list:
        sym = p.get("symbol")
        qty = float(p.get("qty") or 0)
        if sym in BASKET and qty:
            held[sym] = qty
    prices = {s: quote(s) for s in BASKET}
    held_value = {s: held.get(s, 0.0) * prices[s] for s in BASKET}
    if "equity" not in account:
        equity = float(account.get("cash", START_EQUITY)) + sum(held_value.values())

    if final_flatten:
        exposure = 0.0
    elif equity < START_EQUITY * 0.985:
        exposure = 0.05
    elif equity < START_EQUITY * 0.992:
        exposure = 0.15
    elif equity > START_EQUITY * 1.004 and today >= "2026-12-29":
        exposure = 0.45
    else:
        exposure = BASE_EXPOSURE

    log({"event": "plan", "date": today, "phase": phase, "equity": round(equity, 2),
         "exposure": exposure, "held_value": {k: round(v, 2) for k, v in held_value.items()}})

    for sym, weight in BASKET.items():
        target = equity * exposure * weight
        delta = target - held_value[sym]
        if abs(delta) < 200:  # ignore dust; fills must be meaningful
            continue
        # respect venue 25%-of-equity opening cap with headroom
        notional = min(abs(delta), equity * 0.20)
        place(state, sym, "buy" if delta > 0 else "sell", notional, prices[sym])
        time.sleep(1)

    state["actions"].append(action_key)
    save_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
