"""MetatraderViz — MT4/MT5 Trade Log Viewer. NiceGUI application."""

import os
from datetime import datetime
from pathlib import Path

import pandas as pd
from nicegui import ui

from . import db
from .components import (
    equity_chart,
    import_history_table,
    monthly_chart,
    open_trades_table,
    split_equity_chart,
    stats_cards,
    symbol_stats_table,
    trade_table,
    win_loss_chart,
)
from . import __version__
from .parsers import parse_report

TEMP_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"


class AppState:
    """Reactive application state."""

    def __init__(self):
        self.trades = pd.DataFrame()
        self.equity = pd.DataFrame()
        self.open_trades = pd.DataFrame()
        self.stats: dict = {}
        self.account_id: int | None = None  # None = all (only when no accounts)
        self.dark_mode = True


state = AppState()


def refresh_data() -> None:
    """Reload data of the selected account from the database into app state."""
    aid = state.account_id
    state.trades = db.get_trades(account_id=aid)
    state.equity = db.get_equity_curve(account_id=aid)
    state.open_trades = db.get_open_trades(account_id=aid)
    state.stats = db.get_stats(account_id=aid)


def select_account(account_id: int | None) -> None:
    state.account_id = account_id
    refresh_data()
    refresh_ui()


async def handle_upload(e) -> None:
    """Handle .htm file upload: parse, store, refresh."""
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    filename = Path(e.file.name or "report.htm").name  # strip any path parts
    filepath = TEMP_DIR / filename
    await e.file.save(str(filepath))

    ui.notify("Parsing report...", type="ongoing")
    try:
        result = parse_report(str(filepath))
    except Exception as exc:
        ui.notify(f"Parse error: {exc}", type="negative")
        return
    finally:
        filepath.unlink(missing_ok=True)  # uploads are temp; data lives in DB

    trades = result.get("trades", pd.DataFrame())
    if trades.empty:
        ui.notify("No trades found. Expected MT4 Detailed Report or MT5 Trade History Report (.htm/.html).", type="warning")
        return

    equity = result.get("equity", pd.DataFrame())
    open_trades = result.get("open_trades", pd.DataFrame())
    account = result.get("account", {})

    ui.notify(f"Importing {len(trades)} trades...", type="ongoing")
    try:
        import_result = db.import_report(
            account=account,
            filename=filename,
            trades=trades,
            equity=equity,
            open_trades=open_trades,
        )
    except Exception as exc:
        ui.notify(f"Import failed, nothing saved: {exc}", type="negative")
        return

    state.account_id = import_result["account_id"]  # switch to the imported account
    refresh_data()
    refresh_ui()
    account_switcher.refresh()

    skipped = import_result["trades_skipped"]
    msg = (
        f"Imported {import_result['trades_inserted']} new trades "
        f"({import_result['from_date']} to {import_result['to_date']})"
    )
    if skipped:
        msg += f", {skipped} already imported (skipped)"
    ui.notify(msg, type="positive" if import_result["trades_inserted"] else "warning")


@ui.refreshable
def import_history_view() -> None:
    import_history_table()


def refresh_ui() -> None:
    """Re-render data views in place (no page reload)."""
    dashboard_tab.refresh()
    trades_tab.refresh()
    settings_tab.refresh()
    import_history_view.refresh()


def import_tab() -> None:
    """Import tab: file upload and import history."""
    ui.markdown("## Import MT4 / MT5 Report").classes("mb-4")
    ui.markdown(
        "MT4: Terminal → Account History → Right-click → **Save as Detailed Report**.  \n"
        "MT5: Toolbox → History → Right-click → **Report → HTML**.  \n"
        "Upload the file below (format auto-detected)."
    ).classes("text-gray-400 mb-4")

    upload = ui.upload(
        on_upload=handle_upload,
        auto_upload=True,
        max_file_size=50_000_000,
        label="Drop MT4/MT5 report (.htm/.html) here or click to browse",
    ).classes("w-full")
    upload.props("accept=.htm,.html")

    ui.separator().classes("my-6")
    ui.markdown("### Import History").classes("mb-2")
    import_history_view()


