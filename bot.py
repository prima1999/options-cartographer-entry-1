#!/usr/bin/env python3
"""Options Cartographer: a small, map-first options premium harvester.

The bot charts where option strikes sit relative to spot, then sells
defined-risk credit spreads on both sides of the map.  Every position is
capped by a long wing, sized tiny against paper equity, and held toward
expiry so theta, not churn, does the work.  It trades options only:
Deribit BTC/ETH options around the clock and US listed options during
the regular NYSE session.  Every race order carries the tag
mf1.<commit8>.<n> with a persisted, monotonically increasing counter.
"""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
DERIBIT = "https://www.deribit.com/api/v2/public"
STATE_PATH = os.environ.get("BOT_STATE", "bot_state.json")
MAX_SPREAD_PCT = 9.0
# Sizing is deliberately tiny against the paper equity: the score
# punishes variance hard, so a calm curve beats a loud one.  Each coin
# book risks roughly a tenth of one percent of equity at worst.
BTC_QTY = "0.05"
ETH_QTY = "2"
US_QTY = "1"


def load_key():
    key = os.environ.get("CT_API_KEY") or os.environ.get("PREDICTED_API_KEY")
    if key:
        return key
    path = os.environ.get("PREDICTED_REGISTER", "")
    if path and os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)["api_key"]
    raise SystemExit("set CT_API_KEY or PREDICTED_REGISTER")


def http_json(method, url, key=None, body=None):
    """JSON over HTTPS; curl first (proxy-friendly), urllib as fallback."""
    headers = ["content-type: application/json", "user-agent: options-cartographer/1.0"]
    if key:
        headers.append("Authorization: Bearer " + key)
    payload = json.dumps(body) if body is not None else None
    last = None
    for attempt in range(4):
        try:
            # Headers travel on stdin via curl -K so the API key never
            # appears in the process argument list.
            config = "".join('header = "%s"\n' % head for head in headers)
            cmd = ["curl", "-sS", "-m", "30", "-X", method, "-K", "-"]
            if payload is not None:
                cmd += ["-d", payload]
            cmd.append(url)
            out = subprocess.run(cmd, input=config, capture_output=True,
                                 text=True, timeout=40)
            if out.returncode == 0 and out.stdout.strip():
                return json.loads(out.stdout)
            last = out.stderr.strip() or out.stdout.strip()
        except Exception as exc:  # noqa: BLE001 - retry transport hiccups
            last = repr(exc)
        try:
            req = urllib.request.Request(url, method=method,
                                         data=payload.encode() if payload else None,
                                         headers={h.split(": ", 1)[0]: h.split(": ", 1)[1]
                                                  for h in headers})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as err:
            return json.loads(err.read() or b"{}")
        except Exception as exc:  # noqa: BLE001
            last = repr(exc)
        time.sleep(2 * (attempt + 1))
    raise SystemExit("request failed: %s %s (%s)" % (method, url, last))


def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as fh:
            return json.load(fh)
    return {"counter": 0, "orders": []}


def save_state(state):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, STATE_PATH)


def deribit_book(currency):
    data = http_json("GET", DERIBIT + "/get_book_summary_by_currency"
                     "?currency=%s&kind=option" % currency)
    return data.get("result", [])


def spread_pct(row):
    bid, ask = row.get("bid_price"), row.get("ask_price")
    if not bid or not ask:
        return None
    return (ask - bid) / ((ask + bid) / 2.0) * 100.0


def pick(rows, expiry_tag, kind, target_strike, beyond=None):
    """Nearest liquid strike to target, optionally beyond a short strike.

    A long put wing must sit below the short put and a long call wing
    above the short call, or the spread would cap nothing at all.
    """
    best = None
    for row in rows:
        name = row["instrument_name"]
        if expiry_tag not in name or not name.endswith("-" + kind):
            continue
        pct = spread_pct(row)
        if pct is None or pct > MAX_SPREAD_PCT:
            continue
        strike = float(name.rsplit("-", 2)[1])
        if beyond is not None and kind == "P" and strike >= beyond:
            continue
        if beyond is not None and kind == "C" and strike <= beyond:
            continue
        gap = abs(strike - target_strike)
        if best is None or gap < best[0]:
            best = (gap, strike, row)
    return best[1:] if best else (None, None)


