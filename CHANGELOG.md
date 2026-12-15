# Changelog

Format: [Keep a Changelog](https://keepachangelog.com). Versioning: [SemVer](https://semver.org).

## [1.1.0] - 2026-12-15
### Added
- MT5: balance rows are now classified as `deposit`, `withdrawal`, `transfer` or `adjustment` (dividends, corporate actions, fees, credit/bonus) from the broker's label, with a sign-based fallback for unknown labels

### Fixed
- Net deposits now include withdrawals and transfers (previously everything was one `balance` type)
- Negative balance rows (withdrawals, dividend charges) were ignored in the running balance and max-drawdown calculations; they are now applied
- Dividends/fees no longer count as deposits in the Deposits chart

### Notes
- Older databases keep the legacy `balance` type, which is still treated as a non-trade cash movement. Re-import a report to get the new classification.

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
