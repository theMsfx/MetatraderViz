"""MT5 'Trade History Report' .htm parser.

MT5 reports differ from MT4: UTF-16 encoding, sections "Positions" / "Orders" /
"Deals" (and optionally "Open Positions"), 13/14-column tables, balance ops in Deals.
Output dict has the same shape as parsers.mt4.parse_mt4_soup.
"""

import re
from typing import Any

import pandas as pd
from bs4 import BeautifulSoup, Tag

from .common import (
    _parse_mt_datetime,
    _parse_numeric_cell,
    _report_date_range,
    classify_balance_row,
)

TRADE_COLS = [
    "ticket", "open_time", "type", "size", "symbol", "open_price", "sl", "tp",
    "close_time", "close_price", "commission", "taxes", "swap", "profit",
]
OPEN_COLS = [
    "ticket", "open_time", "type", "size", "symbol", "open_price", "sl", "tp",
    "current_price", "commission", "taxes", "swap", "floating_pnl",
]
SECTION_NAMES = {
    "positions", "open positions", "orders", "working orders", "deals", "results",
}
BALANCE_TYPES = {"balance", "credit", "correction", "bonus", "charge"}


def is_mt5_report(soup: BeautifulSoup) -> bool:
    """True if document has MT5 section layout (Positions/Deals, no 'Closed Transactions')."""
    text = soup.get_text(" ", strip=True)
    if "Closed Transactions" in text:
        return False
    titles = {_cell_text(c).lower() for c in soup.find_all(["th", "td"])
              if len(_cell_text(c)) < 20}
    return "positions" in titles or "deals" in titles or "trade history report" in text.lower()


def parse_mt5_soup(soup: BeautifulSoup) -> dict[str, Any]:
    sections = _split_sections(soup)
    account = _parse_account(soup)

    positions = _table_to_records(sections.get("positions"))
    open_positions = _table_to_records(sections.get("open positions"))
    deals = _table_to_records(sections.get("deals"))

    trades = _build_trades(positions, deals)
    open_trades = _build_open(open_positions)
    equity = _build_equity(deals, trades)
    summary = _parse_results(sections.get("results"))

    return {
        "trades": trades,
        "open_trades": open_trades,
        "equity": equity,
        "summary": summary,
        "account": account,
        "report_date_range": _report_date_range(trades),
    }


# --- helpers -----------------------------------------------------------------

def _cell_text(cell: Tag) -> str:
    return cell.get_text(" ", strip=True).replace("\xa0", " ").strip()


SPACER = "<spacer>"


def _colspan(cell: Tag) -> int:
    try:
        return int(cell.get("colspan", 1))
    except (TypeError, ValueError):
        return 1


def _norm(h: str) -> str:
    return re.sub(r"[\s/]+", "", h).lower()


def _split_sections(soup: BeautifulSoup) -> dict[str, list[list[str]]]:
    """Walk all rows in order; group rows under the last seen section title."""
    sections: dict[str, list[list[str]]] = {}
    current = None
    for row in soup.find_all("tr"):
        cells = row.find_all(["th", "td"])
        texts = [_cell_text(c) for c in cells]
        non_empty = [t for t in texts if t]
        # MT5 data rows hold a hidden empty spacer cell (colspan>1); mark it so the
        # table builder can drop it without confusing it with empty S/L or T/P cells.
        texts = [
            SPACER if (not t and _colspan(c) > 1) else t
            for t, c in zip(texts, cells)
        ]
        if len(non_empty) == 1 and non_empty[0].lower().rstrip(":") in SECTION_NAMES:
            current = non_empty[0].lower().rstrip(":")
            sections.setdefault(current, [])
            continue
        if current is not None and non_empty:
            sections[current].append(texts)
    return sections


def _table_to_records(rows: list[list[str]] | None) -> list[dict[str, str]]:
    """First row = header (dupes → name_1). Remaining rows → dicts. Stops at totals row."""
    if not rows:
        return []
    header = None
    out: list[dict[str, str]] = []
    for texts in rows:
        if header is None:
            header = _dedupe([t for t in texts if t != SPACER])
            continue
        # Data rows start with a timestamp; blank/total footer rows do not.
        if not texts[0] or texts[0] == SPACER:
            continue
        if len(texts) > len(header):
            texts = [t for t in texts if t != SPACER]
        texts = ["" if t == SPACER else t for t in texts]
        out.append({h: (texts[i] if i < len(texts) else "") for i, h in enumerate(header)})
    return out


