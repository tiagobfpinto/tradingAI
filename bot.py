import os
import time
import math
import argparse
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone

from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

from alpaca.data.historical import StockHistoricalDataClient, CryptoHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, CryptoBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.data.enums import DataFeed

load_dotenv()

API_KEY = os.environ["ALPACA_API_KEY"]
SECRET = os.environ["ALPACA_SECRET_KEY"]

SYMBOL = os.getenv("SYMBOL", "BTC/USD").strip().upper()
RISK_PCT = float(os.getenv("RISK_PCT", "0.01"))
ATR_MULT = float(os.getenv("ATR_MULT", "2.0"))
EMA_FAST = int(os.getenv("EMA_FAST", "50"))
EMA_SLOW = int(os.getenv("EMA_SLOW", "200"))
ATR_PERIOD = int(os.getenv("ATR_PERIOD", "14"))
LOOKBACK_BARS = int(os.getenv("LOOKBACK_BARS", "400"))
MIN_BARS_REQUIRED = int(os.getenv("MIN_BARS_REQUIRED", str(max(EMA_SLOW + ATR_PERIOD + 20, 260))))
DATA_FEED_NAME = os.getenv("ALPACA_DATA_FEED", "iex").strip().lower()
DATA_FEED = {
    "iex": DataFeed.IEX,
    "sip": DataFeed.SIP,
    "otc": DataFeed.OTC,
}.get(DATA_FEED_NAME, DataFeed.IEX)
BOT_INTERVAL_SEC = int(os.getenv("BOT_INTERVAL_SEC", "3600"))
TRAIN_DAYS = int(os.getenv("TRAIN_DAYS", "730"))
TRAIN_COST_BPS = float(os.getenv("TRAIN_COST_BPS", "1.0"))
CRYPTO_QTY_PRECISION = int(os.getenv("CRYPTO_QTY_PRECISION", "6"))
CRYPTO_MIN_QTY = float(os.getenv("CRYPTO_MIN_QTY", "0.0001"))


def parse_int_list(raw: str, default_csv: str) -> list[int]:
    source = raw.strip() if raw and raw.strip() else default_csv
    values: list[int] = []
    for token in source.split(","):
        token = token.strip()
        if not token:
            continue
        values.append(int(token))
    return sorted(set(values))


def parse_float_list(raw: str, default_csv: str) -> list[float]:
    source = raw.strip() if raw and raw.strip() else default_csv
    values: list[float] = []
    for token in source.split(","):
        token = token.strip()
        if not token:
            continue
        values.append(float(token))
    return sorted(set(values))


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


BOT_DRY_RUN = env_bool("BOT_DRY_RUN", default=False)
BOT_ONCE = env_bool("BOT_ONCE", default=False)
TRAIN_FAST_CANDIDATES = parse_int_list(
    os.getenv("TRAIN_FAST_CANDIDATES", ""),
    "20,30,50,80",
)
TRAIN_SLOW_CANDIDATES = parse_int_list(
    os.getenv("TRAIN_SLOW_CANDIDATES", ""),
    "100,150,200,250,300",
)
TRAIN_ATR_MULT_CANDIDATES = parse_float_list(
    os.getenv("TRAIN_ATR_MULT_CANDIDATES", ""),
    "1.5,2.0,2.5,3.0",
)

trading = TradingClient(API_KEY, SECRET, paper=True)
stock_data = StockHistoricalDataClient(API_KEY, SECRET)
crypto_data = CryptoHistoricalDataClient(API_KEY, SECRET)


def log(level: str, message: str):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"{now} [{level}] {message}")


def normalize_symbol(symbol: str) -> str:
    return symbol.strip().upper()


def is_crypto_symbol(symbol: str) -> bool:
    return "/" in normalize_symbol(symbol)


def to_data_symbol(symbol: str) -> str:
    sym = normalize_symbol(symbol)
    if "/" in sym:
        return sym
    if sym.endswith("USD") and len(sym) > 3 and sym.isalnum():
        return f"{sym[:-3]}/USD"
    return sym


