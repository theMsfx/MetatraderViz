<div align="center">

# 📈 MetatraderViz

### Know your edge. Stop guessing.

**Turn your MetaTrader 4 / 5 history into equity curves, drawdown, win rate and profit factor, on your own machine.**

![version](https://img.shields.io/badge/version-1.1.0-blue) ![python](https://img.shields.io/badge/python-3.10%2B-3776AB) ![license](https://img.shields.io/badge/license-MIT-green) ![privacy](https://img.shields.io/badge/data-100%25%20local-success)

</div>

---

## Why MetatraderViz?

Your broker's statement is a wall of rows. MetatraderViz turns it into the answers a trader actually wants:

- *Am I really profitable, or just lucky this month?*
- *How deep was my worst drawdown, and how long did it last?*
- *Which symbols make me money, and which bleed me?*
- *What's my profit factor and win rate across the whole account?*

**Your data never leaves your computer.** No account, no cloud, no login to your broker, no API keys. You export a report from MetaTrader, drop it in, done.

## See it in action

> Screenshots use a fully synthetic demo account (random trades, fake account number), not real trading data.

![Dashboard: equity curve with deposits, monthly P&L, win/loss and per-symbol stats](docs/dashboard.png)

<table>
<tr>
<td width="50%"><b>Trade table</b><br><img src="docs/trades.png" alt="Sortable trade table"></td>
<td width="50%"><b>Import</b><br><img src="docs/import.png" alt="Drag-and-drop MT4/MT5 report import"></td>
</tr>
</table>

## What you get

| | |
|---|---|
| 📊 **Equity curve** | Balance/equity over time with a drawdown overlay and daily P&L bars |
| 📅 **Monthly P&L** | See which months made or lost money at a glance |
| 🎯 **Key stats** | Win rate, profit factor, max drawdown, net P&L, average trade, open P&L |
| 🪙 **Per-symbol breakdown** | Find your best and worst instruments |
| 🧾 **Trade table** | Sortable, filterable, colour-coded; export to CSV |
| 🔍 **Filters** | By symbol and period (all time, current year, specific year, custom range) |
| 💼 **Multi-account** | Demo and live, several brokers; switch from the header |
| ♻️ **Safe re-imports** | Import a newer report over an older one: duplicates are skipped automatically |
| 🌙 **Dark mode** | For late-night review sessions |

Works with **MT4** (Detailed Report) and **MT5** (Trade History Report). The format is detected automatically.

## Quick start (about 2 minutes)

You need [Python 3.10+](https://www.python.org/downloads/). There is nothing to compile.

```bash
git clone https://github.com/theMsfx/MetatraderViz.git
cd MetatraderViz
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS
pip install -r requirements.txt
python run.py
```

Then open **<http://127.0.0.1:8005>** in your browser.

## How to use it

### Step 1: Export your history from MetaTrader

**MetaTrader 4**
1. Open the **Terminal** window → **Account History** tab
2. Right-click → choose your period (e.g. *All History*)
3. Right-click → **Save as Detailed Report** → saves an `.htm` file

**MetaTrader 5**
1. Open the **Toolbox** → **History** tab, set the period to **All history**
2. Right-click → **Report → HTML** → saves an `.html` file

### Step 2: Import

Go to the **Import** tab and drag the file in. MetatraderViz detects MT4 vs MT5 and shows how many trades were added and how many were skipped as duplicates.

### Step 3: Analyse

- **Dashboard**: equity curve, drawdown, monthly P&L, win/loss split, per-symbol stats
- **Trades**: every trade, sortable and filterable, with CSV export
- **Settings**: dark mode and database info

Come back after your next trading week, export again, import again. Your history builds up, no duplicates.

## Good to know

- **Your reports and database stay private.** They live in `data/` (created on first run) and are excluded from git. Never attach a real report to a public GitHub issue; it contains your account number.
- **Deposits, withdrawals and transfers** are detected and tracked for the equity curve and "net deposits", but are not counted as trading P&L. Dividends, corporate actions and fees are shown as adjustments.
- **Broker compatibility:** the MT5 parser has been verified on one broker's real reports. If yours doesn't import, open an issue with a sanitized sample.
- **Not a trading signal tool.** It analyses the past; it doesn't predict anything.

## Configuration

| Env var | Default | Description |
|---|---|---|
| `METATRADERVIZ_HOST` | `127.0.0.1` | Listen address (`0.0.0.0` to allow LAN access) |
| `METATRADERVIZ_PORT` | `8005` | Server port |

### Run on a Raspberry Pi / home server

```bash
METATRADERVIZ_HOST=0.0.0.0 python run.py
# then browse to http://<device-ip>:8005 from any device on your network
```

> There is no login. Only expose it on networks you trust.

## For developers

```bash
pip install pytest
pytest tests/ -v
```

- UI: [NiceGUI](https://nicegui.io) · Charts: ECharts · Storage: SQLite (stdlib)
- Parsers: BeautifulSoup4 + lxml in `metatraderviz/parsers/` (`mt4.py`, `mt5.py`, auto-detect in `__init__.py`)
- Versioning: [SemVer](https://semver.org). Version lives in `metatraderviz/__init__.py`. Release = bump version, update [CHANGELOG](CHANGELOG.md), commit, `git tag vX.Y.Z`.

## ☕ Support the project

MetatraderViz is free, open source and built in spare time. If it saved you a spreadsheet headache or sharpened your weekly review, fuel the next feature with a coffee:

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-themsfx-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/themsfx)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-themsfx-FF5E5B?logo=kofi&logoColor=white)](https://ko-fi.com/themsfx)

Every coffee keeps the equity curve climbing. 🚀

## License

[MIT](LICENSE) © 2026 theMsfx

*Not affiliated with MetaQuotes. MetaTrader is a trademark of MetaQuotes Ltd. Nothing here is financial advice; past performance does not guarantee future results.*
