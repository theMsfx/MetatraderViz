<div align="center">

# 📈 MetatraderViz

**Your MetaTrader history, finally readable.**
Import MT4 / MT5 reports, get equity curves, drawdown, P&L breakdowns and a searchable trade table, all locally, all private.

![version](https://img.shields.io/badge/version-1.0.0-blue) ![python](https://img.shields.io/badge/python-3.10%2B-3776AB) ![license](https://img.shields.io/badge/license-MIT-green)

</div>

## Features

- **Import** MT4 *Detailed Report* and MT5 *Trade History Report* (format auto-detected, UTF-16 supported)
- **Dashboard**: equity curve with drawdown overlay, daily/monthly P&L bars, win/loss chart
- **Trade table**: sortable, filterable, colour-coded, CSV export
- **Stats**: win rate, profit factor, max drawdown, net P&L, average trade
- **Multi-account**: switch accounts from the header; data is partitioned by broker/account number
- **Safe re-imports**: overlapping reports are de-duplicated (same account, ticket, open time)
- **Private by design**: SQLite file on your machine, no cloud, no telemetry
- Runs on Windows, Linux, macOS and Raspberry Pi; dark mode included

## Requirements

- Python 3.10 or newer
- A modern web browser

## Install & compile/run

There is no compile step; it is a pure-Python app.

```bash
git clone https://github.com/theMsfx/MetatraderViz.git
cd MetatraderViz
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Open <http://127.0.0.1:8005>.

## Usage

### 1. Export your history

**MetaTrader 4**: Terminal → *Account History* → right-click → *Save as Detailed Report* (`.htm`).

**MetaTrader 5**: Toolbox → *History* (period: *All history*) → right-click → *Report → HTML* (`.html`).

### 2. Import

Open the **Import** tab and drop the file. MT4/MT5 is detected automatically. Re-importing newer, overlapping reports is safe.

### 3. Explore

Use the Dashboard, Trade table and Stats views. Switch accounts via the dropdown in the header.

## Configuration

| Env var | Default | Description |
|---|---|---|
| `METATRADERVIZ_HOST` | `127.0.0.1` | Listen address (`0.0.0.0` to allow LAN access) |
| `METATRADERVIZ_PORT` | `8005` | Server port |

Data is stored in `data/trades.db` (git-ignored).

### Raspberry Pi / LAN

```bash
METATRADERVIZ_HOST=0.0.0.0 python run.py
# then browse to http://<device-ip>:8005
```

> The app has no authentication. Only expose it on networks you trust.

## Tests

```bash
pip install pytest
pytest tests/ -v
```

## Architecture

- UI: [NiceGUI](https://nicegui.io) · Charts: ECharts · Storage: SQLite (stdlib)
- Parsers: BeautifulSoup4 + lxml in `metatraderviz/parsers/` (`mt4.py`, `mt5.py`)

## Versioning

[SemVer](https://semver.org). Version lives in `metatraderviz/__init__.py`. Release: bump version, update [CHANGELOG](CHANGELOG.md), commit, `git tag vX.Y.Z`.

## Compatibility note

The MT5 parser has been verified against real reports from one broker. If your broker's report fails to import, please open an issue (and **remove personal data** from any sample you attach).

## ☕ Support the project

MetatraderViz is free, open source and built in spare time. If it saved you a spreadsheet headache or sharpened your trading review, fuel the next feature with a coffee:

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-themsfx-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/themsfx)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-themsfx-FF5E5B?logo=kofi&logoColor=white)](https://ko-fi.com/themsfx)

Every coffee keeps the equity curves climbing. 🚀

## License

[MIT](LICENSE) © 2026 theMsfx

*Not affiliated with MetaQuotes. MetaTrader is a trademark of MetaQuotes Ltd. Not financial advice.*