def predicted_symbol(currency, deribit_name):
    # BTC-1JAN27-49000-P -> BTC_USDC-1JAN27-49000-P
    return currency + "_USDC" + deribit_name[len(currency):]


def crypto_plan(expiry_tag="1JAN27"):
    """Two credit spreads per coin: short near wing, long far wing."""
    legs = []
    for currency, qty in (("BTC", BTC_QTY), ("ETH", ETH_QTY)):
        rows = deribit_book(currency)
        spot = next(r["underlying_price"] for r in rows
                    if expiry_tag in r["instrument_name"])
        plan = [
            ("P", spot * 0.975, "sell", None),
            ("C", spot * 1.015, "sell", None),
        ]
        shorts = {}
        for kind, target, side, _ in plan:
            strike, row = pick(rows, expiry_tag, kind, target)
            shorts[kind] = strike
        plan = [
            ("P", spot * 0.975, "sell", None),
            ("P", spot * 0.955, "buy", shorts.get("P")),
            ("C", spot * 1.015, "sell", None),
            ("C", spot * 1.035, "buy", shorts.get("C")),
        ]
        for kind, target, side, beyond in plan:
            strike, row = pick(rows, expiry_tag, kind, target, beyond=beyond)
            if row is None:
                print("skip %s %s %s: no liquid strike near %.0f"
                      % (currency, kind, side, target))
                continue
            legs.append({
                "symbol": predicted_symbol(currency, row["instrument_name"]),
                "side": side, "qty": qty, "asset_class": "option",
                "spot": round(spot, 2), "strike": strike,
                "bid": row["bid_price"], "ask": row["ask_price"],
                "spread_pct": round(spread_pct(row), 2),
            })
    return legs


def place(key, state, commit8, leg):
    state["counter"] += 1
    tag = "mf1.%s.%d" % (commit8, state["counter"])
    body = {"symbol": leg["symbol"], "asset_class": "option",
            "side": leg["side"], "type": "market", "qty": leg["qty"],
            "time_in_force": "gtc", "client_order_id": tag}
    resp = http_json("POST", API + "/v1/orders", key=key, body=body)
    order = resp.get("order", resp)
    record = {"tag": tag, "leg": leg, "order_id": order.get("id"),
              "status": order.get("status"), "filled_qty": order.get("filled_qty"),
              "fees": order.get("fees"), "response": resp}
    state["orders"].append(record)
    save_state(state)
    print(tag, leg["side"], leg["qty"], leg["symbol"],
          "->", record["status"], "filled", record["filled_qty"],
          "fees", record["fees"])
    return record


def status(key):
    account = http_json("GET", API + "/v1/account", key=key)
    positions = http_json("GET", API + "/v1/positions", key=key)
    print("cash", account.get("cash"), "buying_power", account.get("buying_power"))
    print("equity", account.get("equity") or account.get("net_liquidation_value"))
    for domain in account.get("domains", []):
        print(domain.get("domain"), "equity", domain.get("domain_equity"),
              "in_session", domain.get("in_session"))
    for pos in positions.get("items", []):
        print("position", json.dumps(pos)[:300])
    return account, positions


def main(argv):
    mode = argv[1] if len(argv) > 1 else "plan"
    if mode == "plan":
        for leg in crypto_plan():
            print(json.dumps(leg))
        return 0
    key = load_key()
    if mode == "status":
        status(key)
        return 0
    commit8 = os.environ.get("COMMIT8", "")
    if len(commit8) != 8:
        raise SystemExit("set COMMIT8 to the first 8 hex of the entered commit")
    state = load_state()
    if mode == "trade-crypto":
        legs = crypto_plan(os.environ.get("EXPIRY_TAG", "1JAN27"))
    elif mode == "trade-us":
        legs = []
        for spec in os.environ.get("US_LEGS", "").split(","):
            symbol, side = spec.split(":")
            legs.append({"symbol": symbol, "side": side, "qty": US_QTY,
                         "asset_class": "option"})
    else:
        raise SystemExit("mode: plan | status | trade-crypto | trade-us")
    for leg in legs:
        place(key, state, commit8, leg)
        time.sleep(1)
    status(key)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
