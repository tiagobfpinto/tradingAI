import os

import api
import bot


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def main():
    host = os.getenv("API_HOST", "0.0.0.0")
    port = int(os.getenv("API_PORT", "5000"))

    # Auto-run bot worker when this web service boots.
    auto_start = env_bool("WEB_SERVICE_AUTO_START", True)
    symbol = os.getenv("SYMBOL", bot.SYMBOL).strip().upper()
    interval_sec = float(os.getenv("BOT_INTERVAL_SEC", str(bot.BOT_INTERVAL_SEC)))
    dry_run = env_bool("BOT_DRY_RUN", bot.BOT_DRY_RUN)

    if auto_start:
        started, message = api.start_worker(symbol=symbol, interval_sec=interval_sec, dry_run=dry_run)
        print(f"[WEB_SERVICE] auto_start={started} message={message} symbol={symbol} interval_sec={interval_sec} dry_run={dry_run}")
    else:
        print("[WEB_SERVICE] auto_start disabled (WEB_SERVICE_AUTO_START=false)")

    print(f"[WEB_SERVICE] serving on http://{host}:{port}")
    api.app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    main()
