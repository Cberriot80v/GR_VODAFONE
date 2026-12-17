"""Pestaña 5: Ranking de agentes."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ...analytics import metrics as mt
from .. import components as ui
from . import Ctx

COLS = {
    "posicion": "Posición", "agente": "Agente", "gestionada": "Instalaciones gestionadas",
    "realizada": "Realizadas", "cancelada": "Cancelaciones", "tasa_cancelacion": "% cancelación",
    "dif_vs_media_pp": "Dif. vs media (p.p.)", "canc_mes_anterior": "Canc. mes anterior",
    "canc_ultimo_mes": "Canc. último mes", "var_mensual_canc": "Var. mensual canc.",
    "muestra_suficiente": "Muestra suficiente",
}


def _fmt(r: pd.DataFrame) -> pd.DataFrame:
    cols = [c for c in COLS if c in r.columns]
    return r[cols].rename(columns=COLS)


CFG = {"% cancelación": ui.PCT, "Dif. vs media (p.p.)": ui.PP,
       "Var. mensual canc.": st.column_config.NumberColumn(format="%+d")}


def render(df: pd.DataFrame, ctx: Ctx) -> None:
    agents = mt.agent_table(df, ctx.min_gestiones)
    if agents.empty:
        st.info("Sin datos para los filtros seleccionados.")
        return
    tot = mt.totals(df)
    periods = sorted(df["periodo"].unique())
    st.markdown(
        f'<p class="section-note">% cancelación = cancelaciones del agente / instalaciones gestionadas por el agente × 100. '
        f'Media de la operación: <b>{ui.fmt_pct(tot["tasa"])}</b>. El ranking por porcentaje solo incluye agentes con al menos '
        f'<b>{ctx.min_gestiones}</b> gestiones (configurable con MIN_GESTIONES_AGENTE). '
        f'La variación mensual compara el último mes del filtro con el anterior.</p>', unsafe_allow_html=True)
    if len(periods) < 2:
        st.caption("Selecciona al menos 2 meses para ver la variación mensual.")

    c = st.columns(3)
    with c[0]:
        ui.kpi("Agentes con actividad", ui.fmt_int(len(agents)), "", "grey")
    with c[1]:
        ui.kpi("Agentes evaluables (muestra suficiente)", ui.fmt_int(agents["muestra_suficiente"].sum()), "", "grey")
    with c[2]:
        ui.kpi("Agentes sobre la media", ui.fmt_int(((agents["dif_vs_media_pp"] > 0) & agents["muestra_suficiente"]).sum()),
               "solo evaluables")

    t1, t2, t3 = st.tabs(["🔢 Ranking 1 · Mayor número de cancelaciones", "📊 Ranking 2 · Mayor % de cancelación",
                          "⚠️ Muestra insuficiente"])
    r1 = _fmt(mt.ranking_by_count(agents))
    with t1:
        st.caption("No compares solo por cantidad: revisa también el volumen gestionado y el % de cancelación.")
        ui.table(r1, CFG, height=520)
    with t2:
        if not ctx.rate_ok:
            st.warning("El % no se puede calcular con el filtro de estado actual.")
            r2 = pd.DataFrame()
        else:
            r2 = _fmt(mt.ranking_by_rate(agents))
            ui.table(r2, CFG, height=520)
    with t3:
        low = _fmt(agents[~agents["muestra_suficiente"]].sort_values("gestionada", ascending=False))
        st.caption(f"Agentes con menos de {ctx.min_gestiones} gestiones: su porcentaje no es estadísticamente comparable.")
        ui.table(low, CFG, height=420)
    ui.download({"Ranking por cantidad": r1, "Ranking por porcentaje": r2 if ctx.rate_ok else pd.DataFrame(),
                 "Muestra insuficiente": low}, "ranking_agentes.xlsx", key="dl_agentes")
