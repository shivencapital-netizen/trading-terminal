from .session import engine
from .base_class import Base
from sqlalchemy import inspect, text

# Import all models so SQLAlchemy registers them.
# `app.models.models` includes GreeksSnapshot and other shared models.
from app.models.instrument import Instrument
from app.models.ticks import Tick
from app.models.latest_tick import LatestTick
from app.models.candles_1m import Candle1m
from app.models.latest_candle_1m import LatestCandle1m
from app.models.symbol_load_summary import SymbolLoadSummary
from app.models.ma_signal_cache import MASignalCache
from app.models.rsi_signal_cache import RSISignalCache
from app.models.ath_signal_cache import ATHSignalCache
from app.models.history_screener import HistoryScreenerRun, HistoryScreenerResult
from app.models.backtest_conversation import BacktestConversation
from app.models.intraday_rsi_monitor import IntradayRsiMonitor, IntradayRsiAlert
from app.models import models

def init_db():
    if inspect(engine).has_table("rsi_signal_cache"):
        columns = {column["name"] for column in inspect(engine).get_columns("rsi_signal_cache")}
        if "timeframe" not in columns:
            with engine.begin() as connection:
                connection.execute(
                    text("ALTER TABLE rsi_signal_cache ADD COLUMN timeframe VARCHAR(10) NOT NULL DEFAULT 'daily'")
                )
                connection.execute(text("ALTER TABLE rsi_signal_cache DROP CONSTRAINT IF EXISTS uq_rsi_signal_cache_unique"))
                connection.execute(text("DROP INDEX IF EXISTS uq_rsi_signal_cache_unique"))
                connection.execute(text("DROP INDEX IF EXISTS ix_rsi_signal_cache_query"))
    Base.metadata.create_all(bind=engine)
    columns = {column["name"] for column in inspect(engine).get_columns("intraday_rsi_monitors")}
    if "timeframe" not in columns:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE intraday_rsi_monitors ADD COLUMN timeframe VARCHAR(10) NOT NULL DEFAULT '5m'")
            )
