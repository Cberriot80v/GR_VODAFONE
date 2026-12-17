"""Componentes reutilizables de interfaz."""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from ..analytics.insights import fmt_int, fmt_num, fmt_pct
from ..data.normalize import pretty
from ..export.excel import to_excel_bytes
from .theme import CATEGORICAL, OTHER


def header(subtitle: str) -> None:
    st.markdown(
        f"""<div class="vf-header"><div class="vf-logo">V</div><div>
        <h1>Control y Análisis de Cancelaciones · GR_VODAFONE</h1><p>{html.escape(subtitle)}</p></div></div>""",
        unsafe_allow_html=True,
    )


def delta_html(value: float | None, good_when_up: bool, unit: str = "%") -> str:
    if value is None or value != value:
        return '<span class="delta-neutral">sin comparativa</span>'
    if abs(value) < 1e-9:
        return f'<span class="delta-neutral">■ 0{unit}</span>'
    up = value > 0
    cls = "delta-good" if up == good_when_up else "delta-bad"
    arrow = "▲" if up else "▼"
    return f'<span class="{cls}">{arrow} {fmt_num(value)}{unit}</span>'


def kpi(label: str, value: str, sub: str = "", variant: str = "", small: bool = False) -> None:
    st.markdown(
        f"""<div class="kpi {variant}"><div class="lbl">{html.escape(label)}</div>
        <div class="val{' small' if small else ''}">{html.escape(value)}</div><div class="sub">{sub}</div></div>""",
        unsafe_allow_html=True,
    )


def insights(items: list[tuple[str, str]]) -> None:
    icons = {"alerta": "⚠️", "positivo": "✅", "info": "ℹ️"}
    for level, text in items:
        st.markdown(f'<div class="insight {level}">{icons.get(level, "")} {html.escape(text)}</div>',
                    unsafe_allow_html=True)


def motive_colors(motivos_ordenados: list[str]) -> dict[str, str]:
    """Color fijo por motivo según su orden global (no cambia al filtrar)."""
    colors = {m: CATEGORICAL[i] if i < len(CATEGORICAL) else OTHER for i, m in enumerate(motivos_ordenados)}
    colors["OTROS"] = OTHER
    return {**colors, **{pretty(k): v for k, v in colors.items()}}


def download(df_or_sheets, filename: str, label: str = "⬇️ Exportar a Excel", key: str | None = None) -> None:
    sheets = df_or_sheets if isinstance(df_or_sheets, dict) else {"Datos": df_or_sheets}
    st.download_button(label, data=to_excel_bytes(sheets), file_name=filename, key=key,
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


PCT = st.column_config.NumberColumn(format="%.1f%%")
PP = st.column_config.NumberColumn(format="%+.1f p.p.")
INT = st.column_config.NumberColumn(format="%d")


def table(df: pd.DataFrame, config: dict | None = None, height: int | None = None) -> None:
    st.dataframe(df, hide_index=True, width="stretch", column_config=config or {},
                 height=height or "auto")


__all__ = ["header", "kpi", "delta_html", "insights", "motive_colors", "download", "table",
           "PCT", "PP", "INT", "fmt_int", "fmt_pct", "fmt_num"]
