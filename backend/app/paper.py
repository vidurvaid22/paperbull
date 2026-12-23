"""Local paper-trading ledger. No broker, no real orders, no paid API.

Prices are reported intraday observations, not executable market quotes.
All money is stored as integer USD cents; orders are whole shares.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path
import os
import sqlite3
import uuid
import threading
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from pydantic import BaseModel, Field

START_CASH = 10_000_000
MAX_HOLDINGS = 25
QUOTE_SECONDS = 120
SOURCE = "Yahoo Finance via yfinance — 1-minute observations (may be delayed)"
_REFRESH_LOCK = threading.Lock()


class PaperError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class OrderRequest(BaseModel):
    quote_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    side: Literal["buy", "sell"]
    quantity: int = Field(strict=True, ge=1, le=1_000_000)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _price_cents(value) -> int:
    try:
        cents = int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if not 0 < cents <= 1_000_000_000:
            raise ValueError()
        return cents
    except (InvalidOperation, ValueError, OverflowError):
        raise PaperError("No usable USD price from the market data provider.", 502)


def _provider_quote(symbol: str) -> tuple[int, str]:
    """Verify currency and asset type from the same history response."""
    if symbol == "VIX":
        raise PaperError("VIX is an index, not a tradable stock or ETF.")
    try:
        import yfinance as yf
        ticker = yf.Ticker(symbol)
        frame = ticker.history(period="5d", interval="1m", auto_adjust=False,
                               prepost=False, actions=False, timeout=10, raise_errors=True)
        meta = ticker.get_history_metadata()
        if meta.get("currency") != "USD" or meta.get("instrumentType") not in {"EQUITY", "ETF"}:
            raise PaperError("Paper trading supports verified USD stocks and ETFs only.")
        if frame.empty or "Close" not in frame.columns:
            raise PaperError("No intraday observations returned.", 502)
        closes = frame["Close"].dropna().sort_index()
        if closes.empty:
            raise PaperError("No usable intraday observations returned.", 502)
        observed = closes.index[-1].to_pydatetime()
        if observed.tzinfo is None:
            raise PaperError("Missing time zone in intraday observation.", 502)
        observed = observed.astimezone(timezone.utc)
        age = _now() - observed
        if not timedelta(minutes=-2) <= age <= timedelta(days=7):
            raise PaperError("The latest observation is too old or has an invalid timestamp.", 502)
        return _price_cents(closes.iloc[-1]), observed.isoformat()
    except PaperError:
        raise
    except Exception as exc:
        raise PaperError("Could not verify a USD stock/ETF price. Try again later.", 502) from exc


SCHEMA = """
CREATE TABLE IF NOT EXISTS account (
    id INTEGER PRIMARY KEY CHECK(id=1),
    cash_cents INTEGER NOT NULL CHECK(cash_cents>=0),
    realized_cents INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS positions (
    symbol TEXT PRIMARY KEY, quantity INTEGER NOT NULL CHECK(quantity>0),
    basis_cents INTEGER NOT NULL CHECK(basis_cents>=0),
    mark_cents INTEGER NOT NULL CHECK(mark_cents>0), as_of TEXT NOT NULL,
    marked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quotes (
    id TEXT PRIMARY KEY, symbol TEXT NOT NULL, price_cents INTEGER NOT NULL,
    as_of TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT, quote_id TEXT UNIQUE NOT NULL,
    symbol TEXT NOT NULL, side TEXT NOT NULL CHECK(side IN ('buy','sell')),
    quantity INTEGER NOT NULL CHECK(quantity>0), price_cents INTEGER NOT NULL,
    notional_cents INTEGER NOT NULL, realized_cents INTEGER NOT NULL,
    as_of TEXT NOT NULL, filled_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT, recorded_at TEXT NOT NULL,
    equity_cents INTEGER NOT NULL, reason TEXT NOT NULL
);
"""


@contextmanager
def _db():
    # Keep existing local accounts usable until PostgreSQL is configured.
    # Never silently switch back to SQLite when the configured server is offline.
    from backend.app import database, paper_postgres
    if database.enabled():
        try:
            with paper_postgres.connection() as conn:
                yield conn
        except database.DatabaseUnavailable as exc:
            raise PaperError("Paper account database unavailable. Check PostgreSQL and run the setup command.", 503) from exc
        return
    path = sqlite_path()
    if postgres_marker().exists():
        raise PaperError("This account uses PostgreSQL. Start the backend with scripts/start-backend.sh.", 503)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        created = conn.execute("INSERT OR IGNORE INTO account(id,cash_cents) VALUES(1,?)", (START_CASH,)).rowcount
        if created:
            _snapshot(conn, "account opened")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def sqlite_path():
    return Path(os.environ.get("STOCKLENS_PAPER_DB", str(Path(__file__).resolve().parents[2] / ".stocklens" / "paper.sqlite3"))).expanduser()


def postgres_marker():
    return sqlite_path().with_suffix(".postgres")


def mark_postgres_setup():
    marker = postgres_marker()
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def _equity(conn):
    cash = conn.execute("SELECT cash_cents FROM account WHERE id=1").fetchone()["cash_cents"]
    holdings = int(conn.execute("SELECT COALESCE(SUM(quantity*mark_cents),0) AS value FROM positions").fetchone()["value"])
    return cash + holdings


def _snapshot(conn, reason: str):
    conn.execute("INSERT INTO snapshots(recorded_at,equity_cents,reason) VALUES(?,?,?)",
                 (_now().isoformat(), _equity(conn), reason))


def _market_session():
    local = _now().astimezone(ZoneInfo("America/New_York"))
    return local.weekday() < 5 and (9*60+30) <= local.hour*60+local.minute < (16*60+30)


def _stale(observation: str) -> bool:
    try:
        dt = datetime.fromisoformat(observation)
        if dt.tzinfo is None:  # pre-upgrade daily marks have date only
            return True
        age = _now() - dt
        return age > (timedelta(minutes=20) if _market_session() else timedelta(days=7))
    except ValueError:
        return True


def _portfolio(conn):
    account = conn.execute("SELECT * FROM account WHERE id=1").fetchone()
    positions = []
    for p in conn.execute("SELECT * FROM positions ORDER BY symbol"):
        item = dict(p)
        item["market_value_cents"] = p["quantity"] * p["mark_cents"]
        item["unrealized_cents"] = item["market_value_cents"] - p["basis_cents"]
        item["stale"] = _stale(p["as_of"])
        positions.append(item)
    equity = _equity(conn)
    # Preserve all snapshots in storage; retain recent intraday detail plus
    # one last observation per older UTC date. No invented historical values.
    history = [dict(r) for r in conn.execute("""
        SELECT * FROM snapshots WHERE id IN (
            SELECT id FROM (SELECT id FROM snapshots ORDER BY id DESC LIMIT 1000) recent
            UNION
            SELECT MAX(id) FROM snapshots GROUP BY SUBSTR(recorded_at,1,10)
        ) ORDER BY id
    """)]
    local = _now().astimezone(ZoneInfo("America/New_York"))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
    baseline = conn.execute("SELECT equity_cents FROM snapshots WHERE recorded_at < ? ORDER BY id DESC LIMIT 1", (midnight,)).fetchone()
    # Return null rather than pretend we know the previous day's value.
    day_pnl = equity - baseline["equity_cents"] if baseline else None
    orders = [dict(r) for r in conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 100")]
    return {"starting_cash_cents": START_CASH, "cash_cents": account["cash_cents"],
            "equity_cents": equity, "total_pnl_cents": equity - START_CASH,
            "realized_cents": account["realized_cents"],
            "unrealized_cents": sum(p["unrealized_cents"] for p in positions),
            "positions": positions, "orders": orders, "history": history,
            "source": SOURCE, "simulation": True, "day_pnl_cents": day_pnl,
            "last_snapshot_at": history[-1]["recorded_at"] if history else None}


def portfolio():
    with _db() as conn:
        return _portfolio(conn)


def quote(symbol: str):
    symbol = symbol.upper()
    price, as_of = _provider_quote(symbol)
    now = _now()
    q = {"id": uuid.uuid4().hex, "symbol": symbol, "price_cents": price,
         "as_of": as_of, "created_at": now.isoformat(),
         "expires_at": (now + timedelta(seconds=QUOTE_SECONDS)).isoformat()}
    with _db() as conn:
        # Executed orders retain the immutable fill data themselves.
        conn.execute("DELETE FROM quotes WHERE expires_at < ?", (now.isoformat(),))
        conn.execute("INSERT INTO quotes VALUES(?,?,?,?,?,?)", tuple(q[k] for k in ("id","symbol","price_cents","as_of","created_at","expires_at")))
    return q


def place_order(request: OrderRequest):
    with _db() as conn:
        previous = conn.execute("SELECT * FROM orders WHERE quote_id=?", (request.quote_id,)).fetchone()
        if previous:
            if previous["side"] != request.side or previous["quantity"] != request.quantity:
                raise PaperError("This quote has already been used for another order.", 409)
            return {"order": dict(previous), "portfolio": _portfolio(conn), "replayed": True}
        q = conn.execute("SELECT * FROM quotes WHERE id=?", (request.quote_id,)).fetchone()
        if not q or datetime.fromisoformat(q["expires_at"]) <= _now():
            raise PaperError("Quote expired or missing. Request a new quote.", 409)
        symbol, price, qty = q["symbol"], q["price_cents"], request.quantity
        total = price * qty
        account = conn.execute("SELECT cash_cents FROM account WHERE id=1").fetchone()
        position = conn.execute("SELECT * FROM positions WHERE symbol=?", (symbol,)).fetchone()
        realized = 0
        now = _now().isoformat()
        if request.side == "buy":
            if total > account["cash_cents"]:
                raise PaperError("Insufficient virtual buying power.", 409)
            if position is None:
                count = conn.execute("SELECT COUNT(*) AS total FROM positions").fetchone()["total"]
                if count >= MAX_HOLDINGS:
                    raise PaperError("Maximum 25 open positions in this simulator.", 409)
                conn.execute("INSERT INTO positions VALUES(?,?,?,?,?,?)", (symbol, qty, total, price, q["as_of"], q["created_at"]))
            else:
                conn.execute("UPDATE positions SET quantity=quantity+?, basis_cents=basis_cents+? WHERE symbol=?", (qty, total, symbol))
            conn.execute("UPDATE account SET cash_cents=cash_cents-? WHERE id=1", (total,))
        else:
            if position is None or qty > position["quantity"]:
                raise PaperError("Insufficient shares; short selling is not supported.", 409)
            # Allocate the proportional average cost basis, preserving the
            # exact remaining cents (a full liquidation always releases all).
            basis = (position["basis_cents"] * qty * 2 + position["quantity"]) // (2 * position["quantity"])
            realized = total - basis
            if qty == position["quantity"]:
                conn.execute("DELETE FROM positions WHERE symbol=?", (symbol,))
            else:
                conn.execute("UPDATE positions SET quantity=quantity-?, basis_cents=basis_cents-? WHERE symbol=?", (qty, basis, symbol))
            conn.execute("UPDATE account SET cash_cents=cash_cents+?, realized_cents=realized_cents+? WHERE id=1", (total, realized))
        conn.execute("UPDATE positions SET mark_cents=?, as_of=?, marked_at=? WHERE symbol=? AND (as_of<? OR (as_of=? AND marked_at<=?))",
                     (price, q["as_of"], q["created_at"], symbol, q["as_of"], q["as_of"], q["created_at"]))
        conn.execute("""INSERT INTO orders(quote_id,symbol,side,quantity,price_cents,notional_cents,realized_cents,as_of,filled_at)
            VALUES(?,?,?,?,?,?,?,?,?)""", (q["id"], symbol, request.side, qty, price, total, realized, q["as_of"], now))
        _snapshot(conn, "simulated fill")
        order = dict(conn.execute("SELECT * FROM orders WHERE quote_id=?", (request.quote_id,)).fetchone())
        return {"order": order, "portfolio": _portfolio(conn), "replayed": False}


def refresh():
    if not _REFRESH_LOCK.acquire(blocking=False):
        return {"portfolio": portfolio(), "unavailable": [], "already_refreshing": True}
    try:
        return _refresh()
    finally:
        _REFRESH_LOCK.release()


def _refresh():
    with _db() as conn:
        symbols = [r["symbol"] for r in conn.execute("SELECT symbol FROM positions ORDER BY symbol")]
    def mark(symbol):
        try:
            price, as_of = _provider_quote(symbol)
            return symbol, price, as_of, _now().isoformat()
        except PaperError:
            return symbol, None, None, None
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(mark, symbols))
    unavailable = []
    with _db() as conn:
        updated = False
        for symbol, price, as_of, marked_at in results:
            if price is None:
                unavailable.append(symbol)
                continue
            result = conn.execute("UPDATE positions SET mark_cents=?,as_of=?,marked_at=? WHERE symbol=? AND (as_of<? OR (as_of=? AND marked_at<=? AND mark_cents<>?))",
                                  (price, as_of, marked_at, symbol, as_of, as_of, marked_at, price))
            updated = updated or result.rowcount > 0
        if updated:
            _snapshot(conn, "price refresh" if not unavailable else "partial price refresh")
        return {"portfolio": _portfolio(conn), "unavailable": unavailable}
