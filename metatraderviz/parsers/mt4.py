"""MT4/MT5 Detailed Report .htm parser."""

import re
from typing import Any

import pandas as pd
from bs4 import BeautifulSoup, Tag

from .common import _parse_mt_datetime, _parse_numeric_cell, _report_date_range


def parse_mt4_soup(soup: BeautifulSoup) -> dict[str, Any]:
    """Parse an MT4 Detailed Report (already-parsed soup).

    Returns dict with keys:
        trades: DataFrame of trade list (closed trades + balance events)
        equity: DataFrame of reconstructed equity/balance points
        summary: dict of account summary stats
        account: dict with broker, account_number, currency, leverage
        report_date_range: (from, to) date strings
    """

    # Extract broker from title or first div
    broker = ""
    div = soup.find("div")
    if div:
        broker = div.get_text(strip=True)

    # Extract account info from top table
    account = _parse_account_info(soup)

    # Extract closed trades
    trades = _parse_closed_trades(soup)

    # Extract open trades
    open_trades = _parse_open_trades(soup)

    # Extract summary
    summary = _parse_summary_section(soup)

    # Reconstruct equity curve
    equity = _reconstruct_equity(trades, summary)

    return {
        "trades": trades,
        "open_trades": open_trades,
        "equity": equity,
        "summary": summary,
        "account": account,
        "report_date_range": _report_date_range(trades),
    }


def _parse_account_info(soup: BeautifulSoup) -> dict:
    """Parse account identification from the header table."""
    tables = soup.find_all("table")
    if not tables:
        return {"broker": "", "account_number": "", "currency": "EUR", "leverage": ""}

    first_table = tables[0]
    rows = first_table.find_all("tr")
    account = {"broker": "", "account_number": "", "currency": "EUR", "leverage": ""}

    found_account = False
    for row in rows:
        cells = row.find_all("td")
        if not cells:
            continue

        # MT4 real format: "Account: 123 | Name: ..." in merged cells
        first_text = cells[0].get_text(strip=True)
        if first_text.lower().startswith("account:"):
            text = row.get_text(" | ", strip=True)
            parts = text.split(" | ")
            for part in parts:
                part = part.strip()
                if part.lower().startswith("account:"):
                    account["account_number"] = part.split(":", 1)[1].strip()
                elif part.lower().startswith("currency:"):
                    account["currency"] = part.split(":", 1)[1].strip()
                elif part.lower().startswith("leverage:"):
                    lev = part.split(":", 1)[1].strip()
                    if lev and "<!--" not in lev:
                        account["leverage"] = lev
            found_account = True
            break

        # Fallback: key-value table format (e.g. synthetic test)
        if len(cells) >= 2:
            key = first_text.strip().rstrip(":")
            val = cells[1].get_text(strip=True)
            if key.lower() == "account":
                account["account_number"] = val
            elif key.lower() == "currency":
                account["currency"] = val
            elif key.lower() == "leverage":
                account["leverage"] = val

    if not found_account:
        # Try key-value format from the first table's all rows
        pass

    # Broker name: first bold text in a div, or from summary table
    for div in soup.find_all("div"):
        b = div.find("b")
        if b and b.get_text(strip=True):
            account["broker"] = b.get_text(strip=True)
            break

    # Fallback: check summary table for "Broker" row
    if not account["broker"]:
        for table in soup.find_all("table"):
            for row in table.find_all("tr"):
                cells = row.find_all("td")
                if len(cells) >= 2 and cells[0].get_text(strip=True) == "Broker":
                    account["broker"] = cells[1].get_text(strip=True)
                    break

    return account


def _parse_closed_trades(soup: BeautifulSoup) -> pd.DataFrame:
    """Parse the 'Closed Transactions' trade table."""
    # Find the table containing "Closed Transactions"
    tables = soup.find_all("table")
    target_table = None

    for table in tables:
        text = table.get_text()
        if "Closed Transactions" in text and "Ticket" in text:
            target_table = table
            break

    if target_table is None:
        # Fallback: first table with Ticket header
        for table in tables:
            if "Ticket" in table.get_text() and "Open Time" in table.get_text():
                target_table = table
                break

    if target_table is None:
        return pd.DataFrame()

    return _extract_trades_from_table(target_table)


