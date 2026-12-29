from datetime import datetime, time, timedelta
import os
import threading
from zoneinfo import ZoneInfo

import requests
from sqlalchemy.orm import Session

from app.core.market_hours import is_regular_market_hours
from app.models.instrument import Instrument
from app.models.candles_1m import Candle1m
from app.models.intraday import IntradayCandle
from app.models.intraday_rsi_monitor import IntradayRsiAlert, IntradayRsiMonitor

EASTERN_TZ = ZoneInfo("America/New_York")
TIMEFRAME_MINUTES = {"5m": 5, "15m": 15, "1h": 60, "1d": 390}
_worker_lock = threading.Lock()
_worker_thread: threading.Thread | None = None
_worker_stop_event = threading.Event()


def _rsi_values(closes: list[float], period: int) -> list[float | None]:
    values: list[float | None] = [None] * len(closes)
    if len(closes) <= period:
        return values

    gains = [max(closes[index] - closes[index - 1], 0.0) for index in range(1, len(closes))]
    losses = [max(closes[index - 1] - closes[index], 0.0) for index in range(1, len(closes))]
    average_gain = sum(gains[:period]) / period
    average_loss = sum(losses[:period]) / period

    def value() -> float:
        if average_loss == 0:
            return 100.0
        if average_gain == 0:
            return 0.0
        return 100.0 - (100.0 / (1.0 + average_gain / average_loss))

    values[period] = value()
    for index in range(period, len(gains)):
        average_gain = ((average_gain * (period - 1)) + gains[index]) / period
        average_loss = ((average_loss * (period - 1)) + losses[index]) / period
        values[index + 1] = value()
    return values


def _monitor_symbols(db: Session, monitor: IntradayRsiMonitor) -> list[str]:
    configured = [str(symbol).strip().upper() for symbol in (monitor.symbols or []) if str(symbol).strip()]
    if "ALL" not in configured:
        return sorted(set(configured))
    return [row[0].upper() for row in db.query(Instrument.symbol).order_by(Instrument.symbol).all() if row[0]]


def _send_sms(monitor: IntradayRsiMonitor, alert: IntradayRsiAlert) -> None:
    account_sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN", "")
    from_number = os.getenv("TWILIO_FROM_NUMBER", "")
    if not all((account_sid, auth_token, from_number, monitor.sms_phone)):
        raise RuntimeError("SMS is enabled but Twilio credentials/from number/recipient are not configured.")

    direction = "crossed above" if alert.direction == "up" else "crossed below"
    body = (
        f"{alert.symbol} RSI({alert.rsi_period}) {direction} {alert.rsi_level:g}: "
        f"{alert.rsi_previous:.2f} -> {alert.rsi_current:.2f} at "
        f"{alert.candle_timestamp.strftime('%H:%M ET')} (close ${alert.close:.2f})"
    )
    response = requests.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
        data={"To": monitor.sms_phone, "From": from_number, "Body": body},
        auth=(account_sid, auth_token),
        timeout=(3, 10),
    )
    if not response.ok:
        raise RuntimeError(f"Twilio returned {response.status_code}: {response.text[:500]}")


def _aggregate_candles(candles: list, timeframe: str, now: datetime) -> list:
    interval = TIMEFRAME_MINUTES[timeframe]
    buckets: dict[datetime, object] = {}
    session_open_minutes = 9 * 60 + 30
    for candle in candles:
        candle_time = candle.timestamp
        if candle_time.tzinfo is not None:
            candle_time = candle_time.astimezone(EASTERN_TZ).replace(tzinfo=None)
        candle_minutes = candle_time.hour * 60 + candle_time.minute
        bucket_offset = (candle_minutes - session_open_minutes) // interval
        bucket_start = datetime.combine(candle_time.date(), time(9, 30)) + timedelta(minutes=bucket_offset * interval)
        if timeframe != "1d" and bucket_start + timedelta(minutes=interval) > now:
            continue
        buckets[bucket_start] = candle
    return [buckets[key] for key in sorted(buckets)]


def _daily_source_candles(db: Session, symbol: str, now: datetime) -> list[IntradayCandle]:
    start = (now - timedelta(days=40)).replace(tzinfo=EASTERN_TZ)
    rows = (
        db.query(Candle1m)
        .filter(Candle1m.symbol == symbol, Candle1m.start_time >= start)
        .order_by(Candle1m.start_time)
        .all()
    )
    daily: dict[datetime.date, Candle1m] = {}
    for row in rows:
        local_date = row.start_time.astimezone(EASTERN_TZ).date()
        daily[local_date] = row
    return [
        IntradayCandle(timestamp=datetime.combine(day, time(16, 0)), close=float(row.close))
        for day, row in sorted(daily.items())
    ]


def _intraday_source_candles(db: Session, symbol: str, now: datetime) -> list[Candle1m]:
    start = (now - timedelta(days=25)).replace(tzinfo=EASTERN_TZ)
    rows = (
        db.query(Candle1m.start_time, Candle1m.close)
        .filter(Candle1m.symbol == symbol, Candle1m.start_time >= start)
        .order_by(Candle1m.start_time.desc())
        .limit(1500)
        .all()
    )
    return [
        IntradayCandle(timestamp=row.start_time, close=float(row.close))
        for row in sorted(rows, key=lambda row: row.start_time)
    ]