def _trading_only(trades: pd.DataFrame) -> pd.DataFrame:
    """Return trades with balance/deposit/withdrawal rows removed."""
    return trades[trades["type"] != "balance"].copy()


def _recompute_equity(trades: pd.DataFrame) -> pd.DataFrame:
    """Recompute equity curve from a trade list."""
    from .parsers import _reconstruct_equity
    return _reconstruct_equity(trades, {})


def _deposits_curve(trades: pd.DataFrame) -> pd.DataFrame:
    """Recompute cumulative deposits curve over time."""
    df = trades.sort_values("close_time").reset_index(drop=True)
    points = []
    running = 0.0
    for _, row in df.iterrows():
        t = row.get("close_time")
        if pd.isna(t):
            t = row.get("open_time")
            if pd.isna(t):
                continue
        ttype = str(row.get("type", "")).lower()
        pnl = float(row.get("profit", 0) or 0)
        if ttype in ("balance", "deposit"):
            running += pnl if pnl > 0 else 0
        elif ttype == "withdrawal":
            running -= abs(pnl)
        points.append({"timestamp": t, "deposits": round(running, 2)})
    if not points:
        return pd.DataFrame(columns=["timestamp", "deposits"])
    return pd.DataFrame(points)


def _daily_pnl(trades: pd.DataFrame) -> pd.DataFrame:
    """Compute daily P&L from trade data."""
    df = trades[trades["type"] != "balance"].copy()
    if df.empty:
        return pd.DataFrame(columns=["date", "pnl"])
    time_col = "close_time" if "close_time" in df.columns else "open_time"
    df[time_col] = pd.to_datetime(df[time_col])
    df = df[df[time_col].notna()]
    if df.empty:
        return pd.DataFrame(columns=["date", "pnl"])
    daily = df.set_index(time_col).resample("D")["profit"].agg(["sum", "count"])
    daily = daily.reset_index()
    daily.columns = ["date", "pnl", "trade_count"]
    daily = daily[daily["trade_count"] > 0].copy()  # only days with trades
    daily["pnl"] = daily["pnl"].round(2)
    return daily


def _trading_pnl_equity(trades: pd.DataFrame) -> pd.DataFrame:
    """Recompute equity curve excluding all deposit/balance rows (pure trading P&L)."""
    df = trades.sort_values("close_time").reset_index(drop=True)
    points = []
    balance = 0.0
    for _, row in df.iterrows():
        t = row.get("close_time")
        if pd.isna(t):
            t = row.get("open_time")
            if pd.isna(t):
                continue
        ttype = str(row.get("type", "")).lower()
        pnl = float(row.get("profit", 0) or 0)
        if ttype not in ("balance", "deposit", "withdrawal"):
            balance += pnl
        points.append({"timestamp": t, "balance": round(balance, 2), "equity": round(balance, 2)})
    if not points:
        return pd.DataFrame(columns=["timestamp", "balance", "equity"])
    return pd.DataFrame(points)


def _compute_streaks(trades: pd.DataFrame) -> tuple[int, int]:
    """Return (max_win_streak, max_loss_streak) from trade P&L sequence."""
    df = trades[trades["type"] != "balance"].sort_values("close_time")
    max_win = max_loss = cur_win = cur_loss = 0
    for pnl in df["profit"]:
        if pnl > 0:
            cur_win += 1
            cur_loss = 0
            max_win = max(max_win, cur_win)
        elif pnl < 0:
            cur_loss += 1
            cur_win = 0
            max_loss = max(max_loss, cur_loss)
        # break-even: reset both
        else:
            cur_win = cur_loss = 0
    return max_win, max_loss


