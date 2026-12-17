"""Pestaña 6: Análisis cuantitativo."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ...analytics import insights as ins
from ...analytics import metrics as mt
from .. import charts as ch
from .. import components as ui
from . import Ctx


def render(df: pd.DataFrame, ctx: Ctx) -> None:
    if df.empty:
        st.info("Sin datos para los filtros seleccionados.")
        return
    tot = mt.totals(df)
    m = mt.monthly(df)
    agents = mt.agent_table(df, ctx.min_gestiones)
    conc = ins.concentration(df)
    ok = agents[agents["muestra_suficiente"]]

    st.markdown("#### Conclusiones automáticas")
    ui.insights(ins.conclusions(df, ctx.min_gestiones, ctx.rate_ok))

    st.markdown("#### Estadística descriptiva de la tasa por agente (agentes evaluables)")
    c = st.columns(5)
    desc = ok["tasa_cancelacion"].describe() if not ok.empty else pd.Series(dtype=float)
    vals = [("Media agentes", desc.get("mean")), ("Mediana", desc.get("50%")), ("Desv. típica", desc.get("std")),
            ("P25", desc.get("25%")), ("P75", desc.get("75%"))]
    for col, (lbl, v) in zip(c, vals):
        with col:
            ui.kpi(lbl, ui.fmt_pct(v) if lbl != "Desv. típica" else (ui.fmt_num(v, 1, False) + " p.p." if v == v and v is not None else "n/d"),
                   "", "grey")
    st.write("")
    c = st.columns(3)
    with c[0]:
        ui.kpi("Concentración agentes", ui.fmt_pct(conc.get("top20_agentes_pct")),
               f"de las cancelaciones en el 20% de agentes ({conc.get('top20_agentes_n', 0)})")
    with c[1]:
        ui.kpi("Motivos que explican el 80%", f"{conc.get('motivos_80', 0)} de {conc.get('motivos_total', 0)}", "Pareto")
    with c[2]:
        h = conc.get("hhi_motivos")
        nivel = "n/d" if h is None else "alta" if h > 2500 else "moderada" if h > 1500 else "baja"
        ui.kpi("Índice HHI de motivos", "n/d" if h is None else f"{h:,.0f}".replace(",", "."), f"Concentración {nivel}", "grey")

    if ctx.rate_ok:
        left, right = st.columns(2)
        with left:
            st.plotly_chart(ch.scatter_agents(agents, tot["tasa"], "Rendimiento de agentes: volumen vs % cancelación"),
                            width="stretch")
        with right:
            st.plotly_chart(ch.histogram_rates(agents, tot["tasa"], "Distribución de la tasa de cancelación por agente"),
                            width="stretch")
    left, right = st.columns(2)
    with left:
        st.plotly_chart(ch.pareto_agents(agents, "Curva de concentración de cancelaciones por agente"),
                        width="stretch")
    with right:
        if ctx.rate_ok and len(m) >= 2:
            st.plotly_chart(ch.monthly_lines(m, [("tasa_cancelacion", "% cancelación", ch.RED)],
                                             "Tendencia mensual de la tasa", pct=True), width="stretch")

    st.markdown("#### Valores atípicos (agentes con desviación significativa)")
    st.caption("Criterios: z binomial |z| > 2 respecto a la tasa media de la operación, o fuera de "
               "Q1 − 1,5·RIC / Q3 + 1,5·RIC. Solo agentes con muestra suficiente.")
    out = ins.outliers(agents) if ctx.rate_ok else pd.DataFrame()
    if out.empty:
        st.info("No se detectan agentes atípicos con los filtros actuales.")
        out_t = pd.DataFrame()
    else:
        out_t = out[["agente", "gestionada", "cancelada", "tasa_cancelacion", "dif_vs_media_pp", "z_score", "tipo"]].rename(
            columns={"agente": "Agente", "gestionada": "Gestionadas", "cancelada": "Cancelaciones",
                     "tasa_cancelacion": "% cancelación", "dif_vs_media_pp": "Dif. vs media (p.p.)", "z_score": "z",
                     "tipo": "Situación"})
        ui.table(out_t, {"% cancelación": ui.PCT, "Dif. vs media (p.p.)": ui.PP,
                         "z": st.column_config.NumberColumn(format="%.2f")}, height=380)

    st.markdown("#### Correlaciones descriptivas")
    corr = ins.correlations(df, agents)
    if corr:
        ct = pd.DataFrame(corr)
        ui.table(ct.rename(columns={"variables": "Variables", "n": "n", "spearman": "Spearman ρ", "detalle": "Detalle"}),
                 {"Spearman ρ": st.column_config.NumberColumn(format="%.2f")})
    else:
        st.info("No hay datos suficientes para calcular correlaciones.")

    st.markdown("#### Comparativa por segmento")
    seg_cols = st.columns(3)
    for col, (by, lbl) in zip(seg_cols, [("linea_negocio", "Línea de negocio"), ("tipo_linea", "Tipo de línea"),
                                          ("coordinador", "Coordinador")]):
        with col:
            b = mt.breakdown(df, by).rename(columns={by: lbl})
            ui.table(b[[lbl, "gestionada", "cancelada", "tasa_cancelacion"]].head(15),
                     {"tasa_cancelacion": ui.PCT})
    ui.download({"Atipicos": out_t, "Correlaciones": pd.DataFrame(corr), "Agentes": agents,
                 "Conclusiones": pd.DataFrame(ins.conclusions(df, ctx.min_gestiones, ctx.rate_ok), columns=["nivel", "conclusion"])},
                "analisis_cuantitativo.xlsx", key="dl_cuant")
