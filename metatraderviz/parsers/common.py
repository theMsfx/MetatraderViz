"""Shared parser helpers (MT4 + MT5)."""

import re
from datetime import datetime

import pandas as pd


def _parse_numeric_cell(val) -> float:
    """Parse a single numeric cell value."""
    if pd.isna(val) or val == "" or val is None:
        return 0.0
    s = str(val).strip()
    if not s or s == "-":
        return 0.0
    cleaned = re.sub(r"[^\d.\-]", "", s)
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _parse_mt_datetime(val):
    """Parse MT4 datetime formats."""
    if pd.isna(val) or not val or str(val).strip() == "":
        return pd.NaT
    val = str(val).strip()
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M", "%Y.%m.%d"):
        try:
            return pd.Timestamp(datetime.strptime(val, fmt))
        except ValueError:
            continue
    return pd.NaT


def _report_date_range(trades: pd.DataFrame) -> tuple[str, str]:
    """Return (from_date, to_date) strings from trade data."""
    if trades.empty:
        return ("", "")
    time_col = "open_time" if "open_time" in trades.columns else None
    if time_col is None:
        return ("", "")

    valid = trades[time_col].dropna()
    if valid.empty:
        return ("", "")
    return (
        valid.min().strftime("%Y-%m-%d"),
        valid.max().strftime("%Y-%m-%d"),
    )


def decode_report(raw: bytes) -> str:
    """Decode report bytes. MT5 writes UTF-16 LE (BOM); MT4 usually cp1252/utf-8."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace")
    # BOM-less UTF-16: many NUL bytes
    if raw[:200].count(b"\x00") > 20:
        return raw.decode("utf-16-le", errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")