def _parse_open_trades(soup: BeautifulSoup) -> pd.DataFrame:
    """Parse the 'Open Trades' section from the main trade table."""
    tables = soup.find_all("table")
    target_table = None
    for table in tables:
        text = table.get_text()
        if "Open Trades:" in text and "Closed Transactions" in text:
            target_table = table
            break
    if target_table is None:
        return pd.DataFrame()

    rows = target_table.find_all("tr")

    # Find the "Open Trades:" marker and subsequent header row
    open_section_start = -1
    for i, row in enumerate(rows):
        text = row.get_text(strip=True)
        if text == "Open Trades:":
            open_section_start = i
            break
    if open_section_start < 0:
        return pd.DataFrame()

    # Find header row after "Open Trades:" marker
    header = None
    header_index = -1
    for i in range(open_section_start + 1, len(rows)):
        cells = rows[i].find_all(["td", "th"])
        texts = [c.get_text(strip=True) for c in cells]
        if "Ticket" in texts and "Open Time" in texts:
            header = texts
            header_index = i
            break

    if header is None:
        return pd.DataFrame()

    # Normalize header
    seen: dict[str, int] = {}
    header_dedup = []
    for h in header:
        h = h.strip()
        if h in seen:
            seen[h] += 1
            header_dedup.append(f"{h}_{seen[h]}")
        else:
            seen[h] = 0
            header_dedup.append(h)

    # The open trades header has a 9th column that's empty (&nbsp; in closed trades = Close Time)
    # but in open trades it's current price. Columns: Ticket, Open Time, Type, Size, Item,
    # Price, S/L, T/P, (empty/current price), Price, Commission, Taxes, Swap, Profit
    # After deduplication, the two Price columns become "Price" and "Price_1"

    trades = []
    for i in range(header_index + 1, len(rows)):
        row = rows[i]
        cells = row.find_all("td")
        if not cells:
            continue

        first_text = cells[0].get_text(strip=True)
        if first_text in ("Working Orders:", "Summary:", ""):
            # Check if this is the summary row (colspan cells with totals)
            if len(cells) <= 4 and first_text == "":
                break
            if first_text in ("Working Orders:", "Summary:"):
                break
            # Empty first cell but has many cells = spacer row before totals
            row_text = row.get_text(" ", strip=True)
            if "Floating P/L:" in row_text:
                break

        # Check if this is a data row (has a numeric ticket)
        if not first_text or not first_text.isdigit():
            # Might be the "Floating P/L" summary row or spacer
            row_text = row.get_text(" ", strip=True)
            if "Floating P/L" in row_text or not row_text:
                break
            continue

        texts = [c.get_text(strip=True) for c in cells]

        row_data = {}
        for j, h in enumerate(header_dedup):
            if j < len(texts):
                row_data[h] = texts[j]
            else:
                row_data[h] = ""

        trades.append(row_data)

    if not trades:
        return pd.DataFrame()

    df = pd.DataFrame(trades)

    # Rename columns to standard names
    col_map = {
        "Ticket": "ticket",
        "Open Time": "open_time",
        "Type": "type",
        "Size": "size",
        "Item": "symbol",
        "Price": "open_price",
        "S / L": "sl",
        "T / P": "tp",
        "Price_1": "current_price",
        "Commission": "commission",
        "Taxes": "taxes",
        "Swap": "swap",
        "Profit": "floating_pnl",
    }
    df.rename(columns=col_map, inplace=True)
    df = df.loc[:, ~df.columns.duplicated()].copy()

    for col in ["ticket", "open_time", "type", "size", "symbol", "open_price",
                 "current_price", "sl", "tp", "commission", "taxes", "swap", "floating_pnl"]:
        if col not in df.columns:
            df[col] = ""

    # Convert numeric columns
    for col in ("size", "open_price", "current_price", "sl", "tp", "commission", "taxes", "swap", "floating_pnl"):
        if col in df.columns:
            series = df[col]
            if isinstance(series, pd.DataFrame):
                series = series.iloc[:, 0]
            df[col] = series.apply(_parse_numeric_cell)

    df["open_time"] = df["open_time"].apply(_parse_mt_datetime)
    df["ticket"] = pd.to_numeric(
        df["ticket"].astype(str).str.extract(r"(\d+)", expand=False),
        errors="coerce",
    ).fillna(0).astype(int)

    return df


