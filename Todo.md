# Todo

## Open
- [ ] Test MT5 parser with more brokers (verified: broker MT5 only)
- [ ] Report says 2134 trades vs 2131 Positions rows (broker) — likely partial closes; investigate
- [ ] MT4 equity: rebuild from deduped trades across batches (baselines differ per report)
- [ ] "All accounts" view (needs per-currency handling)
- [ ] Delete single account/batch from UI
- [ ] Reject non-report uploads earlier (size/type checks beyond `accept`)

## Done
- [x] Account switcher (verified in browser), version display (2.0.0)
- [x] MT5 parser verified on real broker report
- [x] MT5 parser (`metatraderviz/parsers/mt5.py`)
- [x] Atomic imports, errors raise (no `except: continue`), `executemany`
- [x] Cross-batch dedup + one-time legacy dedupe in `init_db`
- [x] `ui.refreshable` instead of `location.reload()`
- [x] `parsers/` package, no circular import
