"""Reusable UI components for MetatraderViz."""

import pandas as pd
from nicegui import ui

from . import db
from .parsers.common import NON_TRADE_TYPES
from .charts import (
    equity_curve_options,
    monthly_pnl_options,
    split_equity_curve_options,
    win_loss_pie_options,
)


def stats_cards(stats: dict) -> None:
    """Render stats summary cards in a row."""
    with ui.row().classes("w-full gap-3 justify-center flex-wrap"):
        _stat_card("Net P&L", f"{stats.get('net_pnl', 0):,.2f}", "green" if stats.get("net_pnl", 0) >= 0 else "red")
        _stat_card("Balance", f"{stats.get('current_balance', 0):,.2f}", "blue")
        _stat_card("Deposits", f"{stats.get('net_deposits', 0):,.2f}", "green" if stats.get("net_deposits", 0) >= 0 else "yellow")
        _stat_card("Open P&L", f"{stats.get('open_positions_value', 0):,.2f}", "green" if stats.get("open_positions_value", 0) >= 0 else "red")
        _stat_card("Win Rate", f"{stats.get('win_rate', 0):.1f}%", "green" if stats.get("win_rate", 0) >= 50 else "orange")
        _stat_card("Profit Factor", f"{stats.get('profit_factor', 0):.2f}" if stats.get("profit_factor") else "∞", "green")
        _stat_card("Total Trades", str(stats.get("total_trades", 0)), "blue")
        _stat_card("Max Drawdown", f"{stats.get('max_drawdown', 0):,.2f}", "red")
        _stat_card("Avg Trade", f"{stats.get('avg_trade', 0):,.2f}", "green" if stats.get("avg_trade", 0) >= 0 else "red")


def _stat_card(label: str, value: str, color: str) -> None:
    with ui.card().classes("p-4 min-w-[150px] text-center"):
        ui.label(label).classes("text-sm text-gray-500 uppercase tracking-wide")
        ui.label(value).classes(f"text-2xl font-bold text-{color}-400 mt-1")


def trade_table(trades: pd.DataFrame) -> ui.aggrid:
    """Render trade table with AG Grid."""
    if trades.empty:
        ui.label("No trades yet. Import an MT4 report to get started.").classes("text-gray-500 mt-8")
        return None

    cols = [
        "ticket", "symbol", "type", "size", "open_time", "open_price",
        "close_time", "close_price", "sl", "tp", "commission", "swap", "profit",
    ]
    available = [c for c in cols if c in trades.columns]
    df = trades[available].copy()

    # Format for display
    for col in ("open_time", "close_time"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col]).dt.strftime("%Y-%m-%d %H:%M")

    for col in ("open_price", "close_price", "sl", "tp"):
        if col in df.columns:
            df[col] = df[col].apply(lambda x: f"{x:.5f}" if pd.notna(x) and x != 0 else "")

    # Keep numeric columns as floats for aggregation; JS valueFormatter handles display
    for col in ("commission", "swap", "profit"):
        if col in df.columns:
            df[col] = df[col].apply(lambda x: float(x) if pd.notna(x) and x != 0 else 0.0)

    column_defs = []
    for c in available:
        col_def = {"field": c, "headerName": c.replace("_", " ").title(), "sortable": True}
        if c == "profit":
            col_def["cellStyle"] = (
                "value > 0 ? {color: '#4caf50', fontWeight: 'bold'} : "
                "value < 0 ? {color: '#ef5350', fontWeight: 'bold'} : {}"
            )
            col_def["valueFormatter"] = (
                "value == null ? '' : value.toFixed(2)"
            )
        elif c == "commission":
            col_def["valueFormatter"] = (
                "value == null || value === 0 ? '' : value.toFixed(2)"
            )
        elif c == "swap":
            col_def["valueFormatter"] = (
                "value == null || value === 0 ? '' : value.toFixed(2)"
            )
        elif c in ("type", "symbol"):
            col_def["width"] = 80
        elif c == "size":
            col_def["width"] = 70
        elif c in ("open_time", "close_time"):
            col_def["width"] = 150
        column_defs.append(col_def)

    # Summary label above the grid
    total_profit = trades["profit"].sum() if "profit" in trades.columns and not trades.empty else 0
    color = "#4caf50" if total_profit >= 0 else "#ef5350"
    with ui.row().classes("w-full justify-end items-baseline gap-3 mb-2"):
        ui.label("Total Profit:").classes("text-sm text-gray-500")
        ui.label(f"{total_profit:,.2f}").classes("text-lg font-bold").style(f"color: {color}")

    grid = ui.aggrid(
        {
            "columnDefs": column_defs,
            "rowData": df.to_dict("records"),
            "defaultColDef": {"resizable": True, "sortable": True},
            "pagination": True,
            "paginationPageSize": 50,
        }
    ).classes("w-full h-[500px]")

    return grid


def profit_summary(total_profit: float) -> None:
    """Render a profit total label row below the trades table."""
    color = "#4caf50" if total_profit >= 0 else "#ef5350"
    with ui.row().classes("w-full justify-end items-baseline gap-3 mt-2"):
        ui.label("Total Profit:").classes("text-sm text-gray-500")
        ui.label(f"{total_profit:,.2f}").classes("text-lg font-bold").style(f"color: {color}")


def equity_chart(equity: pd.DataFrame, deposits: pd.DataFrame, daily: pd.DataFrame, stats: dict) -> None:
    """Render equity curve chart with daily P&L bars."""
    opts = equity_curve_options(equity, deposits, daily, stats)
    ui.echart(opts).classes("w-full h-[450px]")


