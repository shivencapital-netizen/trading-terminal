# app/api/v1/routes_screener.py

"""
Screener API routes.
Provides a GET endpoint that returns computed screener metrics.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import time

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockSnapshotRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.data.enums import DataFeed

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import get_alpaca_credentials
from app.db.session import get_db
from app.schemas.screener import ScreenerFilters
from app.services.screener_engine import run_screener, run_history_screener, run_breakout_screener
from app.services.ma_screener import (
    run_ma_crossover_screener,
    clear_ma_crossover_cache,
    refresh_ma_crossover_cache,
    get_ma_crossover_cache,
)
from app.services.rsi_screener import (
    run_rsi_crossover_screener,
    clear_rsi_crossover_cache,
    refresh_rsi_crossover_cache,
    get_rsi_crossover_cache,
)
from app.services.ath_screener import (
    run_ath_screener,
    clear_ath_screener_cache,
    refresh_ath_screener_cache,
    get_ath_screener_cache,
)

router = APIRouter()

SECTOR_ETFS = [
    ("XLK", "Technology"), ("XLF", "Financials"), ("XLE", "Energy"),
    ("XLV", "Health Care"), ("XLI", "Industrials"), ("XLY", "Consumer Discretionary"),
    ("XLP", "Consumer Staples"), ("XLB", "Materials"), ("XLRE", "Real Estate"),
    ("XLU", "Utilities"), ("XLC", "Communication Services"),
]
SECTOR_MARKET_CACHE = {"time": 0.0, "data": None}
MARKET_DATES_CACHE = {"time": 0.0, "data": None}


@router.get("/run")
def run_screener_endpoint(
    filters: ScreenerFilters = Depends(),
    symbols: Optional[list[str]] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Returns computed screener metrics for all symbols that have:
    - a latest tick
    - intraday candles for today
    """
    results = run_screener(db, filters=filters, symbols=symbols)
    return results


