from sqlalchemy.orm import Session
from sqlalchemy import func, text
from datetime import date, timedelta
from types import SimpleNamespace
from time import monotonic
from typing import Optional

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockSnapshotRequest
from alpaca.data.enums import DataFeed

from app.core.config import get_alpaca_credentials
from app.core.market_hours import ny_now
from app.models.intraday import IntradayCandle
from app.models.candles_1m import Candle1m
from app.models.latest_candle_1m import LatestCandle1m
from app.models.history_screener import HistoryScreenerRun, HistoryScreenerResult
from app.schemas.screener import ScreenerFilters


PREVIOUS_CLOSE_CACHE = {}
HISTORY_SCREENER_CACHE = {}
HISTORY_SCREENER_CACHE_SECONDS = 30


def get_sparkline(candles, limit=30):
    """
    Extracts the last N close prices from today's intraday candles.
    Returns them in chronological order for sparkline charts.
    """
    closes = [c.close for c in candles][:limit]  # candles already sorted DESC
    return closes[::-1]  # reverse to chronological


def get_previous_day_last_close(db: Session, symbol: str, session_date: date):
    """Return a recent prior-session 1m close; reject stale deleted history."""
    oldest_acceptable_date = session_date - timedelta(days=7)
    row = (
        db.query(Candle1m.close)
        .filter(
            Candle1m.symbol == symbol,
            func.date(Candle1m.start_time) < session_date,
            func.date(Candle1m.start_time) >= oldest_acceptable_date,
        )
        .order_by(Candle1m.start_time.desc())
        .first()
    )
    return float(row[0]) if row else None


def get_previous_close_map(db: Session, symbols: list[str], session_date: date) -> dict:
    """
    Prefer recent stored history, then fill missing/stale symbols from Alpaca's
    previous_daily_bar snapshot. Cache once per trading date.
    """
    cache_key = session_date.isoformat()
    cached = PREVIOUS_CLOSE_CACHE.get(cache_key)
    if cached is None:
        cached = {}
        PREVIOUS_CLOSE_CACHE.clear()
        PREVIOUS_CLOSE_CACHE[cache_key] = cached

    result = {}
    missing = []
    for symbol in symbols:
        symbol = symbol.upper()
        if symbol in cached:
            result[symbol] = cached[symbol]
            continue

        stored_close = get_previous_day_last_close(db, symbol, session_date)
        if stored_close and stored_close > 0:
            result[symbol] = stored_close
            cached[symbol] = stored_close
        else:
            missing.append(symbol)

    if not missing:
        return result

    api_key, secret_key = get_alpaca_credentials()
    if not api_key or not secret_key:
        return result

    try:
        client = StockHistoricalDataClient(api_key, secret_key)
        for index in range(0, len(missing), 50):
            chunk = missing[index:index + 50]
            request = StockSnapshotRequest(symbol_or_symbols=chunk, feed=DataFeed.IEX)
            snapshots = client.get_stock_snapshot(request)

            for symbol in chunk:
                snapshot = snapshots.get(symbol)
                previous_bar = getattr(snapshot, "previous_daily_bar", None) if snapshot else None
                previous_close = getattr(previous_bar, "close", None) if previous_bar else None
                if previous_close is not None:
                    previous_close = float(previous_close)
                    if previous_close > 0:
                        result[symbol] = previous_close
                        cached[symbol] = previous_close
    except Exception as exc:
        print(f"Previous-close snapshot lookup failed: {exc}")

    return result


def get_previous_n_day_high(db: Session, symbol: str, session_date: date, days: int = 5):
    """Return the highest intraday high across the prior N trading days (excluding session_date)."""
    rows = (
        db.query(
            func.date(Candle1m.start_time).label("session_day"),
            func.max(Candle1m.high).label("day_high"),
        )
        .filter(
            Candle1m.symbol == symbol,
            func.date(Candle1m.start_time) < session_date,
        )
        .group_by(func.date(Candle1m.start_time))
        .order_by(func.date(Candle1m.start_time).desc())
        .limit(days)
        .all()
    )
    highs = [float(row[1]) for row in rows if row[1] is not None]
    return max(highs) if highs else None


