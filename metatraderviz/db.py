"""SQLite database layer for trade storage and queries."""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    broker TEXT,
    account_number TEXT,
    currency TEXT DEFAULT 'EUR',
    leverage TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(broker, account_number)
);

CREATE TABLE IF NOT EXISTS import_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER REFERENCES accounts(id),
    filename TEXT NOT NULL,
    imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    report_from DATE,
    report_to DATE,
    trade_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER REFERENCES import_batches(id) ON DELETE CASCADE,
    ticket INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    type TEXT NOT NULL,
    size REAL DEFAULT 0,
    open_time TIMESTAMP,
    open_price REAL DEFAULT 0,
    close_time TIMESTAMP,
    close_price REAL DEFAULT 0,
    sl REAL DEFAULT 0,
    tp REAL DEFAULT 0,
    commission REAL DEFAULT 0,
    taxes REAL DEFAULT 0,
    swap REAL DEFAULT 0,
    profit REAL DEFAULT 0,
    UNIQUE(batch_id, ticket, open_time)
);

CREATE TABLE IF NOT EXISTS equity_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER REFERENCES import_batches(id) ON DELETE CASCADE,
    timestamp TIMESTAMP NOT NULL,
    balance REAL DEFAULT 0,
    equity REAL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS open_trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER REFERENCES import_batches(id) ON DELETE CASCADE,
    ticket INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    type TEXT NOT NULL,
    size REAL DEFAULT 0,
    open_time TIMESTAMP,
    open_price REAL DEFAULT 0,
    current_price REAL DEFAULT 0,
    sl REAL DEFAULT 0,
    tp REAL DEFAULT 0,
    commission REAL DEFAULT 0,
    taxes REAL DEFAULT 0,
    swap REAL DEFAULT 0,
    floating_pnl REAL DEFAULT 0,
    UNIQUE(batch_id, ticket, open_time)
);