def to_trade_symbol(symbol: str) -> str:
    sym = normalize_symbol(symbol)
    if "/" in sym:
        base, quote = sym.split("/", 1)
        return f"{base}{quote}"
    return sym


def ema(s: pd.Series, span: int) -> pd.Series:
    return s.ewm(span=span, adjust=False).mean()

def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["high"]
    low = df["low"]
    close = df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        (high - low),
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def normalize_bars(symbol: str, bars: pd.DataFrame) -> pd.DataFrame:
    if bars.empty:
        return pd.DataFrame()
    candidates = [normalize_symbol(symbol), to_data_symbol(symbol), to_trade_symbol(symbol)]
    df = pd.DataFrame()
    for candidate in candidates:
        try:
            df = bars.xs(candidate, level=0).copy()
            break
        except KeyError:
            continue
    if df.empty:
        return pd.DataFrame()
    df = df.sort_index()
    return df


def fetch_bars(symbol: str, start: datetime, end: datetime, feed: DataFeed | None) -> pd.DataFrame:
    symbol = normalize_symbol(symbol)
    if is_crypto_symbol(symbol):
        req = CryptoBarsRequest(
            symbol_or_symbols=[symbol],
            timeframe=TimeFrame.Hour,
            start=start,
            end=end,
            limit=10000,
        )
        bars = crypto_data.get_crypto_bars(req).df
        return normalize_bars(symbol, bars)

    req = StockBarsRequest(
        symbol_or_symbols=[symbol],
        timeframe=TimeFrame.Hour,
        start=start,
        end=end,
        adjustment="raw",
        feed=feed,
        limit=10000,
    )
    bars = stock_data.get_stock_bars(req).df
    return normalize_bars(symbol, bars)


def get_bars(symbol: str, min_bars: int, preferred_days: int | None = None) -> pd.DataFrame:
    symbol = normalize_symbol(symbol)
    crypto_mode = is_crypto_symbol(symbol)
    end = datetime.now(timezone.utc)
    window_days: list[int] = []

    if preferred_days is not None and preferred_days > 0:
        window_days.append(preferred_days)

    window_days.extend([90, 180, 365, 730, 1095, 1825])

    # Preserve order while removing duplicates.
    seen: set[int] = set()
    unique_windows: list[int] = []
    for days in window_days:
        if days not in seen:
            unique_windows.append(days)
            seen.add(days)

    best_df = pd.DataFrame()
    try:
        for days in unique_windows:
            start = end - timedelta(days=days)
            df = fetch_bars(symbol, start, end, None if crypto_mode else DATA_FEED)
            if not df.empty:
                feed_name = "crypto" if crypto_mode else DATA_FEED.value
                log("INFO", f"DATA window_days={days} bars={len(df)} needed={min_bars} feed={feed_name}")
                if len(df) > len(best_df):
                    best_df = df
                if len(df) >= min_bars:
                    return df

    except Exception as e:
        if crypto_mode:
            raise
        msg = str(e).lower()
        if "subscription does not permit querying recent sip data" in msg and DATA_FEED != DataFeed.IEX:
            log("WARN", "SIP recent data not available on this plan; retrying with IEX feed.")
            best_df = pd.DataFrame()
            for days in unique_windows:
                start = end - timedelta(days=days)
                df = fetch_bars(symbol, start, end, DataFeed.IEX)
                if not df.empty:
                    log("INFO", f"DATA window_days={days} bars={len(df)} needed={min_bars} feed=iex")
                    if len(df) > len(best_df):
                        best_df = df
                    if len(df) >= min_bars:
                        return df
        else:
            raise

    if not best_df.empty and len(best_df) < min_bars:
        log("WARN", f"DATA insufficient after retries bars={len(best_df)} needed={min_bars}")
    return best_df