def get_previous_n_day_highs_bulk(db: Session, symbols: list[str], session_date: date, days: int):
    """Return {symbol: highest high across prior N trading days}, computed in bulk."""
    if not symbols:
        return {}

    day_field = func.date(Candle1m.start_time)

    daily_highs = (
        db.query(
            Candle1m.symbol.label("symbol"),
            day_field.label("session_day"),
            func.max(Candle1m.high).label("day_high"),
        )
        .filter(
            Candle1m.symbol.in_(symbols),
            day_field < session_date,
        )
        .group_by(Candle1m.symbol, day_field)
        .subquery()
    )

    ranked = (
        db.query(
            daily_highs.c.symbol,
            daily_highs.c.day_high,
            func.row_number()
            .over(
                partition_by=daily_highs.c.symbol,
                order_by=daily_highs.c.session_day.desc(),
            )
            .label("rn"),
        )
        .subquery()
    )

    rows = (
        db.query(
            ranked.c.symbol,
            func.max(ranked.c.day_high).label("n_day_high"),
        )
        .filter(ranked.c.rn <= max(1, int(days)))
        .group_by(ranked.c.symbol)
        .all()
    )

    return {row[0]: float(row[1]) for row in rows if row[1] is not None}


def get_recent_n_day_highs_bulk(db: Session, symbols: list[str], session_date: date, days: int = 5) -> dict:
    """Fetch prior 5-day highs only from a bounded 10-calendar-day range."""
    if not symbols:
        return {}

    start_date = session_date - timedelta(days=10)
    sql = text("""
        SELECT symbol, CAST(start_time AS date) AS session_day, MAX(high) AS day_high
        FROM candles_1m
        WHERE symbol = ANY(CAST(:symbols AS text[]))
          AND start_time >= CAST(:start_date AS timestamptz)
          AND start_time < CAST(:session_date AS timestamptz)
        GROUP BY symbol, CAST(start_time AS date)
        ORDER BY symbol, session_day DESC
    """)

    rows = db.execute(sql, {
        "symbols": [symbol.upper() for symbol in symbols],
        "start_date": start_date.isoformat(),
        "session_date": session_date.isoformat(),
    }).fetchall()

    highs_by_symbol = {}
    seen_days = {}
    for row in rows:
        symbol = str(row.symbol).upper()
        session_day = row.session_day
        seen = seen_days.setdefault(symbol, [])
        if len(seen) >= days:
            continue
        if session_day in seen:
            continue
        seen.append(session_day)
        highs_by_symbol.setdefault(symbol, []).append(float(row.day_high))

    return {
        symbol: max(highs)
        for symbol, highs in highs_by_symbol.items()
        if highs
    }


def run_screener(
    db: Session,
    filters: Optional[ScreenerFilters] = None,
    symbols: Optional[list[str]] = None,
):
    """
    Computes screener metrics for all symbols that have:
    - a latest tick
    - intraday candles for today
    """

    now = ny_now().replace(tzinfo=None)
    today = now.date()

    # Use today's intraday coverage as the source of truth for the live screener.
    live_symbols_query = (
        db.query(IntradayCandle.symbol)
        .filter(func.date(IntradayCandle.timestamp) == today)
        .filter(IntradayCandle.timestamp <= now)
    )
    if symbols:
        live_symbols_query = live_symbols_query.filter(
            IntradayCandle.symbol.in_([symbol.upper() for symbol in symbols])
        )
    live_symbols = [
        row[0]
        for row in live_symbols_query.distinct().all()
        if row and row[0]
    ]
    previous_close_map = get_previous_close_map(db, live_symbols, today)
    results = []

    for sym in live_symbols:
        if filters is not None and filters.symbol and filters.symbol.upper() not in sym.upper():
            continue

        # Get today's candles for this symbol
        candles = (
            db.query(IntradayCandle)
            .filter(
                IntradayCandle.symbol == sym,
                func.date(IntradayCandle.timestamp) == today,
                IntradayCandle.timestamp <= now,
            )
            .order_by(IntradayCandle.timestamp.desc())
            .limit(60)
            .all()
        )

        if not candles:
            continue

        volumes = [c.volume for c in candles]

        latest_candle = candles[0]
        last_price = latest_candle.close
        open_price = candles[-1].open
        session_date = candles[0].timestamp.date()
        reference_close = previous_close_map.get(sym) or open_price
        percent_change = (
            (last_price - reference_close) / reference_close * 100
            if reference_close > 0 else 0
        )

        total_volume = sum(volumes)
        avg_volume = sum(volumes[-20:]) / 20 if len(volumes) >= 20 else total_volume
        rel_volume = total_volume / avg_volume if avg_volume > 0 else 1

        high = max(c.high for c in candles)
        low = min(c.low for c in candles)
        vwap = (
            sum(c.close * c.volume for c in candles) /
            sum(c.volume for c in candles)
            if sum(c.volume for c in candles) > 0 else last_price
        )

        sparkline = get_sparkline(candles, limit=30)

        if filters is not None:
            if filters.min_price is not None and last_price < filters.min_price:
                continue
            if filters.max_price is not None and last_price > filters.max_price:
                continue
            if filters.min_volume is not None and total_volume < filters.min_volume:
                continue
            if filters.price_above_5d_high:
                prev_5d_high = get_previous_n_day_high(db, sym, session_date, days=5)
                if prev_5d_high is None or last_price <= prev_5d_high:
                    continue

        results.append({
            "symbol": sym,
            "open": open_price,
            "last_price": last_price,
            "percent_change": round(percent_change, 2),
            "volume": total_volume,
            "rel_volume": round(rel_volume, 2),
            "high": high,
            "low": low,
            "vwap": round(vwap, 2),
            "sparkline": sparkline,
            "updated_at": latest_candle.timestamp
        })

    return results


