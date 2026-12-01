"""ECharts configurations for equity curve and statistics charts."""

import pandas as pd


def equity_curve_options(
    equity: pd.DataFrame, deposits: pd.DataFrame, daily: pd.DataFrame, stats: dict
) -> dict:
    """ECharts options for equity/balance curve with daily P&L bars below."""
    if equity.empty:
        return _empty_chart("No equity data")

    timestamps = equity["timestamp"].dt.strftime("%Y-%m-%d %H:%M").tolist()
    balances = equity["balance"].round(2).tolist()
    equities = equity["equity"].round(2).tolist()
    dep_vals = deposits["deposits"].round(2).tolist() if not deposits.empty else []

    # Daily P&L bars
    daily_dates, daily_pnl_vals = [], []
    if not daily.empty:
        daily_dates = daily["date"].dt.strftime("%Y-%m-%d").tolist()
        daily_pnl_vals = daily["pnl"].round(2).tolist()
        daily_colors = ["#4caf50" if v >= 0 else "#ef5350" for v in daily_pnl_vals]

    series = [
        {
            "name": "Balance",
            "type": "line",
            "xAxisIndex": 0,
            "yAxisIndex": 0,
            "data": balances,
            "smooth": False,
            "showSymbol": False,
            "lineStyle": {"color": "#4caf50", "width": 1.5},
            "areaStyle": {
                "color": {
                    "type": "linear",
                    "x": 0, "y": 0, "x2": 0, "y2": 1,
                    "colorStops": [
                        {"offset": 0, "color": "rgba(76,175,80,0.15)"},
                        {"offset": 1, "color": "rgba(76,175,80,0.01)"},
                    ],
                }
            },
        },
        {
            "name": "Equity",
            "type": "line",
            "xAxisIndex": 0,
            "yAxisIndex": 0,
            "data": equities,
            "smooth": False,
            "showSymbol": False,
            "lineStyle": {"color": "#42a5f5", "width": 1.5},
        },
    ]

    if dep_vals and len(dep_vals) == len(timestamps):
        series.insert(1, {
            "name": "Deposits",
            "type": "line",
            "xAxisIndex": 0,
            "yAxisIndex": 0,
            "data": dep_vals,
            "smooth": False,
            "showSymbol": False,
            "lineStyle": {"color": "#ce93d8", "width": 1.5, "type": "dashed"},
        })

    if daily_pnl_vals:
        series.append({
            "name": "Daily P&L",
            "type": "bar",
            "xAxisIndex": 1,
            "yAxisIndex": 1,
            "data": [
                {"value": v, "itemStyle": {"color": c}}
                for v, c in zip(daily_pnl_vals, daily_colors)
            ],
        })

    legend_data = [s["name"] for s in series]

    return {
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {"type": "cross"},
        },
        "legend": {
            "data": legend_data,
            "top": 0,
            "textStyle": {"color": "#999"},
        },
        "grid": [
            {"left": "8%", "right": "8%", "top": "12%", "height": "52%"},
            {"left": "8%", "right": "8%", "top": "70%", "height": "22%"},
        ],
        "xAxis": [
            {
                "type": "category",
                "data": timestamps,
                "axisLabel": {"show": False},
                "axisTick": {"show": False},
                "gridIndex": 0,
            },
            {
                "type": "category",
                "data": daily_dates,
                "axisLabel": {
                    "show": True,
                    "rotate": 0,
                    "color": "#999",
                    "fontSize": 10,
                },
                "gridIndex": 1,
            },
        ],
        "yAxis": [
            {
                "type": "value",
                "gridIndex": 0,
                "axisLabel": {"formatter": "{value}", "color": "#999"},
                "splitLine": {"lineStyle": {"color": "#333"}},
            },
            {
                "type": "value",
                "gridIndex": 1,
                "axisLabel": {"color": "#999"},
                "splitLine": {"lineStyle": {"color": "#333"}},
            },
        ],
        "series": series,
    }


def monthly_pnl_options(trades: pd.DataFrame) -> dict:
    """ECharts options for monthly P&L bar chart."""
    if trades.empty:
        return _empty_chart("No trade data")

    df = trades.copy()
    time_col = "close_time" if "close_time" in df.columns else "open_time"
    df[time_col] = pd.to_datetime(df[time_col])
    df = df[df[time_col].notna()]

    if df.empty:
        return _empty_chart("No dated trades")

    df["month"] = df[time_col].dt.to_period("M")
    monthly = df.groupby("month")["profit"].sum().reset_index()
    monthly["profit"] = monthly["profit"].round(2)

    months = monthly["month"].astype(str).tolist()
    profits = monthly["profit"].tolist()
    colors = ["#4caf50" if p >= 0 else "#ef5350" for p in profits]

    return {
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {"type": "shadow"},
            "formatter": "{b}<br/>P&L: {c}",
        },
        "grid": {"left": "8%", "right": "5%", "top": "8%", "bottom": "8%"},
        "xAxis": {
            "type": "category",
            "data": months,
            "axisLabel": {"rotate": 45, "color": "#999", "fontSize": 10},
        },
        "yAxis": {
            "type": "value",
            "axisLabel": {"color": "#999"},
            "splitLine": {"lineStyle": {"color": "#333"}},
        },
        "series": [
            {
                "name": "Monthly P&L",
                "type": "bar",
                "data": [
                    {"value": p, "itemStyle": {"color": c}}
                    for p, c in zip(profits, colors)
                ],
            }
        ],
    }