def get_position_qty(symbol: str) -> float:
    try:
        pos = trading.get_open_position(symbol)
        return float(pos.qty)
    except Exception as e:
        if "position does not exist" in str(e).lower():
            return 0.0
        raise

def get_equity() -> float:
    acct = trading.get_account()
    return float(acct.equity)

def get_market_open(crypto_mode: bool) -> bool | None:
    if crypto_mode:
        return True
    try:
        return bool(trading.get_clock().is_open)
    except Exception:
        return None

def compute_signal(df: pd.DataFrame, ema_fast: int, ema_slow: int, atr_period: int) -> dict:
    if ema_fast >= ema_slow:
        return {"signal": "HOLD", "atr": None, "reason": "invalid_ema_config"}

    df = df.copy()
    df["ema_fast"] = ema(df["close"], ema_fast)
    df["ema_slow"] = ema(df["close"], ema_slow)
    df["atr"] = atr(df, atr_period)

    last = df.iloc[-2]  # use last CLOSED bar (avoid current forming bar)
    ema_fast_v = float(last["ema_fast"])
    ema_slow_v = float(last["ema_slow"])
    atr_v = float(last["atr"])

    if math.isnan(ema_fast_v) or math.isnan(ema_slow_v) or math.isnan(atr_v) or atr_v <= 0:
        return {"signal": "HOLD", "atr": None, "reason": "indicator_nan"}

    signal = "LONG" if ema_fast_v > ema_slow_v else "FLAT"
    return {"signal": signal, "atr": atr_v, "reason": "ok"}

def place_market_order(symbol: str, side: OrderSide, qty: float, crypto_mode: bool):
    if crypto_mode:
        time_in_force = TimeInForce.GTC
        order_qty = round(float(qty), CRYPTO_QTY_PRECISION)
    else:
        time_in_force = TimeInForce.DAY
        order_qty = int(qty)

    order = MarketOrderRequest(
        symbol=symbol,
        qty=order_qty,
        side=side,
        time_in_force=time_in_force,
    )
    return trading.submit_order(order)

