-- 003_backtests.sql
-- Schema for the Backtest Service. strategy_id and strategy_version reference the Strategy
-- Service logically, with no foreign key, so the two services can later use separate databases.
-- The definition is snapshotted on each run, which keeps every run reproducible.

CREATE TABLE IF NOT EXISTS backtest_runs (
    id UUID PRIMARY KEY,
    strategy_id UUID NOT NULL,
    strategy_version INTEGER NOT NULL,
    strategy_name VARCHAR(120) NOT NULL,
    definition JSONB NOT NULL,
    exchange VARCHAR(32) NOT NULL,
    symbol VARCHAR(32) NOT NULL,
    timeframe VARCHAR(16) NOT NULL,
    start_ts BIGINT,
    end_ts BIGINT,
    initial_cash DOUBLE PRECISION NOT NULL,
    maker_fee_bps DOUBLE PRECISION NOT NULL,
    taker_fee_bps DOUBLE PRECISION NOT NULL,
    slippage_bps DOUBLE PRECISION NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'QUEUED',
    error TEXT,
    summary JSONB,
    trade_statistics JSONB,
    equity_curve JSONB,
    trades JSONB,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP WITH TIME ZONE,
    finished_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS idx_backtest_runs_created ON backtest_runs(created_at);
CREATE INDEX IF NOT EXISTS ix_backtest_runs_strategy_id ON backtest_runs(strategy_id);
CREATE INDEX IF NOT EXISTS ix_backtest_runs_status ON backtest_runs(status);