CREATE INDEX IF NOT EXISTS idx_trades_batch ON trades(batch_id);
CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades(symbol);
CREATE INDEX IF NOT EXISTS idx_trades_open_time ON trades(open_time);
CREATE INDEX IF NOT EXISTS idx_trades_close_time ON trades(close_time);
CREATE INDEX IF NOT EXISTS idx_equity_batch ON equity_points(batch_id);
CREATE INDEX IF NOT EXISTS idx_equity_timestamp ON equity_points(timestamp);
"""


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db() -> None:
    conn = get_connection()
    conn.executescript(SCHEMA)
    conn.commit()
    _dedupe_legacy(conn)
    conn.close()


def _dedupe_legacy(conn: sqlite3.Connection) -> None:
    """Idempotent: collapse overlapping-batch duplicates from older imports.
    Keeps the earliest row per (account, ticket, open_time) / (account, timestamp)
    and only the newest open-position snapshot per account."""
    conn.execute(
        """DELETE FROM trades WHERE id IN (
             SELECT id FROM (
               SELECT t.id, ROW_NUMBER() OVER (
                 PARTITION BY b.account_id, t.ticket, t.open_time ORDER BY t.id) AS rn
               FROM trades t JOIN import_batches b ON b.id = t.batch_id)
             WHERE rn > 1)"""
    )
    conn.execute(
        """DELETE FROM equity_points WHERE id IN (
             SELECT id FROM (
               SELECT e.id, ROW_NUMBER() OVER (
                 PARTITION BY b.account_id, e.timestamp ORDER BY e.id) AS rn
               FROM equity_points e JOIN import_batches b ON b.id = e.batch_id)
             WHERE rn > 1)"""
    )
    conn.execute(
        """DELETE FROM open_trades WHERE batch_id NOT IN (
             SELECT MAX(id) FROM import_batches GROUP BY account_id)"""
    )
    conn.commit()


def get_or_create_account(account: dict) -> int:
    conn = get_connection()
    cur = conn.execute(
        "SELECT id FROM accounts WHERE broker = ? AND account_number = ?",
        (account.get("broker", ""), account.get("account_number", "")),
    )
    row = cur.fetchone()
    if row:
        conn.close()
        return row["id"]

    cur = conn.execute(
        "INSERT INTO accounts (broker, account_number, currency, leverage) VALUES (?, ?, ?, ?)",
        (
            account.get("broker", ""),
            account.get("account_number", ""),
            account.get("currency", "EUR"),
            account.get("leverage", ""),
        ),
    )
    account_id = cur.lastrowid
    conn.commit()
    conn.close()
    return account_id


def create_import_batch(
    account_id: int, filename: str, report_from: str, report_to: str, trade_count: int
) -> int:
    conn = get_connection()
    cur = conn.execute(
        """INSERT INTO import_batches (account_id, filename, report_from, report_to, trade_count)
           VALUES (?, ?, ?, ?, ?)""",
        (account_id, filename, report_from or None, report_to or None, trade_count),
    )
    batch_id = cur.lastrowid
    conn.commit()
    conn.close()
    return batch_id


_TRADE_COLS = [
    "ticket", "symbol", "type", "size", "open_time", "open_price",
    "close_time", "close_price", "sl", "tp", "commission", "taxes",
    "swap", "profit",
]
_OPEN_COLS = [
    "ticket", "symbol", "type", "size", "open_time", "open_price",
    "current_price", "sl", "tp", "commission", "taxes", "swap", "floating_pnl",
]
_TIME_COLS = ("open_time", "close_time")
_TEXT_COLS = ("symbol", "type")


def _fmt_time(v) -> str | None:
    if v is None or pd.isna(v) or v == "":
        return None
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    return str(v)


def _rows(df: pd.DataFrame, cols: list[str]) -> list[list]:
    """DataFrame -> list of value lists. NaN -> None (text cols -> ''), times -> str."""
    out = []
    for rec in df.reindex(columns=cols).to_dict("records"):
        row = []
        for c in cols:
            v = rec[c]
            if c in _TIME_COLS:
                row.append(_fmt_time(v))
            elif c in _TEXT_COLS:
                row.append("" if v is None or pd.isna(v) else str(v))
            else:
                row.append(None if v is None or pd.isna(v) else v)
        out.append(row)
    return out


def _account_of(conn: sqlite3.Connection, batch_id: int) -> int | None:
    row = conn.execute("SELECT account_id FROM import_batches WHERE id = ?", (batch_id,)).fetchone()
    return row["account_id"] if row else None


def insert_trades(batch_id: int, trades: pd.DataFrame) -> int:
    """Insert trades, skipping any (ticket, open_time) the account already has from earlier
    batches. Atomic: a real DB error rolls back and raises. Returns count inserted."""
    if trades.empty:
        return 0
    conn = get_connection()
    try:
        account_id = _account_of(conn, batch_id)
        existing = {
            (r["ticket"], r["open_time"])
            for r in conn.execute(
                """SELECT t.ticket, t.open_time FROM trades t
                   JOIN import_batches b ON b.id = t.batch_id
                   WHERE b.account_id = ?""",
                (account_id,),
            )
        }
        rows = []
        for r in _rows(trades, _TRADE_COLS):
            key = (r[0], r[4])
            if key in existing:
                continue
            existing.add(key)  # also dedups within the file
            rows.append(r)
        before = conn.total_changes
        conn.executemany(
            """INSERT INTO trades
               (batch_id, ticket, symbol, type, size, open_time, open_price,
                close_time, close_price, sl, tp, commission, taxes, swap, profit)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [[batch_id] + r for r in rows],
        )
        inserted = conn.total_changes - before
        conn.commit()
        return inserted
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def insert_equity_points(batch_id: int, equity: pd.DataFrame) -> int:
    """Insert equity points, skipping timestamps the account already has. Returns count."""
    if equity.empty:
        return 0
    conn = get_connection()
    try:
        account_id = _account_of(conn, batch_id)
        existing = {
            r["timestamp"]
            for r in conn.execute(
                """SELECT e.timestamp FROM equity_points e
                   JOIN import_batches b ON b.id = e.batch_id
                   WHERE b.account_id = ?""",
                (account_id,),
            )
        }
        rows = []
        for rec in equity.to_dict("records"):
            ts = _fmt_time(rec["timestamp"])
            if ts is None or ts in existing:
                continue
            rows.append((batch_id, ts, rec.get("balance", 0), rec.get("equity", 0)))
        conn.executemany(
            "INSERT INTO equity_points (batch_id, timestamp, balance, equity) VALUES (?, ?, ?, ?)",
            rows,
        )
        conn.commit()
        return len(rows)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _dedupe_rows(rows: list[list]) -> list[list]:
    """Drop repeats of (ticket, open_time) within one file (cols 0 and 4)."""
    seen, out = set(), []
    for r in rows:
        k = (r[0], r[4])
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def insert_open_trades(batch_id: int, trades: pd.DataFrame) -> int:
    """Store open-position snapshot. Replaces older snapshots of the same account."""
    if trades.empty:
        return 0
    conn = get_connection()
    try:
        account_id = _account_of(conn, batch_id)
        conn.execute(
            """DELETE FROM open_trades WHERE batch_id IN
               (SELECT id FROM import_batches WHERE account_id = ?)""",
            (account_id,),
        )
        before = conn.total_changes
        conn.executemany(
            """INSERT INTO open_trades
               (batch_id, ticket, symbol, type, size, open_time, open_price,
                current_price, sl, tp, commission, taxes, swap, floating_pnl)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [[batch_id] + r for r in _dedupe_rows(_rows(trades, _OPEN_COLS))],
        )
        inserted = conn.total_changes - before
        conn.commit()
        return inserted
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _scope(batch_id: int | None, account_id: int | None) -> tuple[str, tuple]:
    """SQL condition on a table's batch_id column. batch_id wins over account_id."""
    if batch_id:
        return "batch_id = ?", (batch_id,)
    if account_id:
        return "batch_id IN (SELECT id FROM import_batches WHERE account_id = ?)", (account_id,)
    return "1=1", ()


def get_open_trades(batch_id: int = None, account_id: int = None) -> pd.DataFrame:
    cond, params = _scope(batch_id, account_id)
    conn = get_connection()
    df = pd.read_sql_query(
        f"SELECT * FROM open_trades WHERE {cond} ORDER BY open_time DESC", conn, params=params
    )
    conn.close()
    if not df.empty and "open_time" in df.columns:
        df["open_time"] = pd.to_datetime(df["open_time"])
    return df


def delete_batch(batch_id: int) -> None:
    conn = get_connection()
    conn.execute("DELETE FROM import_batches WHERE id = ?", (batch_id,))
    conn.commit()
    conn.close()


def import_report(
    account: dict, filename: str, trades: pd.DataFrame, equity: pd.DataFrame,
    open_trades: pd.DataFrame = None,
) -> dict:
    """Full import pipeline: account → batch → trades → equity → open_trades. Returns summary dict."""
    init_db()
    account_id = get_or_create_account(account)

    trade_count = len(trades) if not trades.empty else 0
    from_date, to_date = "", ""
    if not trades.empty:
        time_col = "close_time" if "close_time" in trades.columns else "open_time"
        if time_col in trades.columns:
            valid = trades[time_col].dropna()
            if not valid.empty:
                from_date = valid.min().strftime("%Y-%m-%d")
                to_date = valid.max().strftime("%Y-%m-%d")

    batch_id = create_import_batch(account_id, filename, from_date, to_date, trade_count)
    try:
        inserted_trades = insert_trades(batch_id, trades)
        inserted_equity = insert_equity_points(batch_id, equity)
        inserted_open = (
            insert_open_trades(batch_id, open_trades)
            if open_trades is not None and not open_trades.empty else 0
        )
    except Exception:
        delete_batch(batch_id)  # no half-imported batch
        raise

    return {
        "batch_id": batch_id,
        "account_id": account_id,
        "trades_inserted": inserted_trades,
        "trades_skipped": trade_count - inserted_trades,
        "equity_points_inserted": inserted_equity,
        "open_trades_inserted": inserted_open,
        "from_date": from_date,
        "to_date": to_date,
    }


# ── Query functions ───────────────────────────────────────────


def get_trades(batch_id: int = None, account_id: int = None) -> pd.DataFrame:
    cond, params = _scope(batch_id, account_id)
    conn = get_connection()
    df = pd.read_sql_query(
        f"SELECT * FROM trades WHERE {cond} ORDER BY close_time DESC", conn, params=params
    )
    conn.close()
    if not df.empty:
        for col in ("open_time", "close_time"):
            if col in df.columns:
                df[col] = pd.to_datetime(df[col])
    return df


def get_equity_curve(batch_id: int = None, account_id: int = None) -> pd.DataFrame:
    cond, params = _scope(batch_id, account_id)
    conn = get_connection()
    df = pd.read_sql_query(
        f"SELECT * FROM equity_points WHERE {cond} ORDER BY timestamp", conn, params=params
    )
    conn.close()
    if not df.empty and "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df


def get_stats(batch_id: int = None, account_id: int = None) -> dict[str, Any]:
    """Compute trading statistics from stored trades."""
    conn = get_connection()
    cond, params = _scope(batch_id, account_id)
    where = f"WHERE {cond}"

    # Total trades (excluding balance/deposit/withdrawal)
    total = conn.execute(
        f"SELECT COUNT(*) FROM trades {where} AND type NOT IN ('balance', 'deposit', 'withdrawal', 'transfer', 'adjustment')",
        params,
    ).fetchone()[0]

    wins = conn.execute(
        f"SELECT COUNT(*) FROM trades {where} AND type NOT IN ('balance', 'deposit', 'withdrawal', 'transfer', 'adjustment') AND profit > 0",
        params,
    ).fetchone()[0]

    losses = conn.execute(
        f"SELECT COUNT(*) FROM trades {where} AND type NOT IN ('balance', 'deposit', 'withdrawal', 'transfer', 'adjustment') AND profit < 0",
        params,
    ).fetchone()[0]

    net_pnl = conn.execute(
        f"SELECT COALESCE(SUM(profit), 0) FROM trades {where} AND type NOT IN ('balance', 'deposit', 'withdrawal', 'transfer', 'adjustment')", params
    ).fetchone()[0]

    gross_profit = conn.execute(
        f"SELECT COALESCE(SUM(profit), 0) FROM trades {where} AND type NOT IN ('balance', 'deposit', 'withdrawal', 'transfer', 'adjustment') AND profit > 0", params
    ).fetchone()[0]

    gross_loss = conn.execute(
        f"SELECT COALESCE(SUM(profit), 0) FROM trades {where} AND type NOT IN ('balance', 'deposit', 'withdrawal', 'transfer', 'adjustment') AND profit < 0", params
    ).fetchone()[0]

    avg_win = conn.execute(
        f"SELECT COALESCE(AVG(profit), 0) FROM trades {where} AND type NOT IN ('balance', 'deposit', 'withdrawal', 'transfer', 'adjustment') AND profit > 0", params
    ).fetchone()[0]

    avg_loss = conn.execute(
        f"SELECT COALESCE(AVG(profit), 0) FROM trades {where} AND type NOT IN ('balance', 'deposit', 'withdrawal', 'transfer', 'adjustment') AND profit < 0", params
    ).fetchone()[0]

    # Max drawdown from equity curve
    equity_where = where.replace("1=1", "1=1")
    max_dd = _calc_max_drawdown(conn, where, params)

    # Profit factor
    profit_factor = abs(gross_profit / gross_loss) if gross_loss != 0 else float("inf")

    # Win rate
    win_rate = (wins / total * 100) if total > 0 else 0

    # Avg trade
    avg_trade = net_pnl / total if total > 0 else 0

    conn.close()

    return {
        "total_trades": total,
        "wins": wins,
        "losses": losses,
        "win_rate": round(win_rate, 1),
        "net_pnl": round(net_pnl, 2),
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "avg_trade": round(avg_trade, 2),
        "profit_factor": round(profit_factor, 2) if profit_factor != float("inf") else None,
        "max_drawdown": round(max_dd, 2),
    }


def _calc_max_drawdown(conn, where: str, params: tuple) -> float:
    """Calculate max drawdown from equity curve points."""
    rows = conn.execute(
        f"SELECT balance FROM equity_points {where} ORDER BY timestamp", params
    ).fetchall()
    if not rows:
        return 0.0

    balances = [r[0] for r in rows]
    peak = balances[0]
    max_dd = 0.0

    for b in balances:
        if b > peak:
            peak = b
        dd = peak - b
        if dd > max_dd:
            max_dd = dd

    return max_dd


def get_import_history() -> pd.DataFrame:
    conn = get_connection()
    df = pd.read_sql_query(
        """SELECT b.id, a.broker, a.account_number, b.filename, b.imported_at,
                  b.report_from, b.report_to, b.trade_count
           FROM import_batches b
           LEFT JOIN accounts a ON b.account_id = a.id
           ORDER BY b.imported_at DESC""",
        conn,
    )
    conn.close()
    return df


def get_accounts() -> list[dict]:
    """All accounts, most recently imported first."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT a.id, a.broker, a.account_number, a.currency,
                  MAX(b.imported_at) AS last_import,
                  (SELECT COUNT(*) FROM trades t JOIN import_batches b2 ON b2.id = t.batch_id
                   WHERE b2.account_id = a.id AND t.type NOT IN ('balance','deposit','withdrawal','transfer','adjustment')
                  ) AS trade_count
           FROM accounts a LEFT JOIN import_batches b ON b.account_id = a.id
           GROUP BY a.id ORDER BY last_import DESC, a.id DESC"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_current_account() -> dict[str, str]:
    """Return {broker, account_number} of the most recent import batch."""
    conn = get_connection()
    row = conn.execute(
        """SELECT a.broker, a.account_number
           FROM import_batches b
           JOIN accounts a ON b.account_id = a.id
           ORDER BY b.imported_at DESC LIMIT 1"""
    ).fetchone()
    conn.close()
    if row:
        return {"broker": row["broker"] or "", "account_number": row["account_number"] or ""}
    return {"broker": "", "account_number": ""}


def get_batch_ids() -> list[int]:
    conn = get_connection()
    rows = conn.execute("SELECT id FROM import_batches ORDER BY id").fetchall()
    conn.close()
    return [r["id"] for r in rows]
