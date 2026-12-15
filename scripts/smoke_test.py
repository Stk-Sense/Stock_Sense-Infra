#!/usr/bin/env python3
"""End-to-end check of a running stack, through the gateway. Uses only the standard library.

Syncs real candles from the configured exchange, then creates a strategy, backtests it on the
worker and checks the report. It adds a uniquely named strategy and one backtest run on each use.

    python3 scripts/smoke_test.py [--gateway http://localhost:8080] [--api-key KEY]
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS

DEFINITION = {
    "indicators": [
        {"id": "fast", "type": "EMA", "params": {"period": 12}},
        {"id": "slow", "type": "EMA", "params": {"period": 26}},
    ],
    "entry": {"left": {"indicator": "fast"}, "op": "crosses_above", "right": {"indicator": "slow"}},
    "exit": {"left": {"indicator": "fast"}, "op": "crosses_below", "right": {"indicator": "slow"}},
    "stop_loss_pct": 5,
}


class Client:
    def __init__(self, gateway: str, api_key: str) -> None:
        self.gateway = gateway.rstrip("/")
        self.api_key = api_key

    def call(self, method: str, path: str, body: object = None, admin: bool = False) -> tuple[int, dict]:
        headers = {"Content-Type": "application/json"}
        if admin:
            headers["X-API-Key"] = self.api_key
        request = urllib.request.Request(
            self.gateway + path,
            method=method,
            headers=headers,
            data=None if body is None else json.dumps(body).encode(),
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                return exc.code, json.loads(raw)
            except ValueError:
                return exc.code, {"raw": raw.decode(errors="replace")}


def check(condition: bool, label: str, detail: object = "") -> None:
    print(f"  {'ok  ' if condition else 'FAIL'} {label}" + (f": {detail}" if detail != "" else ""))
    if not condition:
        sys.exit(1)


def poll(fetch, done, timeout: float, what: str) -> dict:
    deadline = time.time() + timeout
    while True:
        body = fetch()
        if done(body):
            return body
        if time.time() > deadline:
            check(False, f"{what} finished within {timeout:.0f}s", body)
        time.sleep(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", default="http://localhost:8080")
    parser.add_argument("--api-key", default="dev-admin-secret-key-12345")
    parser.add_argument("--symbol", default="BTC/USDT")
    parser.add_argument("--days", type=int, default=120, help="Days of 1h candles to sync")
    args = parser.parse_args()
    client = Client(args.gateway, args.api_key)

    print("Gateway")
    check(client.call("GET", "/gateway/health")[0] == 200, "gateway is up")
    check(client.call("GET", "/api/market/v1/metrics")[0] == 404, "metrics are not exposed")
    for service in ("market", "strategy", "backtest"):
        check(client.call("GET", f"/api/{service}/v1/health")[0] == 200, f"{service} service routed")

    print(f"Market data ({args.symbol} 1h)")
    status, _ = client.call("POST", "/api/market/v1/admin/sync", {"symbol": args.symbol, "timeframe": "1h"})
    check(status == 401, "sync without an API key is rejected", status)
    start = int(time.time() * 1000) - args.days * DAY_MS
    status, sync = client.call(
        "POST", "/api/market/v1/admin/sync", {"symbol": args.symbol, "timeframe": "1h", "start_ts": start}, admin=True
    )
    check(status == 202, "sync accepted", status)
    run = poll(
        lambda: client.call("GET", f"/api/market/v1/admin/sync/{sync['run_id']}", admin=True)[1],
        lambda body: body.get("status") in ("DONE", "FAILED"),
        300,
        "sync",
    )
    check(run["status"] == "DONE", "sync completed", run.get("error") or f"{run['candles_added']} candles added")

    encoded = args.symbol.replace("/", "%2F")
    coverage = client.call("GET", f"/api/market/v1/data-status?symbol={encoded}&timeframe=1h")[1]
    check(coverage["total_candles"] > 0, "candles are stored", coverage["total_candles"])
    last_ts = coverage["last_ts"]
    candles = client.call(
        "GET", f"/api/market/v1/candles?symbol={encoded}&timeframe=1h&start={last_ts - 9 * HOUR_MS}&end={last_ts + HOUR_MS}"
    )[1]
    timestamps = [row[0] for row in candles["data"]]
    check(candles["count"] > 0 and timestamps == sorted(timestamps), "candles are readable and ordered", candles["count"])
    check(last_ts + HOUR_MS <= time.time() * 1000, "no still-forming candle was stored")

    print("Strategy")
    status, invalid = client.call("POST", "/api/strategy/v1/strategies/validate", {"definition": {"entry": {}}})
    check(status == 200 and invalid["valid"] is False, "invalid definition is reported")
    name = f"smoke-test-{uuid.uuid4().hex[:8]}"
    status, strategy = client.call("POST", "/api/strategy/v1/strategies", {"name": name, "definition": DEFINITION})
    check(status == 201, "strategy created", name)

    print("Backtest")
    status, submitted = client.call(
        "POST",
        "/api/backtest/v1/backtests",
        {"strategy_id": strategy["id"], "symbol": args.symbol, "timeframe": "1h", "start_ts": start, "initial_cash": 10000},
    )
    check(status == 202, "backtest queued", submitted.get("status"))
    report = poll(
        lambda: client.call("GET", f"/api/backtest/v1/backtests/{submitted['id']}")[1],
        lambda body: body["status"] in ("SUCCEEDED", "FAILED"),
        120,
        "backtest",
    )
    check(report["status"] == "SUCCEEDED", "worker completed the run", report.get("error") or "")
    summary = report["summary"]
    check(summary["total_bars"] > 0, "bars processed", summary["total_bars"])
    check(len(report["equity_curve"]) > 0, "equity curve stored", len(report["equity_curve"]))
    print(
        f"       return {summary['total_return_pct']}%, sharpe {summary['sharpe_ratio']}, "
        f"max drawdown {summary['max_drawdown_pct']}%, {report['trade_statistics']['closed_trades']} closed trades"
    )
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()