def _extract_trades_from_table(table: Tag) -> pd.DataFrame:
    """Extract trade rows from the closed trades table."""
    rows = table.find_all("tr")
    header = None
    header_index = -1

    # Find header row with "Ticket" and "Open Time"
    for i, row in enumerate(rows):
        cells = row.find_all(["td", "th"])
        texts = [c.get_text(strip=True) for c in cells]
        if "Ticket" in texts and "Open Time" in texts:
            header = texts
            header_index = i
            break

    if header is None:
        return pd.DataFrame()

    # Normalize header: replace duplicate names
    seen: dict[str, int] = {}
    header_dedup = []
    for h in header:
        h = h.strip()
        if h in seen:
            seen[h] += 1
            header_dedup.append(f"{h}_{seen[h]}")
        else:
            seen[h] = 0
            header_dedup.append(h)

    trades = []
    for i, row in enumerate(rows):
        if i <= header_index:
            continue

        cells = row.find_all("td")
        if not cells:
            continue

        # Check if this is a balance/deposit/withdrawal row with large colspan
        # These have fewer <td> elements because of colspan
        row_text = row.get_text(" ", strip=True)
        if not row_text:
            continue

        # Stop at "Working Orders" or "Summary" or "Open Trades"
        first_text = cells[0].get_text(strip=True)
        if first_text in ("Working Orders:", "Summary:", "Open Trades:"):
            break

        # Balance rows have colspan=10 on the "Item" cell
        is_balance = False
        for cell in cells:
            colspan = int(cell.get("colspan", 1))
            if colspan >= 8:
                is_balance = True
                break
        # Also detect by text content
        if not is_balance:
            # Check if any cell has "Deposit", "Withdrawal", "Credit", "Trade - Div"
            for cell in cells:
                text = cell.get_text(strip=True)
                if any(kw in text for kw in ("Deposit -", "Withdrawal -", "Credit -", "Trade - Div", "Archived to")):
                    is_balance = True
                    break

        if is_balance:
            # Parse balance row: Ticket, OpenTime, Type, Description(merged), Profit
            texts = [c.get_text(strip=True) for c in cells]
            ticket = texts[0] if len(texts) > 0 else ""
            open_time = texts[1] if len(texts) > 1 else ""
            trade_type = texts[2] if len(texts) > 2 else "balance"
            description = ""
            for cell in cells:
                if int(cell.get("colspan", 1)) >= 8:
                    description = cell.get_text(strip=True)
                    break
            profit = texts[-1] if len(texts) > 1 else "0"

            # Use raw header keys so rename/dedup applies uniformly to all rows
            row_data = {}
            for h in header_dedup:
                row_data[h] = ""
            row_data["Ticket"] = _clean_ticket(ticket)
            row_data["Open Time"] = open_time
            row_data["Type"] = trade_type
            row_data["Item"] = description or trade_type
            row_data["Close Time"] = open_time
            row_data["Profit"] = profit
            if "Commission" in header_dedup:
                row_data["Commission"] = "0"
            if "Taxes" in header_dedup:
                row_data["Taxes"] = "0"
            if "Swap" in header_dedup:
                row_data["Swap"] = "0"
            trades.append(row_data)
            continue

        # Regular trade row
        texts = [c.get_text(strip=True) for c in cells]

        # Map to header columns
        row_data = {}
        for j, h in enumerate(header_dedup):
            if j < len(texts):
                row_data[h] = texts[j]
            else:
                row_data[h] = ""

        trades.append(row_data)

    if not trades:
        return pd.DataFrame()

    df = pd.DataFrame(trades)

    # Rename columns to standard names
    col_map = {
        "Ticket": "ticket",
        "Open Time": "open_time",
        "Type": "type",
        "Size": "size",
        "Item": "symbol",
        "Price": "open_price",
        "S / L": "sl",
        "T / P": "tp",
        "Close Time": "close_time",
        "Price_1": "close_price",
        "Commission": "commission",
        "Taxes": "taxes",
        "Swap": "swap",
        "Profit": "profit",
    }
    df.rename(columns=col_map, inplace=True)

    # Remove any accidental duplicate columns
    df = df.loc[:, ~df.columns.duplicated()].copy()

    # Ensure all required columns exist
    for col in ["ticket", "open_time", "type", "size", "symbol", "open_price",
                 "sl", "tp", "close_time", "close_price", "commission", "taxes",
                 "swap", "profit"]:
        if col not in df.columns:
            df[col] = ""

    # Convert numeric columns
    numeric_cols = ["size", "open_price", "close_price", "sl", "tp", "commission", "taxes", "swap", "profit"]
    for col in numeric_cols:
        if col in df.columns:
            series = df[col]
            if isinstance(series, pd.DataFrame):
                # Column name maps to multiple columns - use iloc to get first
                series = series.iloc[:, 0]
            df[col] = series.apply(_parse_numeric_cell)

    # Parse dates
    for col in ("open_time", "close_time"):
        df[col] = df[col].apply(_parse_mt_datetime)

    # Clean ticket
    df["ticket"] = pd.to_numeric(
        df["ticket"].astype(str).str.extract(r"(\d+)", expand=False),
        errors="coerce",
    ).fillna(0).astype(int)

    # Drop malformed rows: ticket=0 AND no valid open_time (HTML summary/footer rows)
    before = len(df)
    df = df[
        (df["ticket"] > 0) | df["open_time"].notna()
    ].copy()
    dropped = before - len(df)
    if dropped:
        print(f"[parser] Dropped {dropped} malformed row(s) (ticket=0, no timestamp)")

    return df