def run_once(symbol: str, dry_run: bool) -> dict:
    result = {"decision": "NO_ACTION", "reason": "unknown", "order_id": None}

    symbol = normalize_symbol(symbol)
    data_symbol = to_data_symbol(symbol)
    crypto_mode = is_crypto_symbol(data_symbol)
    trade_symbol = to_trade_symbol(data_symbol) if crypto_mode else data_symbol
    min_bars = max(MIN_BARS_REQUIRED, EMA_SLOW + ATR_PERIOD + 20, 220)

    try:
        df = get_bars(data_symbol, min_bars=min_bars, preferred_days=90)
    except Exception as e:
        result["reason"] = "data_fetch_error"
        log("ERROR", f"NO_ACTION reason=data_fetch_error detail={e}")
        return result

    if df.empty:
        result["reason"] = "no_bars"
        feed_name = "crypto" if crypto_mode else DATA_FEED.value
        log("WARN", f"NO_ACTION reason=no_bars symbol={data_symbol} feed={feed_name}")
        return result

    if len(df) < min_bars:
        result["reason"] = "insufficient_bars"
        log("WARN", f"NO_ACTION reason=insufficient_bars bars={len(df)} needed={min_bars}")
        return result

    info = compute_signal(df, ema_fast=EMA_FAST, ema_slow=EMA_SLOW, atr_period=ATR_PERIOD)
    if info["signal"] == "HOLD":
        result["reason"] = "indicators_not_ready"
        log("WARN", f"NO_ACTION reason=indicators_not_ready detail={info.get('reason')}")
        return result

    try:
        pos_qty = get_position_qty(trade_symbol)
        equity = get_equity()
    except Exception as e:
        result["reason"] = "account_fetch_error"
        log("ERROR", f"NO_ACTION reason=account_fetch_error detail={e}")
        return result
    market_open = get_market_open(crypto_mode)

    # position sizing from ATR
    atr_v = info["atr"]
    risk_dollars = equity * RISK_PCT
    raw_qty = risk_dollars / (ATR_MULT * atr_v)
    if crypto_mode:
        order_qty = round(raw_qty, CRYPTO_QTY_PRECISION)
        min_order_qty = CRYPTO_MIN_QTY
    else:
        order_qty = int(raw_qty)
        min_order_qty = 1.0

    has_position = pos_qty >= (CRYPTO_MIN_QTY if crypto_mode else 1.0)
    close_price = float(df["close"].iloc[-2])

    log(
        "INFO",
        (
            f"STATE symbol={trade_symbol} signal={info['signal']} pos={pos_qty} qty_calc={order_qty} "
            f"atr={atr_v:.4f} close={close_price:.2f} equity={equity:.2f} market_open={market_open} "
            f"ema_fast={EMA_FAST} ema_slow={EMA_SLOW} atr_period={ATR_PERIOD} "
            f"asset_class={'crypto' if crypto_mode else 'stock'}"
        ),
    )

    if market_open is False:
        result["reason"] = "market_closed"
        log("INFO", "NO_ACTION reason=market_closed")
        return result

    if info["signal"] == "LONG" and not has_position:
        if order_qty >= min_order_qty:
            if dry_run:
                result["decision"] = "BUY_DRY_RUN"
                result["reason"] = "dry_run"
                log("INFO", f"BUY_DRY_RUN symbol={trade_symbol} qty={order_qty}")
                return result
            submitted = place_market_order(trade_symbol, OrderSide.BUY, order_qty, crypto_mode=crypto_mode)
            order_id = str(getattr(submitted, "id", "unknown"))
            status = str(getattr(submitted, "status", "unknown"))
            result["decision"] = "BUY_SUBMITTED"
            result["reason"] = "entry_signal"
            result["order_id"] = order_id
            log("INFO", f"BUY_SUBMITTED symbol={trade_symbol} qty={order_qty} order_id={order_id} status={status}")
            return result
        else:
            result["reason"] = "qty_below_min"
            log("INFO", f"NO_ACTION reason=qty_below_min qty_calc={order_qty} min_qty={min_order_qty}")
            return result

    if info["signal"] == "FLAT" and has_position:
        exit_qty = round(pos_qty, CRYPTO_QTY_PRECISION) if crypto_mode else int(pos_qty)
        if dry_run:
            result["decision"] = "SELL_DRY_RUN"
            result["reason"] = "dry_run"
            log("INFO", f"SELL_DRY_RUN symbol={trade_symbol} qty={exit_qty}")
            return result
        submitted = place_market_order(trade_symbol, OrderSide.SELL, exit_qty, crypto_mode=crypto_mode)
        order_id = str(getattr(submitted, "id", "unknown"))
        status = str(getattr(submitted, "status", "unknown"))
        result["decision"] = "SELL_SUBMITTED"
        result["reason"] = "exit_signal"
        result["order_id"] = order_id
        log("INFO", f"SELL_SUBMITTED symbol={trade_symbol} qty={exit_qty} order_id={order_id} status={status}")
        return result

    if info["signal"] == "LONG" and has_position:
        result["reason"] = "already_long"
        log("INFO", f"NO_ACTION reason=already_long current_pos={pos_qty}")
        return result

    if info["signal"] == "FLAT" and not has_position:
        result["reason"] = "already_flat"
        log("INFO", "NO_ACTION reason=already_flat")
        return result

    result["reason"] = "no_rule_match"
    log("WARN", "NO_ACTION reason=no_rule_match")
    return result