def _compute_stats_from_trades(trades: pd.DataFrame) -> dict:
    """Compute stats dict from a DataFrame in-memory (no DB query)."""
    df = trades[trades["type"] != "balance"]
    total = len(df)
    wins = int((df["profit"] > 0).sum())
    losses = int((df["profit"] < 0).sum())
    net_pnl = df["profit"].sum()
    gross_profit = df.loc[df["profit"] > 0, "profit"].sum()
    gross_loss = df.loc[df["profit"] < 0, "profit"].sum()
    avg_win = gross_profit / wins if wins > 0 else 0
    avg_loss = gross_loss / losses if losses < 0 else 0
    profit_factor = abs(gross_profit / gross_loss) if gross_loss != 0 else float("inf")
    win_rate = (wins / total * 100) if total > 0 else 0
    avg_trade = net_pnl / total if total > 0 else 0
    max_dd = _compute_max_dd(trades)
    max_win_str, max_loss_str = _compute_streaks(trades)
    balance, current_dd = _current_balance_and_dd(trades)
    # Net deposits: sum of balance/deposit/withdrawal rows in the filtered set
    deposit_mask = trades["type"].isin(["balance", "deposit", "withdrawal"])
    net_deposits = trades.loc[deposit_mask, "profit"].sum()
    return {
        "total_trades": total,
        "wins": wins,
        "losses": losses,
        "win_rate": round(win_rate, 1),
        "net_pnl": round(net_pnl, 2),
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "avg_trade": round(avg_trade, 2),
        "profit_factor": round(profit_factor, 2) if profit_factor != float("inf") else None,
        "max_drawdown": round(max_dd, 2),
        "current_balance": round(balance, 2),
        "current_drawdown": round(current_dd, 2),
        "net_deposits": round(net_deposits, 2),
    }


def _compute_max_dd(trades: pd.DataFrame) -> float:
    """Max drawdown from trade P&L sequence."""
    df = trades.sort_values("close_time")
    peak = 0.0
    max_dd = 0.0
    running = 0.0
    for _, row in df.iterrows():
        ttype = str(row.get("type", "")).lower()
        pnl = float(row.get("profit", 0) or 0)
        if ttype in ("balance", "deposit"):
            running += pnl if pnl > 0 else 0
        elif ttype == "withdrawal":
            running -= abs(pnl)
        else:
            running += pnl
        if running > peak:
            peak = running
        dd = peak - running
        if dd > max_dd:
            max_dd = dd
    return max_dd


def _current_balance_and_dd(trades: pd.DataFrame) -> tuple[float, float]:
    """Return (current_balance, current_drawdown) from the trade sequence."""
    df = trades.sort_values("close_time")
    peak = 0.0
    running = 0.0
    for _, row in df.iterrows():
        ttype = str(row.get("type", "")).lower()
        pnl = float(row.get("profit", 0) or 0)
        if ttype in ("balance", "deposit"):
            running += pnl if pnl > 0 else 0
        elif ttype == "withdrawal":
            running -= abs(pnl)
        else:
            running += pnl
        if running > peak:
            peak = running
    return running, peak - running


