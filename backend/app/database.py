"""Optional PostgreSQL persistence for the single-user local workspace.

No credentials in source; enable using STOCKLENS_DATABASE_URL.
Research snapshots are append-only. JSONB keeps the exact evidence and price
window used by each run instead of silently replacing it with newer data.
"""
from contextlib import contextmanager
from datetime import datetime
import os
from typing import Literal

from pydantic import BaseModel

from backend.app.market_data import HistoricalPrices
from backend.app.research import ResearchResult, StorageReceipt

METHODOLOGY_VERSION = "0.5.1"
SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS stocklens_research_runs (
        id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        symbol VARCHAR(15) NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        methodology_version TEXT NOT NULL,
        score DOUBLE PRECISION CHECK (score >= 0 AND score <= 10),
        rating TEXT NOT NULL CHECK (rating IN ('BUY', 'NO_BUY', 'INSUFFICIENT_DATA')),
        research_result JSONB NOT NULL,
        price_history JSONB NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS stocklens_research_symbol_time
    ON stocklens_research_runs (symbol, created_at DESC, id DESC)
    """,
    """
    CREATE TABLE IF NOT EXISTS stocklens_watchlist (
        symbol VARCHAR(15) PRIMARY KEY,
        added_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """,
)


class DatabaseUnavailable(Exception):
    """Generic local storage failure; never expose a DSN or driver error."""


class StorageStatus(BaseModel):
    status: Literal["disabled", "ready", "unavailable", "uninitialized"]
    message: str


class RunSummary(BaseModel):
    id: int
    symbol: str
    created_at: datetime
    methodology_version: str
    score: float | None
    rating: Literal["BUY", "NO_BUY", "INSUFFICIENT_DATA"]


class SavedRun(RunSummary):
    research: ResearchResult
    history: HistoricalPrices


class WatchItem(BaseModel):
    symbol: str
    added_at: datetime


def enabled() -> bool:
    return bool(os.environ.get("STOCKLENS_DATABASE_URL", "").strip())


@contextmanager
def connection():
    dsn = os.environ.get("STOCKLENS_DATABASE_URL", "").strip()
    if not dsn:
        raise DatabaseUnavailable("PostgreSQL is not configured.")
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise DatabaseUnavailable("Install the PostgreSQL adapter from backend/requirements.txt.") from exc
    try:
        with psycopg.connect(dsn, connect_timeout=3, row_factory=dict_row,
                             options="-c statement_timeout=5000") as conn:
            yield conn
    except psycopg.Error as exc:
        raise DatabaseUnavailable("PostgreSQL is unavailable or not initialized.") from exc


def initialize() -> None:
    with connection() as conn:
        for statement in SCHEMA:
            conn.execute(statement)


def status() -> StorageStatus:
    if not enabled():
        return StorageStatus(status="disabled", message="Configure local PostgreSQL to save research and watchlists.")
    try:
        with connection() as conn:
            row = conn.execute("""
                SELECT to_regclass('stocklens_research_runs') IS NOT NULL AS runs,
                       to_regclass('stocklens_watchlist') IS NOT NULL AS watchlist
            """).fetchone()
        if row and row["runs"] and row["watchlist"]:
            return StorageStatus(status="ready", message="PostgreSQL connected.")
        return StorageStatus(status="uninitialized", message="Initialize the PaperBull database schema.")
    except DatabaseUnavailable:
        return StorageStatus(status="unavailable", message="PostgreSQL unavailable; research can still run.")


def save_research(result: ResearchResult, history: HistoricalPrices) -> StorageReceipt:
    if not enabled():
        return StorageReceipt(status="disabled", message="Database not configured; this analysis was not saved.")
    try:
        with connection() as conn:
            row = conn.execute("""
                INSERT INTO stocklens_research_runs
                    (symbol, methodology_version, score, rating, research_result, price_history)
                VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb)
                RETURNING id, created_at
            """, (result.symbol, METHODOLOGY_VERSION, result.score, result.rating,
                  result.model_dump_json(exclude={"storage"}), history.model_dump_json())).fetchone()
        return StorageReceipt(status="saved", run_id=row["id"], saved_at=row["created_at"],
                              message="Research and its price window saved.")
    except DatabaseUnavailable:
        return StorageReceipt(status="unavailable", message="Database unavailable; this analysis was not saved.")


def list_runs(limit: int = 25, symbol: str | None = None) -> list[RunSummary]:
    base = "SELECT id, symbol, created_at, methodology_version, score, rating FROM stocklens_research_runs"
    with connection() as conn:
        if symbol is not None:
            rows = conn.execute(base + " WHERE symbol = %s ORDER BY created_at DESC, id DESC LIMIT %s",
                                (symbol, limit)).fetchall()
        else:
            rows = conn.execute(base + " ORDER BY created_at DESC, id DESC LIMIT %s", (limit,)).fetchall()
    return [RunSummary.model_validate(row) for row in rows]


def get_run(run_id: int) -> SavedRun | None:
    with connection() as conn:
        row = conn.execute("""
            SELECT id, symbol, created_at, methodology_version, score, rating, research_result, price_history
            FROM stocklens_research_runs WHERE id = %s
        """, (run_id,)).fetchone()
    if row is None:
        return None
    research = ResearchResult.model_validate(row.pop("research_result"))
    history = HistoricalPrices.model_validate(row.pop("price_history"))
    research.storage = StorageReceipt(status="saved", run_id=row["id"], saved_at=row["created_at"],
                                      message="Stored research snapshot.")
    return SavedRun(**row, research=research, history=history)


def list_watchlist() -> list[WatchItem]:
    with connection() as conn:
        rows = conn.execute("SELECT symbol, added_at FROM stocklens_watchlist ORDER BY added_at DESC, symbol").fetchall()
    return [WatchItem.model_validate(row) for row in rows]


def add_watch(symbol: str) -> None:
    with connection() as conn:
        conn.execute("INSERT INTO stocklens_watchlist (symbol) VALUES (%s) ON CONFLICT (symbol) DO NOTHING", (symbol,))


def remove_watch(symbol: str) -> None:
    with connection() as conn:
        conn.execute("DELETE FROM stocklens_watchlist WHERE symbol = %s", (symbol,))


if __name__ == "__main__":
    # Explicit setup command: python -m backend.app.database
    try:
        initialize()
        print("PaperBull PostgreSQL schema initialized.")
        from backend.app import paper, paper_postgres
        print(paper_postgres.initialize())
        paper.mark_postgres_setup()
    except DatabaseUnavailable as exc:
        raise SystemExit(str(exc)) from None