def run_breakout_screener(db: Session, lookback_days: int = 5):
    """
    Separate breakout calculation for symbols whose live price is above prior N-day high.
    Uses today's intraday candles for current price and candles_1m for prior-day highs.
    """
    now = ny_now().replace(tzinfo=None)
    today = now.date()
    lookback_days = max(1, min(int(lookback_days or 5), 120))

    live_symbols = [
        row[0]
        for row in (
            db.query(IntradayCandle.symbol)
            .filter(func.date(IntradayCandle.timestamp) == today)
            .filter(IntradayCandle.timestamp <= now)
            .distinct()
            .all()
        )
        if row and row[0]
    ]

    prev_high_map = get_previous_n_day_highs_bulk(db, live_symbols, today, lookback_days)
    previous_close_map = get_previous_close_map(db, live_symbols, today)
    results = []

    for sym in live_symbols:
        candles = (
            db.query(IntradayCandle)
            .filter(
                IntradayCandle.symbol == sym,
                func.date(IntradayCandle.timestamp) == today,
                IntradayCandle.timestamp <= now,
            )
            .order_by(IntradayCandle.timestamp.desc())
            .limit(60)
            .all()
        )

        if not candles:
            continue

        latest_candle = candles[0]
        last_price = latest_candle.close
        prev_high = prev_high_map.get(sym)
        if prev_high is None or last_price <= prev_high:
            continue

        breakout_happened_at = (
            db.query(func.min(IntradayCandle.timestamp))
            .filter(
                IntradayCandle.symbol == sym,
                func.date(IntradayCandle.timestamp) == today,
                IntradayCandle.timestamp <= now,
                IntradayCandle.high > prev_high,
            )
            .scalar()
        )

        volumes = [c.volume for c in candles]
        open_price = candles[-1].open
        session_date = candles[0].timestamp.date()
        reference_close = previous_close_map.get(sym) or open_price
        percent_change = (
            (last_price - reference_close) / reference_close * 100
            if reference_close > 0 else 0
        )

        high = max(c.high for c in candles)
        low = min(c.low for c in candles)
        vwap = (
            sum(c.close * c.volume for c in candles) /
            sum(c.volume for c in candles)
            if sum(c.volume for c in candles) > 0 else last_price
        )

        results.append({
            "symbol": sym,
            "open": open_price,
            "last_price": last_price,
            "percent_change": round(percent_change, 2),
            "volume": sum(volumes),
            "rel_volume": None,
            "high": high,
            "low": low,
            "vwap": round(vwap, 2),
            "sparkline": get_sparkline(candles, limit=30),
            "updated_at": latest_candle.timestamp,
            "breakout_lookback_days": lookback_days,
            "breakout_reference_high": round(prev_high, 2),
            "breakout_happened_at": breakout_happened_at.isoformat() if breakout_happened_at else None,
        })

    return results


def compute_sma(values, period):
    if len(values) < period:
        return None
    return sum(values[:period]) / period


