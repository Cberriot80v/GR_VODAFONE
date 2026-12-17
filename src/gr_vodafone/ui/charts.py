"""Gráficos Plotly con la identidad visual del dashboard.

Regla: nunca doble eje. Cantidades y tasas van en gráficos separados.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from ..data.normalize import pretty
from .theme import AMBER, GREY, GREY_LIGHT, OTHER, RED

HOVER_INT = "%{y:,.0f}"


def _base(fig: go.Figure, height: int = 360, title: str | None = None) -> go.Figure:
    fig.update_layout(height=height, title=dict(text=title, font=dict(size=15), y=0.98, yanchor="top") if title else None,
                      separators=",.", hovermode="x unified", margin=dict(t=80 if title else 40))
    return fig


def monthly_bars(m: pd.DataFrame, series: list[tuple[str, str, str]], title: str | None = None,
                 height: int = 360) -> go.Figure:
    """Barras agrupadas por mes. series = [(columna, nombre, color)] — misma unidad (líneas)."""
    fig = go.Figure()
    labels = len(m) <= 6
    for col, name, color in series:
        fig.add_bar(x=m["mes_corto"], y=m[col], name=name, marker_color=color,
                    marker_line=dict(width=2, color="#FFFFFF"), hovertemplate=f"{name}: %{{y:,.0f}}<extra></extra>",
                    text=m[col] if labels else None, texttemplate="%{text:,.0f}" if labels else None,
                    textposition="outside", cliponaxis=False)
    fig.update_layout(barmode="group", bargroupgap=0.05)
    return _base(fig, height, title)


def monthly_lines(m: pd.DataFrame, series: list[tuple[str, str, str]], title: str | None = None,
                  height: int = 340, pct: bool = False) -> go.Figure:
    fig = go.Figure()
    for col, name, color in series:
        fmt = "%{y:.1f}%" if pct else "%{y:,.0f}"
        # Etiqueta solo en el último punto (y en todos si hay pocos meses)
        def _f(v):
            return (f"{v:.1f}%" if pct else f"{v:,.0f}").replace(".", ",") if v == v else ""
        txt = [_f(v) if (i == len(m) - 1 or len(m) <= 4) else "" for i, v in enumerate(m[col])]
        fig.add_scatter(x=m["mes_corto"], y=m[col], name=name, mode="lines+markers+text", line=dict(color=color, width=2),
                        marker=dict(size=8, color=color, line=dict(width=2, color="#FFFFFF")),
                        text=txt,
                        textposition="top center", textfont=dict(size=11, color="#25282B"),
                        hovertemplate=f"{name}: {fmt}<extra></extra>")
    if pct:
        fig.update_yaxes(ticksuffix="%", rangemode="tozero")
    if len(series) == 1:
        fig.update_layout(showlegend=False)
    return _base(fig, height, title)


def variation_bars(m: pd.DataFrame, col: str, title: str, good_when_up: bool, pct: bool = True) -> go.Figure:
    d = m.dropna(subset=[col])
    up_color, down_color = ("#008A17", RED) if good_when_up else (RED, "#008A17")
    colors = [up_color if v > 0 else down_color for v in d[col]]
    fmt = "%{y:+.1f}%" if pct else "%{y:+,.0f}"
    fig = go.Figure(go.Bar(x=d["mes_corto"], y=d[col], marker_color=colors, hovertemplate=fmt + "<extra></extra>",
                           text=d[col], texttemplate="%{text:+.1f}%" if pct else "%{text:+,.0f}",
                           textposition="outside", cliponaxis=False))
    fig.add_hline(y=0, line_color=GREY_LIGHT, line_width=1)
    if pct:
        fig.update_yaxes(ticksuffix="%")
    fig.update_layout(showlegend=False)
    return _base(fig, 300, title)


def hbar(df: pd.DataFrame, label_col: str, value_col: str, title: str | None = None, color: str = RED,
         pct_col: str | None = None, height: int | None = None, value_fmt: str = ",.0f") -> go.Figure:
    d = df.iloc[::-1]
    labels = d[label_col].map(lambda v: pretty(v) if isinstance(v, str) and v.isupper() and label_col == "motivo" else v)
    text = [f"{v:{value_fmt}}".replace(",", ".") + (f"  ({p:.1f}%)".replace(".", ",") if pct_col else "")
            for v, p in zip(d[value_col], d[pct_col] if pct_col else d[value_col])]
    fig = go.Figure(go.Bar(y=labels, x=d[value_col], orientation="h", marker_color=color, text=text,
                           textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: %{x:" + value_fmt + "}<extra></extra>"))
    fig.update_layout(showlegend=False, hovermode="closest", margin=dict(l=10, r=80, t=40, b=10))
    fig.update_xaxes(showgrid=True, gridcolor="#EEEEEE", showticklabels=False)
    return _base(fig, height or max(260, 34 * len(d) + 60), title)


def motive_share_stacked(mm: pd.DataFrame, periods_labels: list[str], colors: dict, title: str) -> go.Figure:
    """Distribución porcentual de motivos por mes (barras 100% apiladas)."""
    fig = go.Figure()
    for _, row in mm.iterrows():
        name = pretty(row["motivo"])
        fig.add_bar(x=periods_labels, y=[row[f"% {p}"] for p in periods_labels], name=name,
                    marker_color=colors.get(row["motivo"], OTHER), marker_line=dict(width=1.5, color="#FFFFFF"),
                    hovertemplate=f"{name}: %{{y:.1f}}%<extra></extra>")
    fig.update_layout(barmode="stack", legend=dict(orientation="v", x=1.02, y=1, yanchor="top"), hovermode="closest")
    fig.update_yaxes(ticksuffix="%", range=[0, 100])
    return _base(fig, 420, title)


def motive_evolution(mm: pd.DataFrame, periods_labels: list[str], colors: dict, title: str) -> go.Figure:
    fig = go.Figure()
    for _, row in mm.iterrows():
        name = pretty(row["motivo"])
        c = colors.get(row["motivo"], OTHER)
        fig.add_scatter(x=periods_labels, y=[row[p] for p in periods_labels], name=name, mode="lines+markers",
                        line=dict(color=c, width=2), marker=dict(size=8, color=c, line=dict(width=2, color="#FFFFFF")),
                        hovertemplate=f"{name}: %{{y:,.0f}}<extra></extra>")
    fig.update_layout(legend=dict(orientation="v", x=1.02, y=1, yanchor="top"))
    return _base(fig, 420, title)


def donut(df: pd.DataFrame, label_col: str, value_col: str, colors: dict, title: str) -> go.Figure:
    labels = [pretty(v) for v in df[label_col]]
    fig = go.Figure(go.Pie(labels=labels, values=df[value_col], hole=0.55, sort=False,
                           marker=dict(colors=[colors.get(v, OTHER) for v in df[label_col]],
                                       line=dict(color="#FFFFFF", width=2)),
                           textinfo="percent", texttemplate="%{percent:.1%}", hovertemplate="%{label}: %{value:,.0f} (%{percent})<extra></extra>"))
    fig.update_layout(legend=dict(orientation="v", x=1.02, y=1, yanchor="top"), hovermode="closest")
    return _base(fig, 380, title)


def scatter_agents(a: pd.DataFrame, media: float, title: str) -> go.Figure:
    ok = a[a["muestra_suficiente"]]
    low = a[~a["muestra_suficiente"]]
    fig = go.Figure()
    fig.add_scatter(x=low["gestionada"], y=low["tasa_cancelacion"], mode="markers", name="Muestra insuficiente",
                    marker=dict(size=8, color=GREY_LIGHT, line=dict(width=1, color="#FFFFFF")), text=low["agente"],
                    hovertemplate="%{text}<br>Gestionadas: %{x}<br>% canc.: %{y:.1f}%<extra></extra>")
    fig.add_scatter(x=ok["gestionada"], y=ok["tasa_cancelacion"], mode="markers", name="Agentes evaluables",
                    marker=dict(size=10, color=RED, line=dict(width=2, color="#FFFFFF")), text=ok["agente"],
                    hovertemplate="%{text}<br>Gestionadas: %{x}<br>% canc.: %{y:.1f}%<extra></extra>")
    fig.add_hline(y=media, line_dash="dash", line_color=GREY,
                  annotation_text=f"Media operación {media:.1f}%".replace(".", ","), annotation_position="top left")
    fig.update_xaxes(title="Líneas gestionadas", showgrid=True, gridcolor="#EEEEEE")
    fig.update_yaxes(title="% cancelación", ticksuffix="%")
    fig.update_layout(hovermode="closest")
    return _base(fig, 440, title)


def histogram_rates(a: pd.DataFrame, media: float, title: str) -> go.Figure:
    ok = a[a["muestra_suficiente"]]
    fig = go.Figure(go.Histogram(x=ok["tasa_cancelacion"], xbins=dict(size=5), marker_color=GREY,
                                 marker_line=dict(width=2, color="#FFFFFF"),
                                 hovertemplate="%{x}: %{y} agentes<extra></extra>"))
    fig.add_vline(x=media, line_dash="dash", line_color=RED,
                  annotation_text=f"Media {media:.1f}%".replace(".", ","), annotation_position="top right")
    fig.update_xaxes(ticksuffix="%", title="% cancelación del agente")
    fig.update_yaxes(title="Nº agentes")
    fig.update_layout(showlegend=False, hovermode="closest")
    return _base(fig, 340, title)


def pareto_agents(a: pd.DataFrame, title: str) -> go.Figure:
    d = a[a["cancelada"] > 0].sort_values("cancelada", ascending=False).reset_index(drop=True)
    cum = d["cancelada"].cumsum() / d["cancelada"].sum() * 100
    share_agents = (d.index + 1) / len(d) * 100
    fig = go.Figure(go.Scatter(x=share_agents, y=cum, mode="lines", line=dict(color=RED, width=2),
                               fill="tozeroy", fillcolor="rgba(230,0,0,0.08)",
                               hovertemplate="%{x:.0f}% de agentes → %{y:.1f}% de cancelaciones<extra></extra>"))
    fig.add_scatter(x=[0, 100], y=[0, 100], mode="lines", line=dict(color=GREY_LIGHT, dash="dot", width=1),
                    hoverinfo="skip", name="Reparto uniforme")
    fig.update_xaxes(ticksuffix="%", title="% de agentes (de más a menos cancelaciones)", range=[0, 100])
    fig.update_yaxes(ticksuffix="%", title="% acumulado de cancelaciones", range=[0, 101])
    fig.update_layout(showlegend=False, hovermode="closest")
    return _base(fig, 360, title)


__all__ = ["monthly_bars", "monthly_lines", "variation_bars", "hbar", "motive_share_stacked", "motive_evolution",
           "donut", "scatter_agents", "histogram_rates", "pareto_agents", "RED", "GREY", "GREY_LIGHT", "AMBER"]
