"""Tests for MT5 Trade History Report parsing (synthetic, UTF-16 like real MT5)."""

import pytest

from metatraderviz.parsers import parse_mt4_report

MT5_SAMPLE = """<html><head><title>Trade History Report</title></head><body>
<table>
<tr><th colspan="14"><div><b>Trade History Report</b></div></th></tr>
<tr><th colspan="3">Name:</th><th colspan="11"><b>Test User</b></th></tr>
<tr><th colspan="3">Account:</th><th colspan="11"><b>5012345 (USD, MetaQuotes-Demo, demo, Hedge)</b></th></tr>
<tr><th colspan="3">Company:</th><th colspan="11"><b>MetaQuotes Ltd.</b></th></tr>
<tr><th colspan="14"><div><b>Positions</b></div></th></tr>
<tr><th>Time</th><th>Position</th><th>Symbol</th><th>Type</th><th>Volume</th><th>Price</th><th>S / L</th><th>T / P</th><th>Time</th><th>Price</th><th>Commission</th><th>Swap</th><th>Profit</th></tr>
<tr><td>2024.01.15 10:30:05</td><td>20001</td><td>EURUSD</td><td>buy</td><td colspan="8"></td><td>0.10</td><td>1.09500</td><td>1.09000</td><td>1.10000</td><td>2024.01.15 14:30:10</td><td>1.09800</td><td>-0.70</td><td>0.00</td><td>30.00</td></tr>
<tr><td>2024.01.16 09:00:00</td><td>20002</td><td>XAUUSD</td><td>sell</td><td colspan="8"></td><td>1.00</td><td>2 030.50</td><td></td><td></td><td>2024.01.16 16:00:00</td><td>2 035.00</td><td>-7.00</td><td>-1.50</td><td>-450.00</td></tr>
<tr><th colspan="14"><div><b>Deals</b></div></th></tr>
<tr><th>Time</th><th>Deal</th><th>Symbol</th><th>Type</th><th>Direction</th><th>Volume</th><th>Price</th><th>Order</th><th>Commission</th><th>Fee</th><th>Swap</th><th>Profit</th><th>Balance</th><th>Comment</th></tr>
<tr><td>2024.01.10 08:00:00</td><td>1</td><td></td><td>balance</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>10 000.00</td><td>10 000.00</td><td>Deposit</td></tr>
<tr><td>2024.01.15 10:30:05</td><td>2</td><td>EURUSD</td><td>buy</td><td>in</td><td>0.10</td><td>1.09500</td><td>3</td><td>-0.35</td><td>0.00</td><td>0.00</td><td>0.00</td><td>9 999.65</td><td></td></tr>
<tr><td>2024.01.15 14:30:10</td><td>3</td><td>EURUSD</td><td>sell</td><td>out</td><td>0.10</td><td>1.09800</td><td>4</td><td>-0.35</td><td>0.00</td><td>0.00</td><td>30.00</td><td>10 029.30</td><td></td></tr>
<tr><td colspan="8"></td><td>-0.70</td><td>0.00</td><td>0.00</td><td>30.00</td><td>10 029.30</td><td></td></tr>
</table></body></html>"""


@pytest.fixture(params=["utf-16", "utf-8"])
def report(request, tmp_path):
    p = tmp_path / "ReportHistory.html"
    p.write_bytes(MT5_SAMPLE.encode(request.param))
    return parse_mt4_report(p)


def test_account(report):
    acc = report["account"]
    assert acc["account_number"] == "5012345"
    assert acc["currency"] == "USD"
    assert acc["broker"] == "MetaQuotes Ltd."


def test_trades(report):
    t = report["trades"]
    real = t[~t["type"].isin(["deposit", "withdrawal", "transfer", "adjustment", "balance"])]
    assert len(real) == 2
    eur = real[real["ticket"] == 20001].iloc[0]
    assert eur["symbol"] == "EURUSD" and eur["type"] == "buy"
    assert eur["open_price"] == 1.095 and eur["close_price"] == 1.098
    assert eur["commission"] == -0.70 and eur["profit"] == 30.0
    assert str(eur["close_time"]) == "2024-01-15 14:30:10"
    gold = real[real["ticket"] == 20002].iloc[0]
    assert gold["open_price"] == 2030.5  # thousands space stripped
    assert gold["sl"] == 0 and gold["tp"] == 0 and gold["close_price"] == 2035.0  # spacer cell doesn't shift cols


def test_balance_row(report):
    t = report["trades"]
    bal = t[t["type"] == "deposit"]
    assert len(bal) == 1 and bal.iloc[0]["profit"] == 10000.0


def test_equity_from_deals(report):
    eq = report["equity"]
    assert list(eq["balance"]) == [10000.0, 9999.65, 10029.3]


def test_classify_balance_row():
    from metatraderviz.parsers.common import classify_balance_row as c
    assert c("OTXX-DP(94229122)-E", 250.0) == "deposit"
    assert c("OTXX-WD(94229122)-E", -500.0) == "withdrawal"
    assert c("146131233450742-TRANSFER", -1000.0) == "transfer"
    assert c("DivPaid1.9#USSPX500", 1.62) == "adjustment"
    assert c("DivCharged2#USSPX500", -0.09) == "adjustment"
    assert c("CORPORATE_ACTION", -4.88) == "adjustment"
    assert c("Deposit", 10000.0) == "deposit"
    assert c("", 100.0) == "deposit"        # unknown label: sign fallback
    assert c("Balance", -50.0) == "withdrawal"