def _dedupe(header: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for h in header:
        h = h.strip()
        if h in seen:
            seen[h] += 1
            out.append(f"{h}_{seen[h]}")
        else:
            seen[h] = 0
            out.append(h)
    return out


def _get(rec: dict[str, str], *names: str) -> str:
    """Case/space-insensitive lookup, e.g. 'S / L' == 'S/L'."""
    index = {_norm(k): v for k, v in rec.items()}
    for n in names:
        v = index.get(_norm(n))
        if v is not None:
            return v
    return ""


def _num(s: str) -> float:
    return _parse_numeric_cell(s)


def _build_trades(positions: list[dict], deals: list[dict]) -> pd.DataFrame:
    rows = []
    for r in positions:
        ticket = re.sub(r"\D", "", _get(r, "Position", "Ticket"))
        if not ticket:
            continue
        rows.append({
            "ticket": int(ticket),
            "open_time": _parse_mt_datetime(_get(r, "Time")),
            "type": _get(r, "Type").lower(),
            "size": _num(_get(r, "Volume")),
            "symbol": _get(r, "Symbol"),
            "open_price": _num(_get(r, "Price")),
            "sl": _num(_get(r, "S/L")),
            "tp": _num(_get(r, "T/P")),
            "close_time": _parse_mt_datetime(_get(r, "Time_1")),
            "close_price": _num(_get(r, "Price_1")),
            "commission": _num(_get(r, "Commission")),
            "taxes": _num(_get(r, "Fee", "Taxes")),
            "swap": _num(_get(r, "Swap")),
            "profit": _num(_get(r, "Profit")),
        })

    # Balance operations from Deals (deposits, withdrawals, credit, corrections)
    for r in deals:
        dtype = _get(r, "Type").lower()
        if dtype not in BALANCE_TYPES:
            continue
        t = _parse_mt_datetime(_get(r, "Time"))
        deal = re.sub(r"\D", "", _get(r, "Deal"))
        label = _get(r, "Comment") or dtype.capitalize()
        amount = _num(_get(r, "Profit"))
        rows.append({
            "ticket": int(deal) if deal else 0,
            "open_time": t, "type": classify_balance_row(label, amount), "size": 0.0,
            "symbol": label,
            "open_price": 0.0, "sl": 0.0, "tp": 0.0,
            "close_time": t, "close_price": 0.0,
            "commission": 0.0, "taxes": 0.0, "swap": 0.0,
            "profit": amount,
        })

    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=TRADE_COLS)
    return df[(df["ticket"] > 0) | df["open_time"].notna()].reset_index(drop=True)


def _build_open(records: list[dict]) -> pd.DataFrame:
    rows = []
    for r in records:
        ticket = re.sub(r"\D", "", _get(r, "Position", "Ticket"))
        if not ticket:
            continue
        rows.append({
            "ticket": int(ticket),
            "open_time": _parse_mt_datetime(_get(r, "Time")),
            "type": _get(r, "Type").lower(),
            "size": _num(_get(r, "Volume")),
            "symbol": _get(r, "Symbol"),
            "open_price": _num(_get(r, "Price")),
            "sl": _num(_get(r, "S/L")),
            "tp": _num(_get(r, "T/P")),
            "current_price": _num(_get(r, "Market Price", "Price_1")),
            "commission": _num(_get(r, "Commission")),
            "taxes": _num(_get(r, "Fee", "Taxes")),
            "swap": _num(_get(r, "Swap")),
            "floating_pnl": _num(_get(r, "Profit")),
        })
    return pd.DataFrame(rows, columns=OPEN_COLS) if rows else pd.DataFrame()


def _build_equity(deals: list[dict], trades: pd.DataFrame) -> pd.DataFrame:
    """Prefer the Deals 'Balance' column (exact, includes start balance); else cumulate."""
    points = []
    for r in deals:
        bal = _get(r, "Balance")
        t = _parse_mt_datetime(_get(r, "Time"))
        if bal and pd.notna(t):
            b = round(_num(bal), 2)
            points.append({"timestamp": t, "balance": b, "equity": b})
    if points:
        return pd.DataFrame(points).sort_values("timestamp", kind="stable").reset_index(drop=True)

    if trades.empty:
        return pd.DataFrame(columns=["timestamp", "balance", "equity"])
    df = trades.sort_values("close_time", kind="stable")
    net = (df["profit"] + df["commission"] + df["swap"] + df["taxes"]).cumsum().round(2)
    return pd.DataFrame({"timestamp": df["close_time"].values, "balance": net.values,
                         "equity": net.values})


def _parse_account(soup: BeautifulSoup) -> dict[str, str]:
    """Header block: 'Name:', 'Account:' '123 (USD, Server, real, Hedge)', 'Company:'."""
    account = {"broker": "", "account_number": "", "currency": "EUR", "leverage": ""}
    for row in soup.find_all("tr")[:25]:
        texts = [_cell_text(c) for c in row.find_all(["th", "td"])]
        texts = [t for t in texts if t]
        if len(texts) < 2:
            continue
        key, val = texts[0].rstrip(":").lower(), texts[1]
        if key == "account":
            m = re.match(r"(\d+)\s*(?:\(([^)]*)\))?", val)
            if m:
                account["account_number"] = m.group(1)
                if m.group(2):
                    cur = re.match(r"\s*([A-Za-z]{3})\b", m.group(2))
                    if cur:
                        account["currency"] = cur.group(1).upper()
        elif key in ("company", "broker"):
            account["broker"] = val
        elif key == "leverage":
            account["leverage"] = val
    return account


def _parse_results(rows: list[list[str]] | None) -> dict[str, str]:
    """Results block: label cells end with ':' followed by a value cell."""
    out: dict[str, str] = {}
    for texts in rows or []:
        cells = [t for t in texts if t]
        for i in range(len(cells) - 1):
            if cells[i].endswith(":") and not cells[i + 1].endswith(":"):
                out[cells[i]] = cells[i + 1]
    return out