def evaluate_params(
    df: pd.DataFrame,
    ema_fast: int,
    ema_slow: int,
    atr_period: int,
    atr_mult: float,
    risk_pct: float,
    cost_bps: float,
    bars_per_year: float,
) -> dict | None:
    if ema_fast >= ema_slow:
        return None

    work = df[["close", "high", "low"]].copy()
    work["ema_fast"] = ema(work["close"], ema_fast)
    work["ema_slow"] = ema(work["close"], ema_slow)
    work["atr"] = atr(work, atr_period)
    work["next_ret"] = work["close"].pct_change().shift(-1)
    work["signal"] = (work["ema_fast"] > work["ema_slow"]).astype(float)

    atr_pct = work["atr"] / work["close"]
    work["weight"] = (risk_pct / (atr_mult * atr_pct)).clip(lower=0.0, upper=1.0)
    work["position"] = work["signal"] * work["weight"]
    work["turnover"] = work["position"].diff().abs().fillna(work["position"].abs())
    work["strategy_ret"] = work["position"] * work["next_ret"] - (work["turnover"] * (cost_bps / 10000.0))
    valid = work.dropna(subset=["strategy_ret"]).copy()

    if len(valid) < 300:
        return None

    equity_curve = (1.0 + valid["strategy_ret"]).cumprod()
    total_return = float(equity_curve.iloc[-1] - 1.0)
    running_peak = equity_curve.cummax()
    max_drawdown = float((equity_curve / running_peak - 1.0).min())

    bar_std = float(valid["strategy_ret"].std())
    if bar_std <= 0:
        sharpe = 0.0
    else:
        sharpe = float((valid["strategy_ret"].mean() / bar_std) * math.sqrt(bars_per_year))

    trade_flips = valid["signal"].diff().abs().fillna(valid["signal"].abs())
    trade_count = int(trade_flips.sum() / 2)

    # Simple objective balancing return, drawdown and risk-adjusted performance.
    score = sharpe + (total_return * 0.25) - (abs(max_drawdown) * 2.0)
    return {
        "ema_fast": ema_fast,
        "ema_slow": ema_slow,
        "atr_mult": atr_mult,
        "atr_period": atr_period,
        "bars": len(valid),
        "total_return": total_return,
        "max_drawdown": max_drawdown,
        "sharpe": sharpe,
        "trades": trade_count,
        "score": score,
    }


def upsert_env_values(env_path: str, updates: dict[str, str]):
    path = Path(env_path)
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
    else:
        lines = []

    remaining = dict(updates)
    new_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in remaining:
            value = remaining.pop(key)
            new_lines.append(f'{key} = "{value}"')
        else:
            new_lines.append(line)

    for key, value in remaining.items():
        new_lines.append(f'{key} = "{value}"')

    path.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")


