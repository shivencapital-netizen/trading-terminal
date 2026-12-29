CREATE TABLE IF NOT EXISTS rsi_signal_cache (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    signal_date DATE NOT NULL,
    rsi_period INTEGER NOT NULL,
    rsi_level DOUBLE PRECISION NOT NULL,
    direction VARCHAR(10) NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT 'daily',
    open DOUBLE PRECISION,
    last_price DOUBLE PRECISION,
    prev_day_close DOUBLE PRECISION,
    percent_change DOUBLE PRECISION,
    rsi_prev DOUBLE PRECISION,
    rsi_curr DOUBLE PRECISION,
    source_updated_at TIMESTAMP WITH TIME ZONE,
    cached_at TIMESTAMP WITH TIME ZONE NOT NULL
);

ALTER TABLE rsi_signal_cache ADD COLUMN IF NOT EXISTS timeframe VARCHAR(10) NOT NULL DEFAULT 'daily';

ALTER TABLE rsi_signal_cache DROP CONSTRAINT IF EXISTS uq_rsi_signal_cache_unique;
DROP INDEX IF EXISTS uq_rsi_signal_cache_unique;
CREATE UNIQUE INDEX uq_rsi_signal_cache_unique
    ON rsi_signal_cache(symbol, signal_date, rsi_period, rsi_level, direction, timeframe);

DROP INDEX IF EXISTS ix_rsi_signal_cache_query;
CREATE INDEX ix_rsi_signal_cache_query
    ON rsi_signal_cache(signal_date, rsi_period, rsi_level, direction, timeframe);

CREATE INDEX IF NOT EXISTS ix_rsi_signal_cache_symbol
    ON rsi_signal_cache(symbol);
