import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

from flask import Flask, jsonify, request

import bot


app = Flask(__name__)
state_lock = threading.Lock()
stop_event = threading.Event()
worker_thread: threading.Thread | None = None

state: dict[str, Any] = {
    "running": False,
    "symbol": bot.SYMBOL,
    "interval_sec": bot.BOT_INTERVAL_SEC,
    "dry_run": bot.BOT_DRY_RUN,
    "started_at": None,
    "last_run_at": None,
    "last_result": None,
    "last_error": None,
    "run_count": 0,
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_interval(raw_value: Any) -> float:
    value = float(raw_value)
    if value < 1.0 or value > 86400.0:
        raise ValueError("interval_sec must be between 1 and 86400")
    return value


def snapshot_state() -> dict[str, Any]:
    with state_lock:
        out = dict(state)
    out["thread_alive"] = bool(worker_thread and worker_thread.is_alive())
    return out


def bot_loop(symbol: str, interval_sec: float, dry_run: bool):
    while not stop_event.is_set():
        started = time.time()
        try:
            result = bot.run_once(symbol=symbol, dry_run=dry_run)
            with state_lock:
                state["last_result"] = result
                state["last_error"] = None
                state["last_run_at"] = now_iso()
                state["run_count"] = int(state["run_count"]) + 1
        except Exception as exc:
            with state_lock:
                state["last_error"] = str(exc)
                state["last_run_at"] = now_iso()

        elapsed = time.time() - started
        wait_time = interval_sec - elapsed
        if wait_time > 0:
            stop_event.wait(wait_time)

    with state_lock:
        state["running"] = False


@app.after_request
def add_cors_headers(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
    return resp


@app.route("/", methods=["GET"])
def root():
    return jsonify(
        {
            "service": "aiTrader bot controller",
            "routes": {
                "status": "GET /bot/status",
                "start": "POST /bot/start",
                "stop": "POST /bot/stop",
                "run_once": "POST /bot/run-once",
            },
        }
    )


@app.route("/bot/status", methods=["GET"])
def get_status():
    return jsonify(snapshot_state())


@app.route("/bot/start", methods=["POST"])
def start_bot():
    global worker_thread
    payload = request.get_json(silent=True) or {}

    symbol = str(payload.get("symbol", bot.SYMBOL)).strip().upper()
    dry_run = bool(payload.get("dry_run", bot.BOT_DRY_RUN))
    try:
        interval_sec = parse_interval(payload.get("interval_sec", bot.BOT_INTERVAL_SEC))
    except (TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    with state_lock:
        if state["running"]:
            return jsonify({"ok": False, "error": "bot is already running", "state": dict(state)}), 409

        state["running"] = True
        state["symbol"] = symbol
        state["interval_sec"] = interval_sec
        state["dry_run"] = dry_run
        state["started_at"] = now_iso()
        state["last_error"] = None

    stop_event.clear()
    worker_thread = threading.Thread(
        target=bot_loop,
        args=(symbol, interval_sec, dry_run),
        daemon=True,
        name="bot-worker",
    )
    worker_thread.start()

    return jsonify({"ok": True, "message": "bot started", "state": snapshot_state()})


@app.route("/bot/stop", methods=["POST"])
def stop_bot():
    global worker_thread
    stop_event.set()

    thread_ref = worker_thread
    if thread_ref and thread_ref.is_alive():
        thread_ref.join(timeout=2.5)

    with state_lock:
        state["running"] = False

    return jsonify({"ok": True, "message": "bot stopped", "state": snapshot_state()})


@app.route("/bot/run-once", methods=["POST"])
def run_once():
    payload = request.get_json(silent=True) or {}
    symbol = str(payload.get("symbol", state.get("symbol", bot.SYMBOL))).strip().upper()
    dry_run = bool(payload.get("dry_run", state.get("dry_run", bot.BOT_DRY_RUN)))

    try:
        result = bot.run_once(symbol=symbol, dry_run=dry_run)
    except Exception as exc:
        with state_lock:
            state["last_error"] = str(exc)
            state["last_run_at"] = now_iso()
        return jsonify({"ok": False, "error": str(exc), "state": snapshot_state()}), 500

    with state_lock:
        state["symbol"] = symbol
        state["dry_run"] = dry_run
        state["last_result"] = result
        state["last_error"] = None
        state["last_run_at"] = now_iso()
        state["run_count"] = int(state["run_count"]) + 1

    return jsonify({"ok": True, "result": result, "state": snapshot_state()})


if __name__ == "__main__":
    host = os.getenv("API_HOST", "0.0.0.0")
    port = int(os.getenv("API_PORT", "5000"))
    app.run(host=host, port=port, debug=False)
