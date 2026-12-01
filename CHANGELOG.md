# Changelog

Format: [Keep a Changelog](https://keepachangelog.com). Versioning: [SemVer](https://semver.org).

## [1.0.0] - 2026-12-01
First public release as **MetatraderViz** (continuation of the private "MTViewer" prototype).

### Added
- MT4 Detailed Report and MT5 Trade History Report import, auto-detected (UTF-16/UTF-8)
- Dashboard: equity curve with drawdown overlay, daily/monthly P&L, win/loss chart
- Sortable, filterable trade table with CSV export
- Stats: win rate, profit factor, max drawdown, net P&L, average trade
- Multi-account support with account switcher
- Duplicate-safe, atomic imports (overlapping reports are fine)
- Dark mode
- MIT license, README, funding links

### Changed
- Project and package renamed `mtviewer` → `metatraderviz`; env vars are now `METATRADERVIZ_HOST` / `METATRADERVIZ_PORT`