def run_training(symbol: str, train_days: int, cost_bps: float, apply_best: bool):
    symbol = normalize_symbol(symbol)
    data_symbol = to_data_symbol(symbol)
    crypto_mode = is_crypto_symbol(data_symbol)
    min_train_bars = max(MIN_BARS_REQUIRED * 2, 500)

    try:
        df = get_bars(data_symbol, min_bars=min_train_bars, preferred_days=train_days)
    except Exception as e:
        log("ERROR", f"TRAIN data_fetch_error detail={e}")
        return

    if df.empty:
        log("ERROR", f"TRAIN no_bars symbol={data_symbol}")
        return

    if len(df) < min_train_bars:
        log("WARN", f"TRAIN limited_data bars={len(df)} preferred_needed={min_train_bars}")

    results: list[dict] = []
    combos = 0
    bars_per_year = 365 * 24 if crypto_mode else 252 * 6.5
    for fast in TRAIN_FAST_CANDIDATES:
        for slow in TRAIN_SLOW_CANDIDATES:
            if fast >= slow:
                continue
            for atr_mult in TRAIN_ATR_MULT_CANDIDATES:
                combos += 1
                metrics = evaluate_params(
                    df=df,
                    ema_fast=fast,
                    ema_slow=slow,
                    atr_period=ATR_PERIOD,
                    atr_mult=atr_mult,
                    risk_pct=RISK_PCT,
                    cost_bps=cost_bps,
                    bars_per_year=bars_per_year,
                )
                if metrics is not None:
                    results.append(metrics)

    if not results:
        log("ERROR", f"TRAIN no_valid_results tried_combos={combos}")
        return

    results.sort(key=lambda x: x["score"], reverse=True)
    best = results[0]

    log("INFO", f"TRAIN complete symbol={data_symbol} combos={combos} valid={len(results)}")
    print("Top parameter sets:")
    for rank, row in enumerate(results[:5], start=1):
        print(
            (
                f"{rank}. EMA={row['ema_fast']}/{row['ema_slow']} ATR_MULT={row['atr_mult']:.2f} "
                f"Sharpe={row['sharpe']:.2f} Return={row['total_return']*100:.2f}% "
                f"MaxDD={row['max_drawdown']*100:.2f}% Trades={row['trades']}"
            )
        )

    print(
        (
            f"Best => EMA_FAST={best['ema_fast']} EMA_SLOW={best['ema_slow']} "
            f"ATR_MULT={best['atr_mult']:.2f} Sharpe={best['sharpe']:.2f} "
            f"Return={best['total_return']*100:.2f}% MaxDD={best['max_drawdown']*100:.2f}%"
        )
    )

    if apply_best:
        upsert_env_values(
            ".env",
            {
                "EMA_FAST": str(best["ema_fast"]),
                "EMA_SLOW": str(best["ema_slow"]),
                "ATR_MULT": f"{best['atr_mult']:.2f}",
            },
        )
        log("INFO", "TRAIN wrote best parameters to .env (EMA_FAST, EMA_SLOW, ATR_MULT)")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Alpaca EMA/ATR bot with optional training mode")
    parser.add_argument("--train", action="store_true", help="Run parameter training/backtest instead of live loop")
    parser.add_argument("--apply-best", action="store_true", help="Write best trained params to .env")
    parser.add_argument("--train-days", type=int, default=TRAIN_DAYS, help="Historical window in days for training")
    parser.add_argument("--symbol", default=SYMBOL, help="Ticker symbol, e.g., BTC/USD or SPY")
    parser.add_argument("--cost-bps", type=float, default=TRAIN_COST_BPS, help="Per-trade cost in basis points")
    parser.add_argument("--once", action="store_true", help="Run one cycle and exit")
    parser.add_argument("--dry-run", action="store_true", help="Do not submit real orders")
    parser.add_argument("--interval-sec", type=int, default=None, help="Loop sleep interval in seconds")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    symbol = normalize_symbol(args.symbol)
    data_symbol = to_data_symbol(symbol)
    crypto_mode = is_crypto_symbol(data_symbol)
    dry_run = BOT_DRY_RUN or args.dry_run
    once = BOT_ONCE or args.once
    interval_sec = BOT_INTERVAL_SEC if args.interval_sec is None else args.interval_sec

    if args.train:
        log(
            "INFO",
            (
                f"TRAIN_START symbol={data_symbol} days={args.train_days} "
                f"risk_pct={RISK_PCT} atr_period={ATR_PERIOD} cost_bps={args.cost_bps}"
            ),
        )
        run_training(
            symbol=data_symbol,
            train_days=args.train_days,
            cost_bps=args.cost_bps,
            apply_best=args.apply_best,
        )
    else:
        feed_name = "crypto" if crypto_mode else DATA_FEED.value
        log(
            "INFO",
            (
                f"START symbol={data_symbol} feed={feed_name} interval_sec={interval_sec} "
                f"dry_run={dry_run} once={once} ema={EMA_FAST}/{EMA_SLOW} "
                f"atr_period={ATR_PERIOD} atr_mult={ATR_MULT} min_bars={MIN_BARS_REQUIRED}"
            ),
        )
        while True:
            try:
                run_once(symbol=data_symbol, dry_run=dry_run)
            except Exception as e:
                log("ERROR", str(e))
            if once:
                break
            time.sleep(interval_sec)