@router.get("/history")
def run_history_screener_endpoint(
    filters: ScreenerFilters = Depends(),
    symbols: Optional[list[str]] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Returns screener metrics based on historical candles in candles_1m.
    """
    results = run_history_screener(db, filters=filters, symbols=symbols)
    return results


@router.get("/breakouts")
def run_breakout_screener_endpoint(
    lookback_days: int = 5,
    db: Session = Depends(get_db),
):
    """
    Separate breakout scan: symbols currently trading above prior N-day high.
    Independent from normal filter criteria.
    """
    results = run_breakout_screener(db, lookback_days=lookback_days)
    return results


@router.get("/ma-cross")
def run_ma_crossover_endpoint(
    fast_period: int = 10,
    slow_period: int = 20,
    fast_ma: str = "SMA",
    slow_ma: str = "SMA",
    direction: str = "above",
    symbol_contains: str | None = None,
    db: Session = Depends(get_db),
):
    """
    Return symbols where fast MA crossed slow MA on the latest trading day.
    Example: fast_period=10, fast_ma=EMA, slow_period=50, slow_ma=EMA, direction=above
    """
    try:
        return run_ma_crossover_screener(
            db,
            fast_period=fast_period,
            slow_period=slow_period,
            fast_ma=fast_ma,
            slow_ma=slow_ma,
            direction=direction,
            symbol_contains=symbol_contains,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.post("/ma-cross/cache/refresh")
def refresh_ma_crossover_cache_endpoint(
    fast_period: int = 10,
    slow_period: int = 20,
    fast_ma: str = "SMA",
    slow_ma: str = "SMA",
    direction: str = "above",
    symbol_contains: str | None = None,
    ma_family: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        return refresh_ma_crossover_cache(
            db,
            fast_period=fast_period,
            slow_period=slow_period,
            fast_ma=fast_ma,
            slow_ma=slow_ma,
            direction=direction,
            symbol_contains=symbol_contains,
            ma_family=ma_family,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.post("/ma-cross/cache/clear")
def clear_ma_crossover_cache_endpoint(
    fast_period: int = 10,
    slow_period: int = 20,
    fast_ma: str = "SMA",
    slow_ma: str = "SMA",
    direction: str = "above",
    symbol_contains: str | None = None,
    ma_family: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        return clear_ma_crossover_cache(
            db,
            fast_period=fast_period,
            slow_period=slow_period,
            fast_ma=fast_ma,
            slow_ma=slow_ma,
            direction=direction,
            symbol_contains=symbol_contains,
            ma_family=ma_family,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.get("/ma-cross/cache")
def get_ma_crossover_cache_endpoint(
    fast_period: int = 10,
    slow_period: int = 20,
    fast_ma: str = "SMA",
    slow_ma: str = "SMA",
    direction: str = "above",
    symbol_contains: str | None = None,
    ma_family: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        return get_ma_crossover_cache(
            db,
            fast_period=fast_period,
            slow_period=slow_period,
            fast_ma=fast_ma,
            slow_ma=slow_ma,
            direction=direction,
            symbol_contains=symbol_contains,
            ma_family=ma_family,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.get("/rsi-cross")
def run_rsi_crossover_endpoint(
    rsi_period: int = 14,
    rsi_level: float = 59,
    direction: str = "above",
    symbol_contains: str | None = None,
    db: Session = Depends(get_db),
):
    """
    Return symbols where RSI crossed a threshold on the latest trading day.
    Example: rsi_period=14, rsi_level=59, direction=above
    """
    try:
        return run_rsi_crossover_screener(
            db,
            rsi_period=rsi_period,
            rsi_level=rsi_level,
            direction=direction,
            symbol_contains=symbol_contains,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.post("/rsi-cross/cache/refresh")
def refresh_rsi_crossover_cache_endpoint(
    rsi_period: int = 14,
    rsi_level: float = 59,
    direction: str = "above",
    symbol_contains: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        return refresh_rsi_crossover_cache(
            db,
            rsi_period=rsi_period,
            rsi_level=rsi_level,
            direction=direction,
            symbol_contains=symbol_contains,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.post("/rsi-cross/cache/clear")
def clear_rsi_crossover_cache_endpoint(
    rsi_period: int = 14,
    rsi_level: float = 59,
    direction: str = "above",
    symbol_contains: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        return clear_rsi_crossover_cache(
            db,
            rsi_period=rsi_period,
            rsi_level=rsi_level,
            direction=direction,
            symbol_contains=symbol_contains,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.get("/rsi-cross/cache")
def get_rsi_crossover_cache_endpoint(
    rsi_period: int = 14,
    rsi_level: float = 59,
    direction: str = "above",
    symbol_contains: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        return get_rsi_crossover_cache(
            db,
            rsi_period=rsi_period,
            rsi_level=rsi_level,
            direction=direction,
            symbol_contains=symbol_contains,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.get("/ath-cross")
def run_ath_screener_endpoint(
    direction: str = "above",
    symbol_contains: str | None = None,
    min_history_days: int = 30,
    db: Session = Depends(get_db),
):
    try:
        return run_ath_screener(
            db,
            direction=direction,
            symbol_contains=symbol_contains,
            min_history_days=min_history_days,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.post("/ath-cross/cache/refresh")
def refresh_ath_screener_cache_endpoint(
    direction: str = "above",
    symbol_contains: str | None = None,
    min_history_days: int = 30,
    db: Session = Depends(get_db),
):
    try:
        return refresh_ath_screener_cache(
            db,
            direction=direction,
            symbol_contains=symbol_contains,
            min_history_days=min_history_days,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.post("/ath-cross/cache/clear")
def clear_ath_screener_cache_endpoint(
    direction: str = "above",
    symbol_contains: str | None = None,
    min_history_days: int = 30,
    db: Session = Depends(get_db),
):
    try:
        return clear_ath_screener_cache(
            db,
            direction=direction,
            symbol_contains=symbol_contains,
            min_history_days=min_history_days,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.get("/ath-cross/cache")
def get_ath_screener_cache_endpoint(
    direction: str = "above",
    symbol_contains: str | None = None,
    min_history_days: int = 30,
    db: Session = Depends(get_db),
):
    try:
        return get_ath_screener_cache(
            db,
            direction=direction,
            symbol_contains=symbol_contains,
            min_history_days=min_history_days,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.get("/test")
def test_screener():
    """
    Simple test endpoint to verify router is working.
    """
    return {"message": "Screener router working"}


@router.get("/sectors")
def get_sector_market():
    """Return sector ETF intraday movement for the Market right panel."""
    if SECTOR_MARKET_CACHE["data"] is not None and time.monotonic() - SECTOR_MARKET_CACHE["time"] < 60:
        return SECTOR_MARKET_CACHE["data"]

    api_key, secret_key = get_alpaca_credentials()
    if not api_key or not secret_key:
        raise HTTPException(status_code=503, detail="Alpaca credentials are not configured")

    symbols = [symbol for symbol, _ in SECTOR_ETFS]
    client = StockHistoricalDataClient(api_key, secret_key)
    now_ny = datetime.now(ZoneInfo("America/New_York"))

    try:
        snapshots = client.get_stock_snapshot(
            StockSnapshotRequest(symbol_or_symbols=symbols, feed=DataFeed.IEX)
        )
        bars = client.get_stock_bars(StockBarsRequest(
            symbol_or_symbols=symbols,
            timeframe=getattr(TimeFrame, "Minute"),
            start=(now_ny - timedelta(hours=7)).astimezone(ZoneInfo("UTC")),
            end=now_ny.astimezone(ZoneInfo("UTC")),
            feed=DataFeed.IEX,
        ))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Alpaca sector data error: {exc}")

    frame = getattr(bars, "df", None)
    results = []

    for symbol, name in SECTOR_ETFS:
        snapshot = snapshots.get(symbol)
        minute_bar = getattr(snapshot, "minute_bar", None) if snapshot else None
        daily_bar = getattr(snapshot, "daily_bar", None) if snapshot else None
        previous_bar = getattr(snapshot, "previous_daily_bar", None) if snapshot else None

        price = getattr(minute_bar, "close", None)
        if price is None:
            price = getattr(daily_bar, "close", None)
        previous_close = getattr(previous_bar, "close", None)

        change_percent = None
        if price is not None and previous_close:
            change_percent = round((float(price) - float(previous_close)) / float(previous_close) * 100, 2)

        change_15m_percent = None
        if frame is not None and not frame.empty:
            try:
                closes = frame.xs(symbol, level=0)["close"].tail(16).tolist()
                if len(closes) == 16 and closes[0]:
                    change_15m_percent = round((float(closes[-1]) - float(closes[0])) / float(closes[0]) * 100, 3)
            except Exception:
                pass

        if change_15m_percent is None:
            alert = "WAIT"
        elif change_15m_percent >= 0.15:
            alert = "UP"
        elif change_15m_percent <= -0.15:
            alert = "DOWN"
        elif change_15m_percent >= 0.05:
            alert = "UP"
        elif change_15m_percent <= -0.05:
            alert = "DOWN"
        else:
            alert = "FLAT"

        results.append({
            "symbol": symbol,
            "name": name,
            "price": float(price) if price is not None else None,
            "change_percent": change_percent,
            "change_15m_percent": change_15m_percent,
            "alert": alert,
        })

    results.sort(key=lambda row: abs(row["change_15m_percent"] or 0), reverse=True)
    SECTOR_MARKET_CACHE.update({"time": time.monotonic(), "data": results})
    return results


def _next_fomc_meeting(now: datetime):
    meetings = [
        datetime(2026, 9, 16, tzinfo=ZoneInfo("America/New_York")),
        datetime(2026, 10, 29, tzinfo=ZoneInfo("America/New_York")),
        datetime(2026, 12, 10, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 1, 28, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 3, 18, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 5, 13, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 6, 17, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 7, 29, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 9, 23, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 11, 4, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 12, 16, tzinfo=ZoneInfo("America/New_York")),
    ]
    return next((meeting for meeting in meetings if meeting.date() >= now.date()), meetings[-1])


def _next_nyse_holiday(now: datetime):
    holidays = [
        datetime(2027, 1, 1, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 1, 18, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 2, 15, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 3, 26, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 5, 31, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 6, 18, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 7, 5, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 9, 6, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 11, 11, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 11, 25, tzinfo=ZoneInfo("America/New_York")),
        datetime(2027, 12, 24, tzinfo=ZoneInfo("America/New_York")),
    ]
    return next((holiday for holiday in holidays if holiday.date() >= now.date()), holidays[-1])


@router.get("/market-dates")
def get_market_dates():
    """Return upcoming Fed, CPI, FOMC-minutes, and market-holiday dates."""
    if MARKET_DATES_CACHE["data"] is not None and time.monotonic() - MARKET_DATES_CACHE["time"] < 3600:
        return MARKET_DATES_CACHE["data"]

    now = datetime.now(ZoneInfo("America/New_York"))
    fomc = _next_fomc_meeting(now)

    cpi = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    while cpi.weekday() != 1 or cpi.day > 21:
        cpi += timedelta(days=1)

    fomc_minutes = fomc + timedelta(days=21)
    holiday = _next_nyse_holiday(now)

    data = {
        "updated_at": now.isoformat(),
        "dates": [
            {"label": "Next Fed meeting", "value": fomc.strftime("%b %d, %Y")},
            {"label": "Next CPI release", "value": cpi.strftime("%b %d, %Y")},
            {"label": "Next economic data", "value": f"{fomc_minutes.strftime('%b %d, %Y')} - FOMC minutes"},
            {"label": "Next US market holiday", "value": holiday.strftime("%b %d, %Y")},
        ],
    }
    MARKET_DATES_CACHE.update({"time": time.monotonic(), "data": data})
    return data