def _filter_trades_by_date(trades: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Filter trades DataFrame by close_time date range."""
    if not start and not end:
        return trades

    def _valid_date(s: str) -> bool:
        if not s:
            return False
        # Must be a full YYYY-MM-DD, not partial like "2026-05-"
        parts = s.split("-")
        return len(parts) == 3 and all(p.isdigit() for p in parts)

    df = trades.copy()
    time_col = "close_time" if "close_time" in df.columns else "open_time"
    df[time_col] = pd.to_datetime(df[time_col])
    if start and _valid_date(start):
        df = df[df[time_col] >= pd.Timestamp(start)]
    if end and _valid_date(end):
        df = df[df[time_col] <= pd.Timestamp(end) + pd.Timedelta(days=1)]
    return df


@ui.refreshable
def dashboard_tab() -> None:
    """Dashboard tab: stats cards, equity curve, monthly P&L, win/loss pie."""
    if state.trades.empty:
        ui.markdown("## Dashboard").classes("mb-4")
        ui.label("Import an MT4 report to see your dashboard.").classes("text-gray-500 mt-8")
        return

    # --- Spinner overlay ---
    spinner_overlay = ui.element("div").classes("fixed inset-0 z-50 flex items-center justify-center bg-black/20")
    with spinner_overlay:
        with ui.card().classes("p-6 flex flex-col items-center gap-3"):
            ui.spinner(size="lg", type="bars")
            ui.label("Loading...").classes("text-gray-400")
    spinner_overlay.set_visibility(False)

    def _show_spinner():
        spinner_overlay.set_visibility(True)

    def _hide_spinner_and_build():
        build_dashboard()
        spinner_overlay.set_visibility(False)

    def _deferred_rebuild():
        _show_spinner()
        ui.timer(0.05, _hide_spinner_and_build, once=True)

    # --- Filter row ---
    with ui.row().classes("w-full gap-4 items-center flex-wrap"):
        raw_symbols = state.trades[state.trades["type"] != "balance"]["symbol"].dropna()
        unique_symbols = sorted(
            s for s in raw_symbols.unique()
            if s and s.strip() and s.lower() not in ("archived",) and not s.startswith("-")
        )
        symbol_select = ui.select(
            label="Symbol",
            options=["All"] + list(unique_symbols),
            value="All",
        ).props("dense").classes("w-40")

        # Quick year selector
        this_year = pd.Timestamp.now().year
        trade_years = sorted(
            pd.to_datetime(state.trades["close_time"]).dropna().dt.year.unique().astype(int),
            reverse=True,
        )
        year_options = ["All", "Current Year"] + [str(y) for y in trade_years] + ["Custom"]
        quick_date = ui.select(
            label="Period",
            options=year_options,
            value="Current Year",
        ).props("dense").classes("w-36")

        # Full data range for "All"
        _all_from = pd.to_datetime(state.trades["close_time"]).min().strftime("%Y-%m-%d")
        _all_to = pd.to_datetime(state.trades["close_time"]).max().strftime("%Y-%m-%d")

        date_start = ui.date_input(label="From", value=f"{this_year}-01-01").props("dense outlined").classes("w-36")
        date_end = ui.date_input(label="To", value=pd.Timestamp.now().strftime("%Y-%m-%d")).props("dense outlined").classes("w-36")

        show_deposits = ui.switch("Deposits", value=True).props("color=green")

    # Guard to prevent date callbacks from resetting selector during programmatic updates
    _syncing = {"active": False}

    def set_dates_for_period(value: str) -> None:
        now = pd.Timestamp.now()
        if value == "All":
            d_start = _all_from
            d_end = _all_to
        elif value == "Current Year":
            d_start = f"{now.year}-01-01"
            d_end = now.strftime("%Y-%m-%d")
        elif value == "Custom":
            return  # leave dates as-is
        else:
            try:
                y = int(value)
                d_start = f"{y}-01-01"
                d_end = f"{y}-12-31"
            except ValueError:
                return
        _syncing["active"] = True
        date_start.value = d_start
        date_end.value = d_end
        _syncing["active"] = False

    def on_quick_date_change(e) -> None:
        set_dates_for_period(e.value)
        _deferred_rebuild()

    def on_date_input_change(e) -> None:
        if not _syncing["active"]:
            quick_date.value = "Custom"
        _deferred_rebuild()

    # --- Containers for dynamic rebuild ---
    stats_row = ui.row().classes("w-full gap-3 justify-center flex-wrap mt-4")
    open_trades_container = ui.column().classes("w-full")
    equity_row = ui.column().classes("w-full")
    charts_row = ui.row().classes("w-full gap-4 mt-4")
    symbol_table_container = ui.column().classes("w-full")

    def build_dashboard() -> None:
        show = show_deposits.value
        symbol = symbol_select.value
        d_from = str(date_start.value) if date_start.value else ""
        d_to = str(date_end.value) if date_end.value else ""

        # Apply filters
        trades = state.trades if show else _trading_only(state.trades)
        trades = _filter_trades_by_date(trades, d_from, d_to)
        if symbol and symbol != "All":
            trades = trades[trades["symbol"] == symbol]

        trading_trades = trades[trades["type"] != "balance"]
        stats = _compute_stats_from_trades(trades)
        stats["open_positions_value"] = (
            state.open_trades["floating_pnl"].sum()
            if not state.open_trades.empty and "floating_pnl" in state.open_trades.columns
            else 0
        )

        equity = _recompute_equity(trades)
        trading_equity = _trading_pnl_equity(trades)
        deposits_eq = _deposits_curve(trades)
        daily = _daily_pnl(trades)

        # Clear and rebuild
        stats_row.clear()
        open_trades_container.clear()
        equity_row.clear()
        charts_row.clear()
        symbol_table_container.clear()

        with stats_row:
            stats_cards(stats)

        # Open trades (only when showing all symbols, unfiltered)
        if symbol == "All" and not state.open_trades.empty:
            with open_trades_container:
                ui.markdown("### Open Positions").classes("mb-2 mt-4")
                open_trades_table(state.open_trades)

        with equity_row:
            ui.markdown("### Equity Curve").classes("mb-2 mt-4")
            if show:
                split_equity_chart(equity, trading_equity, deposits_eq, daily, stats)
            else:
                equity_chart(equity, deposits_eq, daily, stats)

        with charts_row:
            with ui.column().classes("flex-1"):
                ui.markdown("### Monthly P&L").classes("mb-2")
                monthly_chart(trading_trades)
            with ui.column().classes("flex-1"):
                ui.markdown("### Win / Loss").classes("mb-2")
                win_loss_chart(stats)

        with symbol_table_container:
            if symbol == "All":
                ui.markdown("### P&L by Symbol").classes("mb-2 mt-4")
                symbol_stats_table(trading_trades)

    # Wire filter callbacks
    symbol_select.on_value_change(lambda e: _deferred_rebuild())
    quick_date.on_value_change(on_quick_date_change)
    date_start.on_value_change(on_date_input_change)
    date_end.on_value_change(on_date_input_change)

    def on_deposit_toggle(e):
        _deferred_rebuild()

    show_deposits.on_value_change(on_deposit_toggle)
    build_dashboard()


@ui.refreshable
def trades_tab() -> None:
    """Trades tab: full trade list with filters."""
    ui.markdown("## Trades").classes("mb-4")

    if state.trades.empty:
        ui.label("No trades loaded. Import a report first.").classes("text-gray-500 mt-8")
        return

    # --- Filter row ---
    raw_symbols = state.trades["symbol"].dropna()
    unique_symbols = sorted(
        s for s in raw_symbols.unique()
        if s and s.strip() and s.lower() not in ("archived",) and not s.startswith("-")
    )
    with ui.row().classes("w-full gap-4 items-center flex-wrap mb-4"):
        symbol_select = ui.select(
            label="Symbol",
            options=["All"] + list(unique_symbols),
            value="All",
        ).props("dense").classes("w-40")
        show_deposits = ui.switch("Show deposits", value=True).props("color=green")

    grid_container = ui.column().classes("w-full")
    _displayed = {"trades": state.trades}  # mutable ref for export

    def build_table() -> None:
        grid_container.clear()
        symbol = symbol_select.value
        show = show_deposits.value
        trades = state.trades if show else state.trades[state.trades["type"] != "balance"]
        if symbol and symbol != "All":
            trades = trades[trades["symbol"] == symbol]
        _displayed["trades"] = trades
        with grid_container:
            trade_table(trades)

    def export_csv() -> None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = Path(__file__).resolve().parent.parent / "data" / f"trades_export_{ts}.csv"
        _displayed["trades"].to_csv(path, index=False)
        ui.notify(f"Exported {len(_displayed['trades'])} rows to {path.name}", type="positive")

    # Export button below the table
    export_container = ui.row().classes("w-full justify-end mt-4")

    symbol_select.on_value_change(lambda e: _rebuild())
    show_deposits.on_value_change(lambda e: _rebuild())

    def _rebuild() -> None:
        build_table()
        export_container.clear()
        with export_container:
            ui.button("Export CSV", on_click=export_csv, icon="download").props("outline")

    _rebuild()


@ui.refreshable
def settings_tab() -> None:
    """Settings tab: theme, data management."""
    ui.markdown("## Settings").classes("mb-4")

    with ui.card().classes("p-4"):
        ui.markdown("### Theme").classes("mb-2")

        def toggle_dark():
            ui.dark_mode().toggle()

        ui.button(
            "Toggle Dark Mode",
            on_click=toggle_dark,
        ).props("outline")

    with ui.card().classes("p-4 mt-4"):
        ui.markdown("### Data Management").classes("mb-2")
        ui.label(f"Database: {db.DB_PATH}").classes("text-gray-500 text-sm")
        ui.label(f"Trades stored: {len(state.trades)}").classes("text-gray-500 text-sm")

        def clear_data() -> None:
            db.DB_PATH.unlink(missing_ok=True)
            db.init_db()
            state.trades = pd.DataFrame()
            state.equity = pd.DataFrame()
            state.stats = {}
            state.account_id = None
            state.open_trades = pd.DataFrame()
            ui.notify("All data cleared.", type="warning")
            refresh_ui()

        ui.button("Clear all data", on_click=clear_data, color="red").props("outline")


@ui.refreshable
def account_switcher() -> None:
    """Header dropdown to pick the account all views show."""
    accounts = db.get_accounts()
    if not accounts:
        return
    options = {
        a["id"]: f"{a['broker'] or 'Unknown'} #{a['account_number']} ({a['currency']})"
        for a in accounts
    }
    if state.account_id not in options:
        state.account_id = accounts[0]["id"]
        refresh_data()
    ui.select(
        options, value=state.account_id, label="Account",
        on_change=lambda e: select_account(e.value),
    ).props("dense standout dark options-dense").classes("min-w-64 text-white")


def create_ui() -> None:
    """Build the full UI layout with tab navigation."""
    # Header
    with ui.header().classes("bg-[#1a1a2e] text-white"):
        with ui.row().classes("w-full items-center"):
            with ui.row().classes("items-baseline gap-2 flex-1"):
                ui.label("MetatraderViz").classes("text-xl font-bold")
                ui.label(f"v{__version__}").classes("text-sm text-gray-400")
                ui.label("Trade & Equity Log Viewer").classes("text-sm text-gray-400")
            account_switcher()

    # Tab navigation
    with ui.tabs().classes("w-full bg-[#16213e]") as tabs:
        dashboard_tab_btn = ui.tab("Dashboard").props("icon=dashboard")
        trades_tab_btn = ui.tab("Trades").props("icon=list")
        import_tab_btn = ui.tab("Import").props("icon=upload")
        settings_tab_btn = ui.tab("Settings").props("icon=settings")

    with ui.tab_panels(tabs, value=dashboard_tab_btn).classes("w-full p-4"):
        with ui.tab_panel(dashboard_tab_btn):
            dashboard_tab()
        with ui.tab_panel(trades_tab_btn):
            trades_tab()
        with ui.tab_panel(import_tab_btn):
            import_tab()
        with ui.tab_panel(settings_tab_btn):
            settings_tab()


def main() -> None:
    """Application entry point."""
    db.init_db()
    accounts = db.get_accounts()
    state.account_id = accounts[0]["id"] if accounts else None
    refresh_data()

    ui.dark_mode().set_value(state.dark_mode)
    create_ui()

    # Run on all interfaces for LAN access (e.g., from Raspberry Pi)
    host = os.environ.get("METATRADERVIZ_HOST", "127.0.0.1")
    port = int(os.environ.get("METATRADERVIZ_PORT", "8005"))

    try:
        ui.run(
            title=f"MetatraderViz v{__version__}",
            host=host,
            port=port,
            reload=False,
            show=True,
        )
    except KeyboardInterrupt:
        pass
