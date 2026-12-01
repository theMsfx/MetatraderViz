"""Tests for database layer."""

import sqlite3
import tempfile
from pathlib import Path

import pandas as pd
import pytest

import metatraderviz.db as db_mod
from metatraderviz.db import (
    get_connection,
    init_db,
    get_or_create_account,
    create_import_batch,
    insert_trades,
    insert_equity_points,
    get_stats,
    import_report,
    SCHEMA,
)


@pytest.fixture(autouse=True)
def temp_db(monkeypatch):
    """Use a temporary database for each test."""
    tmp = Path(tempfile.mktemp(suffix=".db"))
    monkeypatch.setattr(db_mod, "DB_PATH", tmp)
    db_mod.init_db()
    yield
    tmp.unlink(missing_ok=True)


def _sample_trades() -> pd.DataFrame:
    return pd.DataFrame([
        {
            "ticket": 1001, "symbol": "EURUSD", "type": "buy",
            "size": 0.1, "open_time": pd.Timestamp("2024-01-15 10:30"),
            "open_price": 1.095, "close_time": pd.Timestamp("2024-01-15 14:30"),
            "close_price": 1.098, "sl": 0, "tp": 0,
            "commission": 0, "taxes": 0, "swap": 0, "profit": 30.0,
        },
        {
            "ticket": 1002, "symbol": "GBPUSD", "type": "sell",
            "size": 0.2, "open_time": pd.Timestamp("2024-01-16 09:00"),
            "open_price": 1.27, "close_time": pd.Timestamp("2024-01-16 16:00"),
            "close_price": 1.268, "sl": 0, "tp": 0,
            "commission": 0, "taxes": 0, "swap": -1.5, "profit": -15.0,
        },
    ])


def _sample_equity() -> pd.DataFrame:
    return pd.DataFrame([
        {"timestamp": pd.Timestamp("2024-01-15 14:30"), "balance": 1030.0, "equity": 1030.0},
        {"timestamp": pd.Timestamp("2024-01-16 16:00"), "balance": 1015.0, "equity": 1015.0},
    ])


def test_init_db():
    conn = get_connection()
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    conn.close()
    table_names = [t[0] for t in tables]
    assert "trades" in table_names
    assert "equity_points" in table_names
    assert "import_batches" in table_names
    assert "accounts" in table_names


def test_get_or_create_account():
    id1 = get_or_create_account({"broker": "Test", "account_number": "123", "currency": "USD", "leverage": "1:50"})
    id2 = get_or_create_account({"broker": "Test", "account_number": "123", "currency": "USD", "leverage": "1:50"})
    assert id1 == id2


def test_insert_trades():
    account_id = get_or_create_account({"broker": "X", "account_number": "1"})
    batch_id = create_import_batch(account_id, "test.htm", "2024-01-15", "2024-01-16", 2)
    trades = _sample_trades()
    count = insert_trades(batch_id, trades)
    assert count == 2

    # Dedup
    count2 = insert_trades(batch_id, trades)
    assert count2 == 0


def test_insert_equity():
    account_id = get_or_create_account({"broker": "X", "account_number": "2"})
    batch_id = create_import_batch(account_id, "test.htm", "", "", 0)
    equity = _sample_equity()
    count = insert_equity_points(batch_id, equity)
    assert count == 2


def test_get_stats():
    account_id = get_or_create_account({"broker": "X", "account_number": "3"})
    batch_id = create_import_batch(account_id, "test.htm", "", "", 2)
    insert_trades(batch_id, _sample_trades())
    insert_equity_points(batch_id, _sample_equity())

    stats = get_stats(batch_id)
    assert stats["total_trades"] == 2
    assert stats["wins"] == 1
    assert stats["losses"] == 1
    assert stats["net_pnl"] == 15.0
    assert stats["win_rate"] == 50.0
    assert stats["max_drawdown"] >= 0


def test_import_report_pipeline():
    result = import_report(
        account={"broker": "Pipeline", "account_number": "99"},
        filename="test.htm",
        trades=_sample_trades(),
        equity=_sample_equity(),
    )
    assert result["trades_inserted"] == 2
    assert result["from_date"] == "2024-01-15"
    assert result["to_date"] == "2024-01-16"


def test_empty_stats():
    stats = get_stats()
    assert stats["total_trades"] == 0
    assert stats["net_pnl"] == 0.0


def _mk(tickets, base="2024-01-0"):
    import pandas as pd
    return pd.DataFrame([{
        "ticket": t, "symbol": "EURUSD", "type": "buy", "size": 0.1,
        "open_time": pd.Timestamp(f"{base}{t % 9 + 1} 10:00"), "open_price": 1.1,
        "close_time": pd.Timestamp(f"{base}{t % 9 + 1} 12:00"), "close_price": 1.2,
        "sl": 0, "tp": 0, "commission": 0, "taxes": 0, "swap": 0, "profit": 10.0,
    } for t in tickets])


def test_overlapping_import_dedups(tmp_path, monkeypatch):
    import pandas as pd
    from metatraderviz import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    acc = {"broker": "B", "account_number": "1", "currency": "EUR", "leverage": ""}
    empty = pd.DataFrame()
    r1 = db.import_report(acc, "a.htm", _mk([1, 2, 3]), empty)
    r2 = db.import_report(acc, "b.htm", _mk([2, 3, 4]), empty)
    assert r1["trades_inserted"] == 3
    assert r2["trades_inserted"] == 1 and r2["trades_skipped"] == 2
    assert len(db.get_trades()) == 4


def test_failed_import_rolls_back(tmp_path, monkeypatch):
    import pandas as pd
    import pytest
    from metatraderviz import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    acc = {"broker": "B", "account_number": "1", "currency": "EUR", "leverage": ""}
    bad = _mk([1]).assign(ticket=None)  # NOT NULL violation
    with pytest.raises(Exception):
        db.import_report(acc, "a.htm", bad, pd.DataFrame())
    assert db.get_batch_ids() == []


def test_account_scoping(tmp_path, monkeypatch):
    import pandas as pd
    from metatraderviz import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    a1 = {"broker": "A", "account_number": "1", "currency": "EUR", "leverage": ""}
    a2 = {"broker": "B", "account_number": "2", "currency": "USD", "leverage": ""}
    r1 = db.import_report(a1, "a.htm", _mk([1, 2, 3]), pd.DataFrame())
    r2 = db.import_report(a2, "b.htm", _mk([1, 2]), pd.DataFrame())  # same tickets, other account
    assert r2["trades_inserted"] == 2  # not deduped across accounts
    assert len(db.get_trades(account_id=r1["account_id"])) == 3
    assert len(db.get_trades(account_id=r2["account_id"])) == 2
    assert db.get_stats(account_id=r2["account_id"])["total_trades"] == 2
    accts = db.get_accounts()
    assert [a["account_number"] for a in accts] == ["2", "1"]  # newest first
    assert {a["trade_count"] for a in accts} == {3, 2}


def test_version_semver():
    import re
    from metatraderviz import __version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)
