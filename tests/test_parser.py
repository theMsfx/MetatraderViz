"""Tests for MT4 .htm report parser."""

import tempfile
from pathlib import Path

import pandas as pd
import pytest

from metatraderviz.parsers import parse_mt4_report, _parse_number

# Minimal MT4 Detailed Report HTML
MT4_SAMPLE = """<!DOCTYPE html>
<html>
<head><title>Statement</title></head>
<body>
<table>
<tr><td>Broker</td><td>TestBroker</td></tr>
<tr><td>Account</td><td>123456</td></tr>
<tr><td>Currency</td><td>EUR</td></tr>
<tr><td>Leverage</td><td>1:100</td></tr>
<tr><td>Deposit/Withdrawal:</td><td>1 000.00</td></tr>
<tr><td>Gross Profit</td><td>500.00</td></tr>
<tr><td>Gross Loss</td><td>200.00</td></tr>
<tr><td>Net Profit</td><td>300.00</td></tr>
</table>
<br>
<table border=1>
<tr><th>Ticket</th><th>Open Time</th><th>Type</th><th>Size</th><th>Item</th><th>Price</th><th>S / L</th><th>T / P</th><th>Close Time</th><th>Price</th><th>Commission</th><th>Taxes</th><th>Swap</th><th>Profit</th></tr>
<tr><td>1001</td><td>2024.01.15 10:30</td><td>buy</td><td>0.10</td><td>EURUSD</td><td>1.09500</td><td>1.09000</td><td>1.10000</td><td>2024.01.15 14:30</td><td>1.09800</td><td>0.00</td><td>0.00</td><td>0.00</td><td>30.00</td></tr>
<tr><td>1002</td><td>2024.01.16 09:00</td><td>sell</td><td>0.20</td><td>GBPUSD</td><td>1.27000</td><td>0.00000</td><td>0.00000</td><td>2024.01.16 16:00</td><td>1.26800</td><td>0.00</td><td>0.00</td><td>-1.50</td><td>-15.00</td></tr>
<tr><td></td><td>2024.01.17 08:00</td><td>balance</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>500.00</td></tr>
</table>
</body>
</html>"""


def test_parse_number():
    assert _parse_number("1 000.00") == 1000.0
    assert _parse_number("-500.00") == -500.0
    assert _parse_number("1,234.56") == 1234.56
    assert _parse_number("1.234,56") == 1234.56
    assert _parse_number("") == 0.0


def test_parse_basic():
    path = Path(tempfile.mktemp(suffix=".htm"))
    path.write_text(MT4_SAMPLE)

    result = parse_mt4_report(str(path))
    path.unlink()

    # Check account
    assert result["account"]["broker"] == "TestBroker"
    assert result["account"]["account_number"] == "123456"
    assert result["account"]["currency"] == "EUR"

    # Check summary
    assert "500.00" in result["summary"].get("Gross Profit", "")

    # Check trades
    trades = result["trades"]
    assert len(trades) == 3
    assert trades.iloc[0]["symbol"] == "EURUSD"
    assert trades.iloc[0]["profit"] == 30.0
    assert trades.iloc[1]["symbol"] == "GBPUSD"
    assert trades.iloc[1]["profit"] == -15.0

    # Check equity curve
    equity = result["equity"]
    assert not equity.empty
    assert len(equity) >= 2


def test_parse_empty_file():
    path = Path(tempfile.mktemp(suffix=".htm"))
    path.write_text("<html><body></body></html>")

    result = parse_mt4_report(str(path))
    path.unlink()

    assert result["trades"].empty
    assert result["equity"].empty


def test_date_range():
    path = Path(tempfile.mktemp(suffix=".htm"))
    path.write_text(MT4_SAMPLE)

    result = parse_mt4_report(str(path))
    path.unlink()

    assert result["report_date_range"][0] == "2024-01-15"
    assert result["report_date_range"][1] == "2024-01-17"