def compute_rsi(closes, period=14):
    if len(closes) < period + 1:
        return None

    gains = []
    losses = []
    for i in range(1, period + 1):
        change = closes[i - 1] - closes[i]
        if change > 0:
            gains.append(change)
        else:
            losses.append(abs(change))

    avg_gain = sum(gains) / period if gains else 0
    avg_loss = sum(losses) / period if losses else 0
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def score_history_screener(closes, volumes, last_price):
    sma_20 = compute_sma(closes, 20)
    sma_50 = compute_sma(closes, 50)
    avg_vol_20 = sum(volumes[:20]) / 20 if len(volumes) >= 20 else None
    rsi = compute_rsi(closes, period=14)
    score = 0

    if sma_20 and last_price > sma_20:
        score += 1
    if sma_50 and last_price > sma_50:
        score += 1
    if avg_vol_20 and volumes[0] > avg_vol_20:
        score += 1
    if rsi is not None and 50 <= rsi <= 70:
        score += 1

    return score, {"sma_20": sma_20, "sma_50": sma_50, "rsi_14": rsi, "avg_vol_20": avg_vol_20}


def is_sma_bullish_crossover(closes):
    if len(closes) < 51:
        return False

    current_20 = compute_sma(closes[0:20], 20)
    current_50 = compute_sma(closes[0:50], 50)
    previous_20 = compute_sma(closes[1:21], 20)
    previous_50 = compute_sma(closes[1:51], 50)

    if None in (current_20, current_50, previous_20, previous_50):
        return False

    return previous_20 <= previous_50 and current_20 > current_50


def is_rsi_bullish_divergence(closes, lookback=10):
    if len(closes) < lookback + 15:
        return False

    latest_rsi = compute_rsi(closes, period=14)
    previous_rsi = compute_rsi(closes[lookback:], period=14)

    if latest_rsi is None or previous_rsi is None:
        return False

    return closes[0] < closes[lookback] and latest_rsi > previous_rsi