def monthly_chart(trades: pd.DataFrame) -> None:
    """Render monthly P&L bar chart."""
    opts = monthly_pnl_options(trades)
    ui.echart(opts).classes("w-full h-[350px]")


def win_loss_chart(stats: dict) -> None:
    """Render win/loss pie chart."""
    opts = win_loss_pie_options(stats)
    ui.echart(opts).classes("w-full h-[300px]")


def split_equity_chart(equity: pd.DataFrame, trading_equity: pd.DataFrame, deposits: pd.DataFrame, daily: pd.DataFrame, stats: dict) -> None:
    """Render split equity curve: Balance vs Trading P&L vs Deposits with daily P&L bars."""
    opts = split_equity_curve_options(equity, trading_equity, deposits, daily, stats)
    ui.echart(opts).classes("w-full h-[450px]")


def symbol_stats_table(trades: pd.DataFrame) -> None:
    """Render P&L by Symbol summary table."""
    df = trades[~trades["type"].isin(NON_TRADE_TYPES)]
    if df.empty:
        ui.label("No trades to summarize.").classes("text-gray-500")
        return

    grouped = df.groupby("symbol").agg(
        trades=("profit", "count"),
        net_pnl=("profit", "sum"),
        avg_win=("profit", lambda x: x[x > 0].mean() if (x > 0).any() else 0),
        avg_loss=("profit", lambda x: x[x < 0].mean() if (x < 0).any() else 0),
        wins=("profit", lambda x: (x > 0).sum()),
        losses=("profit", lambda x: (x < 0).sum()),
    ).reset_index()

    grouped["net_pnl"] = grouped["net_pnl"].round(2)
    grouped["avg_win"] = grouped["avg_win"].round(2)
    grouped["avg_loss"] = grouped["avg_loss"].round(2)
    grouped["win_rate"] = (grouped["wins"] / grouped["trades"] * 100).round(1)
    grouped = grouped.sort_values("net_pnl", ascending=False)

    column_defs = [
        {"field": "symbol", "headerName": "Symbol", "sortable": True, "width": 100},
        {"field": "trades", "headerName": "Trades", "sortable": True, "width": 80},
        {"field": "net_pnl", "headerName": "Net P&L", "sortable": True, "width": 100,
         "cellStyle": "value > 0 ? {color: '#4caf50', fontWeight: 'bold'} : value < 0 ? {color: '#ef5350', fontWeight: 'bold'} : {}"},
        {"field": "win_rate", "headerName": "Win %", "sortable": True, "width": 80},
        {"field": "avg_win", "headerName": "Avg Win", "sortable": True, "width": 90},
        {"field": "avg_loss", "headerName": "Avg Loss", "sortable": True, "width": 90},
        {"field": "wins", "headerName": "Wins", "sortable": True, "width": 70},
        {"field": "losses", "headerName": "Losses", "sortable": True, "width": 70},
    ]

    ui.aggrid({
        "columnDefs": column_defs,
        "rowData": grouped.to_dict("records"),
        "defaultColDef": {"resizable": True, "sortable": True},
        "pagination": True,
        "paginationPageSize": 20,
    }).classes("w-full h-[250px]")


def open_trades_table(open_trades: pd.DataFrame) -> None:
    """Render open/active trades as AG Grid."""
    if open_trades.empty:
        ui.label("No open positions.").classes("text-gray-500")
        return

    cols = [
        "ticket", "symbol", "type", "size", "open_time", "open_price",
        "current_price", "sl", "tp", "floating_pnl",
    ]
    available = [c for c in cols if c in open_trades.columns]
    df = open_trades[available].copy()

    if "open_time" in df.columns:
        df["open_time"] = pd.to_datetime(df["open_time"]).dt.strftime("%Y-%m-%d %H:%M")

    for col in ("open_price", "current_price", "sl", "tp"):
        if col in df.columns:
            df[col] = df[col].apply(lambda x: f"{x:.5f}" if pd.notna(x) and x != 0 else "")

    for col in ("commission", "taxes", "swap", "floating_pnl"):
        if col in df.columns:
            df[col] = df[col].apply(lambda x: f"{x:.2f}" if pd.notna(x) and x != 0 else "")

    column_defs = []
    for c in available:
        col_def = {"field": c, "headerName": c.replace("_", " ").title(), "sortable": True}
        if c == "floating_pnl":
            col_def["cellStyle"] = (
                "value > 0 ? {color: '#4caf50', fontWeight: 'bold'} : "
                "value < 0 ? {color: '#ef5350', fontWeight: 'bold'} : {}"
            )
        elif c in ("type", "symbol"):
            col_def["width"] = 80
        elif c == "size":
            col_def["width"] = 70
        elif c == "open_time":
            col_def["width"] = 150
        column_defs.append(col_def)

    ui.aggrid(
        {
            "columnDefs": column_defs,
            "rowData": df.to_dict("records"),
            "defaultColDef": {"resizable": True, "sortable": True},
            "pagination": True,
            "paginationPageSize": 50,
        }
    ).classes("w-full h-[300px]")


def import_history_table() -> None:
    """Render import history table."""
    history = db.get_import_history()
    if history.empty:
        ui.label("No imports yet.").classes("text-gray-500")
        return

    cols = ["id", "broker", "account_number", "filename", "imported_at", "report_from", "report_to", "trade_count"]
    available = [c for c in cols if c in history.columns]
    df = history[available].copy()

    column_defs = [
        {"field": c, "headerName": c.replace("_", " ").title(), "sortable": True}
        for c in available
    ]

    ui.aggrid(
        {
            "columnDefs": column_defs,
            "rowData": df.to_dict("records"),
        }
    ).classes("w-full h-[200px] mt-4")
