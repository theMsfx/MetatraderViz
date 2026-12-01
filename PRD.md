# PRD — MetatraderViz

Local web app to import MT4/MT5 trade history and answer "How am I doing?" fast. See SPEC.md for detail.

## Phase 1 — MT4 viewer (done)
- Step 1: Detailed Report parser, SQLite store
- Step 2: Dashboard (equity, daily/monthly P&L, win/loss), trade table, CSV export

## Phase 2 — MT5 + robust import (done, 0.2.0)
- Step 1: MT5 Trade History Report parser, auto-detect
- Step 2: Cross-batch dedup, atomic import, no silent drops
- Step 3: In-place refresh

## Phase 3 — next
- Validate MT5 parser on real reports
- Equity curve for incremental MT4 imports (per-report baseline differs)
- Multi-account switcher
- Drop full-table `iterrows` in UI helpers for Pi 3B+ performance