def run_history_screener(
    db: Session,
    filters: Optional[ScreenerFilters] = None,
    symbols: Optional[list[str]] = None,
):
    """Compute historical screener metrics with one bulk candle query."""

    filter_key = filters.dict() if filters else None
    cache_key = (repr(filter_key), tuple(sorted(s.upper() for s in symbols)) if symbols else None)
    cached = HISTORY_SCREENER_CACHE.get(cache_key)
    if cached and monotonic() - cached[0] < HISTORY_SCREENER_CACHE_SECONDS:
        return cached[1]

    latest_query = db.query(LatestCandle1m.symbol)
    if filters is not None and filters.symbol:
        latest_query = latest_query.filter(LatestCandle1m.symbol.ilike(f"%{filters.symbol}%"))
    if symbols:
        latest_query = latest_query.filter(
            LatestCandle1m.symbol.in_([symbol.upper() for symbol in symbols])
        )

    live_symbols = [
        str(row[0]).upper()
        for row in latest_query.order_by(LatestCandle1m.symbol.asc()).all()
        if row and row[0]
    ]

    if not live_symbols:
        return []

    lateral_sql = text("""
        SELECT c.symbol, c.start_time, c.open, c.high, c.low, c.close, c.volume
        FROM (SELECT unnest(CAST(:symbols AS text[])) AS symbol) s
        CROSS JOIN LATERAL (
            SELECT h.*
            FROM candles_1m h
            WHERE h.symbol = s.symbol
            ORDER BY h.start_time DESC
            LIMIT 200
        ) c
    """)

    candle_rows = db.execute(lateral_sql, {"symbols": live_symbols}).fetchall()
    candles_by_symbol = {}
    for row in candle_rows:
        candle = SimpleNamespace(
            symbol=row.symbol,
            start_time=row.start_time,
            open=float(row.open),
            high=float(row.high),
            low=float(row.low),
            close=float(row.close),
            volume=int(row.volume),
        )
        candles_by_symbol.setdefault(row.symbol.upper(), []).append(candle)

    if not candles_by_symbol:
        return []

    session_dates = {
        symbol: candles[0].start_time.date()
        for symbol, candles in candles_by_symbol.items()
        if candles
    }
    common_session_date = max(session_dates.values()) if session_dates else ny_now().date()
    prev_high_map = get_recent_n_day_highs_bulk(
        db, live_symbols, common_session_date, days=5
    )

    run = HistoryScreenerRun(config=filter_key)
    db.add(run)
    db.flush()

    results = []
    for sym in sorted(candles_by_symbol):
        candles = candles_by_symbol[sym]
        last_price = float(candles[0].close)
        closes = [float(c.close) for c in candles]
        volumes = [int(c.volume) for c in candles]

        open_price = float(closes[-1])
        session_date = candles[0].start_time.date()

        reference_close = None
        for candle in candles:
            if candle.start_time.date() < session_date:
                reference_close = float(candle.close)
                break
        reference_close = reference_close or open_price

        percent_change = (
            (last_price - reference_close) / reference_close * 100
            if reference_close > 0 else 0
        )

        total_volume = sum(volumes[:60])
        avg_volume = sum(volumes[:20]) / 20 if len(volumes) >= 20 else total_volume
        first_60_volume = sum(c.volume for c in candles[:60])
        vwap = (
            sum(c.close * c.volume for c in candles[:60]) / first_60_volume
            if first_60_volume > 0 else last_price
        )

        score, extra_data = score_history_screener(closes, volumes, last_price)
        volume_ratio = total_volume / avg_volume if avg_volume > 0 else None

        sma_20 = extra_data.get("sma_20")
        sma_50 = extra_data.get("sma_50")
        prev_5d_high = prev_high_map.get(sym)
        rsi = extra_data.get("rsi_14")
        sma_cross = is_sma_bullish_crossover(closes)
        rsi_diverge = is_rsi_bullish_divergence(closes)

        if filters is not None:
            if filters.min_price is not None and last_price < filters.min_price:
                continue
            if filters.max_price is not None and last_price > filters.max_price:
                continue
            if filters.min_volume is not None and total_volume < filters.min_volume:
                continue
            if filters.price_above_sma20 and sma_20 is not None and last_price <= sma_20:
                continue
            if filters.price_above_sma50 and sma_50 is not None and last_price <= sma_50:
                continue
            if filters.price_above_5d_high and (prev_5d_high is None or last_price <= prev_5d_high):
                continue
            if filters.sma_bullish_crossover and not sma_cross:
                continue
            if filters.rsi_min is not None and (rsi is None or rsi < filters.rsi_min):
                continue
            if filters.rsi_max is not None and (rsi is None or rsi > filters.rsi_max):
                continue
            if filters.rsi_bullish_divergence and not rsi_diverge:
                continue
            if filters.avg_volume_ratio_min is not None and (volume_ratio is None or volume_ratio < filters.avg_volume_ratio_min):
                continue
            if filters.min_score is not None and score < filters.min_score:
                continue

        high = max(c.high for c in candles[:60])
        low = min(c.low for c in candles[:60])
        sparkline = get_sparkline(candles, limit=30)
        updated_at = candles[0].start_time

        result = {
            "symbol": sym,
            "open": open_price,
            "last_price": last_price,
            "percent_change": round(percent_change, 2),
            "volume": total_volume,
            "high": high,
            "low": low,
            "vwap": round(vwap, 2),
            "sparkline": sparkline,
            "score": score,
            "rsi": rsi,
            "sma_20": sma_20,
            "sma_50": sma_50,
            "sma_bullish_crossover": sma_cross,
            "rsi_bullish_divergence": rsi_diverge,
            "volume_ratio": round(volume_ratio, 2) if volume_ratio is not None else None,
            "data": extra_data,
            "updated_at": updated_at,
        }

        results.append(result)

        db.add(HistoryScreenerResult(
            history_screener_run_id=run.id,
            symbol=sym,
            scan_date=updated_at,
            last_price=last_price,
            volume=total_volume,
            high=high,
            low=low,
            vwap=round(vwap, 2),
            percent_change=round(percent_change, 2),
            score=score,
            data=extra_data,
            sparkline=sparkline,
        ))

    run.completed_at = func.now()
    db.commit()

    HISTORY_SCREENER_CACHE[cache_key] = (monotonic(), results)
    if len(HISTORY_SCREENER_CACHE) > 20:
        oldest_key = min(HISTORY_SCREENER_CACHE, key=lambda key: HISTORY_SCREENER_CACHE[key][0])
        HISTORY_SCREENER_CACHE.pop(oldest_key, None)

    return results


def clear_history_screener_cache():
    """Clear cached history screener results after a data rebuild."""
    HISTORY_SCREENER_CACHE.clear()
