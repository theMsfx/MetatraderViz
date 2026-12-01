"""MT4/MT5 report parsers. Entry point: parse_report()."""

from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from .common import decode_report
from .mt4 import _parse_number, _reconstruct_equity, parse_mt4_soup
from .mt5 import is_mt5_report, parse_mt5_soup

__all__ = ["parse_report", "parse_mt4_report", "_parse_number", "_reconstruct_equity"]


def parse_report(filepath: str | Path) -> dict[str, Any]:
    """Parse an MT4 Detailed Report or MT5 Trade History Report (.htm), auto-detected.

    Returns dict: trades, open_trades, equity (DataFrames), summary, account, report_date_range.
    """
    soup = BeautifulSoup(decode_report(Path(filepath).read_bytes()), "lxml")
    return parse_mt5_soup(soup) if is_mt5_report(soup) else parse_mt4_soup(soup)


parse_mt4_report = parse_report  # backward-compatible name