def _clean_ticket(value: str) -> str:
    """Extract ticket number from a cell that may contain a title attribute."""
    return re.sub(r"[^\d]", "", str(value))


def _parse_summary_section(soup: BeautifulSoup) -> dict[str, str]:
    """Extract summary statistics from the Details/Summary section."""
    summary = {}

    # Find all tables and look for the summary section
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        in_summary = False

        for row in rows:
            text = row.get_text(" ", strip=True)
            cells = row.find_all("td")

            if "Summary:" in text:
                in_summary = True
                continue
            if in_summary and "Details:" in text:
                # Keep going through details section
                pass

            if not in_summary:
                continue

            # Parse key-value pairs from the row
            row_kvs = _extract_key_values(row)
            summary.update(row_kvs)

            # Stop at the graph image
            if row.find("img"):
                # Still parse details after the graph
                pass

        if summary:
            break

    if not summary:
        # Fallback: parse key-value pairs from all tables (simple 2-cell rows)
        for table in soup.find_all("table"):
            for row in table.find_all("tr"):
                cells = row.find_all("td")
                if len(cells) >= 2:
                    key = cells[0].get_text(strip=True).rstrip(":")
                    val = cells[1].get_text(strip=True)
                    if key and val and key != val:
                        summary[key] = val

    return summary


def _extract_key_values(row: Tag) -> dict[str, str]:
    """Extract key-value pairs from a summary row with complex colspan layout."""
    cells = row.find_all("td")
    result = {}

    # Build a flat list of (text, is_bold, class) from cells
    items = []
    for cell in cells:
        text = cell.get_text(strip=True)
        if not text:
            continue
        is_bold = cell.find("b") is not None or cell.get("b") is not None
        items.append((text, is_bold))

    if not items:
        return result

    # Try to pair keys with values
    i = 0
    while i < len(items) - 1:
        key = items[i][0]
        val = items[i + 1][0]

        # A key typically ends with ":" and is bold
        if key.endswith(":") and not val.endswith(":"):
            result[key] = val
            i += 2
        elif key.endswith(":") and val.endswith(":"):
            # Key with no value (take next non-key as value)
            result[key] = ""
            i += 1
        else:
            i += 1

    return result


def _reconstruct_equity(trades: pd.DataFrame, summary: dict) -> pd.DataFrame:
    """Reconstruct equity/balance curve from trade history."""
    if trades.empty:
        return pd.DataFrame(columns=["timestamp", "balance", "equity"])

    # Sort by close_time for balance progression.
    # "Archived to" balance rows carry forward the pre-report starting balance.
    df = trades.sort_values("close_time").reset_index(drop=True)

    points = []
    balance = 0.0

    for _, row in df.iterrows():
        t = row.get("close_time")
        if pd.isna(t):
            t = row.get("open_time")
            if pd.isna(t):
                continue

        pnl = float(row.get("profit", 0) or 0)
        ttype = str(row.get("type", "")).lower()

        if ttype in ("balance", "deposit"):
            # Deposit adds to balance
            balance += pnl if pnl > 0 else 0
        elif ttype == "withdrawal":
            balance -= abs(pnl)
        else:
            balance += pnl

        points.append({
            "timestamp": t,
            "balance": round(balance, 2),
            "equity": round(balance, 2),
        })

    if not points:
        return pd.DataFrame(columns=["timestamp", "balance", "equity"])

    return pd.DataFrame(points)


def _parse_number(value: str) -> float:
    """Parse a numeric value from MT4 summary string, handling various formats."""
    if not value:
        return 0.0
    # Remove everything except digits, commas, periods, and minus
    cleaned = re.sub(r"[^\d.,\-]", "", str(value))
    if not cleaned or cleaned == "-":
        return 0.0
    # Handle thousand/decimal separators
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        if len(cleaned.split(",")[-1]) <= 2 and cleaned.count(",") == 1:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0