def win_loss_pie_options(stats: dict) -> dict:
    """ECharts options for win/loss pie chart."""
    wins = stats.get("wins", 0)
    losses = stats.get("losses", 0)
    breakeven = stats.get("total_trades", 0) - wins - losses

    data = []
    if wins > 0:
        data.append({"value": wins, "name": "Wins", "itemStyle": {"color": "#4caf50"}})
    if losses > 0:
        data.append({"value": losses, "name": "Losses", "itemStyle": {"color": "#ef5350"}})
    if breakeven > 0:
        data.append({"value": breakeven, "name": "B/E", "itemStyle": {"color": "#ff9800"}})

    if not data:
        return _empty_chart("No trades")

    return {
        "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
        "legend": {"bottom": 0, "textStyle": {"color": "#999"}},
        "series": [
            {
                "type": "pie",
                "radius": ["45%", "75%"],
                "center": ["50%", "45%"],
                "label": {"show": False},
                "emphasis": {
                    "label": {"show": True, "fontSize": 16, "fontWeight": "bold"}
                },
                "data": data,
            }
        ],
    }


def split_equity_curve_options(
    equity: pd.DataFrame, trading_only: pd.DataFrame, deposits: pd.DataFrame, daily: pd.DataFrame, stats: dict
) -> dict:
    """ECharts options for split equity: Balance vs Trading P&L vs Deposits + daily P&L bars."""
    if equity.empty:
        return _empty_chart("No equity data")

    timestamps = equity["timestamp"].dt.strftime("%Y-%m-%d %H:%M").tolist()
    balances = equity["balance"].round(2).tolist()
    trading_balances = trading_only["balance"].round(2).tolist() if not trading_only.empty else balances
    dep_vals = deposits["deposits"].round(2).tolist() if not deposits.empty else []

    # Daily P&L bars
    daily_dates, daily_pnl_vals = [], []
    if not daily.empty:
        daily_dates = daily["date"].dt.strftime("%Y-%m-%d").tolist()
        daily_pnl_vals = daily["pnl"].round(2).tolist()
        daily_colors = ["#4caf50" if v >= 0 else "#ef5350" for v in daily_pnl_vals]

    series = [
        {
            "name": "Balance (incl. deposits)",
            "type": "line",
            "xAxisIndex": 0,
            "yAxisIndex": 0,
            "data": balances,
            "smooth": False,
            "showSymbol": False,
            "lineStyle": {"color": "#4caf50", "width": 1.5},
            "areaStyle": {
                "color": {
                    "type": "linear",
                    "x": 0, "y": 0, "x2": 0, "y2": 1,
                    "colorStops": [
                        {"offset": 0, "color": "rgba(76,175,80,0.12)"},
                        {"offset": 1, "color": "rgba(76,175,80,0.01)"},
                    ],
                }
            },
        },
        {
            "name": "Trading P&L",
            "type": "line",
            "xAxisIndex": 0,
            "yAxisIndex": 0,
            "data": trading_balances,
            "smooth": False,
            "showSymbol": False,
            "lineStyle": {"color": "#ff9800", "width": 1.5},
        },
    ]

    if dep_vals and len(dep_vals) == len(timestamps):
        series.insert(2, {
            "name": "Deposits",
            "type": "line",
            "xAxisIndex": 0,
            "yAxisIndex": 0,
            "data": dep_vals,
            "smooth": False,
            "showSymbol": False,
            "lineStyle": {"color": "#ce93d8", "width": 1.5, "type": "dashed"},
        })

    if daily_pnl_vals:
        series.append({
            "name": "Daily P&L",
            "type": "bar",
            "xAxisIndex": 1,
            "yAxisIndex": 1,
            "data": [
                {"value": v, "itemStyle": {"color": c}}
                for v, c in zip(daily_pnl_vals, daily_colors)
            ],
        })

    legend_data = [s["name"] for s in series]

    return {
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {"type": "cross"},
        },
        "legend": {
            "data": legend_data,
            "top": 0,
            "textStyle": {"color": "#999"},
        },
        "grid": [
            {"left": "8%", "right": "8%", "top": "12%", "height": "52%"},
            {"left": "8%", "right": "8%", "top": "70%", "height": "22%"},
        ],
        "xAxis": [
            {
                "type": "category",
                "data": timestamps,
                "axisLabel": {"show": False},
                "axisTick": {"show": False},
                "gridIndex": 0,
            },
            {
                "type": "category",
                "data": daily_dates,
                "axisLabel": {
                    "show": True,
                    "rotate": 0,
                    "color": "#999",
                    "fontSize": 10,
                },
                "gridIndex": 1,
            },
        ],
        "yAxis": [
            {
                "type": "value",
                "gridIndex": 0,
                "axisLabel": {"formatter": "{value}", "color": "#999"},
                "splitLine": {"lineStyle": {"color": "#333"}},
            },
            {
                "type": "value",
                "gridIndex": 1,
                "axisLabel": {"color": "#999"},
                "splitLine": {"lineStyle": {"color": "#333"}},
            },
        ],
        "series": series,
    }


def _calc_drawdown_pct(balances: list[float]) -> list[float]:
    """Calculate drawdown percentage series from balance values."""
    if not balances:
        return []
    peak = balances[0]
    dd_pcts = []
    for b in balances:
        if b > peak:
            peak = b
        dd = (peak - b) / peak * 100 if peak > 0 else 0
        dd_pcts.append(round(dd, 2))
    return dd_pcts


def _empty_chart(message: str) -> dict:
    return {
        "title": {
            "text": message,
            "left": "center",
            "top": "center",
            "textStyle": {"color": "#666", "fontSize": 16},
        }
    }