def evaluate_active_monitors(db: Session) -> int:
    if not is_regular_market_hours():
        return 0

    now = datetime.now(EASTERN_TZ).replace(tzinfo=None)
    session_start = datetime.combine(now.date(), time(9, 30))
    alerts_created = 0
    monitors = db.query(IntradayRsiMonitor).filter(IntradayRsiMonitor.is_active.is_(True)).all()

    for monitor in monitors:
        try:
            for symbol in _monitor_symbols(db, monitor):
                candles = (
                    db.query(IntradayCandle)
                    .filter(
                        IntradayCandle.symbol == symbol,
                        IntradayCandle.timeframe == "1m",
                        IntradayCandle.timestamp >= session_start,
                        IntradayCandle.timestamp <= now,
                    )
                    .order_by(IntradayCandle.timestamp)
                    .all()
                )
                if monitor.timeframe == "1d":
                    historical = _daily_source_candles(db, symbol, datetime.now(EASTERN_TZ))
                    current_day = _aggregate_candles(candles, "1d", now)
                    current_days = {candle.timestamp.date() for candle in current_day}
                    period_candles = [
                        candle for candle in historical
                        if candle.timestamp.date() not in current_days
                    ] + current_day
                else:
                    historical = _intraday_source_candles(db, symbol, datetime.now(EASTERN_TZ))
                    current_date = now.date()
                    historical = [
                        candle for candle in historical
                        if candle.start_time.astimezone(EASTERN_TZ).date() != current_date
                    ]
                    period_candles = _aggregate_candles(
                        historical + candles,
                        monitor.timeframe,
                        now,
                    )
                if len(period_candles) <= monitor.rsi_period:
                    continue

                closes = [float(candle.close) for candle in period_candles]
                rsi = _rsi_values(closes, monitor.rsi_period)
                current = rsi[-1]
                previous = rsi[-2]
                if current is None or previous is None:
                    continue

                crossings = []
                if monitor.direction in ("both", "up") and previous < monitor.rsi_level <= current:
                    crossings.append("up")
                if monitor.direction in ("both", "down") and previous > monitor.rsi_level >= current:
                    crossings.append("down")

                for direction in crossings:
                    candle = period_candles[-1]
                    exists = db.query(IntradayRsiAlert.id).filter(
                        IntradayRsiAlert.monitor_id == monitor.id,
                        IntradayRsiAlert.symbol == symbol,
                        IntradayRsiAlert.direction == direction,
                        IntradayRsiAlert.candle_timestamp == candle.timestamp,
                    ).first()
                    if exists:
                        continue

                    alert = IntradayRsiAlert(
                        monitor_id=monitor.id,
                        symbol=symbol,
                        direction=direction,
                        rsi_period=monitor.rsi_period,
                        rsi_level=monitor.rsi_level,
                        rsi_previous=round(previous, 4),
                        rsi_current=round(current, 4),
                        close=round(float(candle.close), 4),
                        candle_timestamp=candle.timestamp,
                    )
                    db.add(alert)
                    db.commit()
                    db.refresh(alert)
                    alerts_created += 1
                    if monitor.sms_enabled:
                        try:
                            _send_sms(monitor, alert)
                        except Exception as sms_error:
                            monitor.last_error = f"SMS error: {sms_error}"
                            db.commit()

            monitor.last_checked_at = now
            db.commit()
        except Exception as error:
            db.rollback()
            monitor.last_error = str(error)[:1000]
            monitor.last_checked_at = now
            db.commit()

    return alerts_created


def _monitor_loop(interval_seconds: int) -> None:
    from app.db.session import SessionLocal

    while not _worker_stop_event.is_set():
        db = SessionLocal()
        try:
            created = evaluate_active_monitors(db)
            if created:
                print(f"📣 Intraday RSI alerts created: {created}")
        except Exception as error:
            print(f"❌ Intraday RSI monitor error: {error}")
        finally:
            db.close()
        _worker_stop_event.wait(interval_seconds)


def start_intraday_rsi_monitoring(interval_seconds: int = 60) -> bool:
    global _worker_thread
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        if db.query(IntradayRsiMonitor.id).filter(IntradayRsiMonitor.is_active.is_(True)).first() is None:
            return False
    finally:
        db.close()

    with _worker_lock:
        if _worker_thread and _worker_thread.is_alive():
            return False
        _worker_stop_event.clear()
        _worker_thread = threading.Thread(
            target=_monitor_loop,
            args=(interval_seconds,),
            daemon=True,
            name="intraday-rsi-monitor",
        )
        _worker_thread.start()
        return True


def stop_intraday_rsi_monitoring() -> bool:
    global _worker_thread
    with _worker_lock:
        worker = _worker_thread
        if not worker or not worker.is_alive():
            _worker_thread = None
            return False
        _worker_stop_event.set()

    worker.join(timeout=10)
    with _worker_lock:
        if not worker.is_alive():
            _worker_thread = None
    return True
