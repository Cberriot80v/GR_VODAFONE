"""Pestaña 4: Cancelaciones por mes."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ...analytics import metrics as mt
from .. import charts as ch
from .. import components as ui
from . import Ctx


def render(df: pd.DataFrame, ctx: Ctx) -> None:
    m = mt.monthly(df)
    if m.empty:
        st.info("Sin datos para los filtros seleccionados.")
        return
    if ctx.motive_filter:
        st.info("Filtro de motivo activo: solo cuentan las cancelaciones de los motivos elegidos; "
                "el denominador (gestionadas) no cambia.")
    last = m.iloc[-1]
    hi = m.loc[m["cancelada"].idxmax()]
    lo = m.loc[m["cancelada"].idxmin()]
    c = st.columns(4)
    with c[0]:
        ui.kpi("Cancelaciones en el periodo", ui.fmt_int(m["cancelada"].sum()), f"{len(m)} meses")
    with c[1]:
        ui.kpi(f"Cancelaciones {last['mes']}", ui.fmt_int(last["cancelada"]),
               "vs mes anterior " + ui.delta_html(last["cancelada_var_pct"], False))
    with c[2]:
        ui.kpi("Mes con mayor incidencia", hi["mes"], f"{ui.fmt_int(hi['cancelada'])} cancelaciones · "
               f"{ui.fmt_pct(hi['tasa_cancelacion'])}", small=True)
    with c[3]:
        ui.kpi("Mes con menor incidencia", lo["mes"], f"{ui.fmt_int(lo['cancelada'])} cancelaciones · "
               f"{ui.fmt_pct(lo['tasa_cancelacion'])}", "grey", small=True)
    if ctx.rate_ok:
        hr = m.loc[m["tasa_cancelacion"].idxmax()]
        st.caption(f"Mes con mayor % de cancelación: {hr['mes']} ({ui.fmt_pct(hr['tasa_cancelacion'])}). "
                   "Los meses más recientes aún tienen líneas abiertas que pueden terminar canceladas.")

    st.plotly_chart(ch.monthly_bars(m, [("gestionada", "Gestionadas", ch.GREY_LIGHT), ("realizada", "Realizadas", ch.GREY),
                                        ("cancelada", "Cancelaciones", ch.RED)],
                                    "Instalaciones y cancelaciones en un mismo gráfico (líneas por mes)", height=400),
                    width="stretch")
    left, right = st.columns(2)
    with left:
        if ctx.rate_ok:
            st.plotly_chart(ch.monthly_lines(m, [("tasa_cancelacion", "% s/ gestionadas", ch.RED),
                                                 ("tasa_cancelacion_finalizadas", "% s/ finalizadas", ch.GREY)],
                                             "Porcentaje de cancelación", pct=True), width="stretch")
        else:
            st.warning("Porcentaje no calculable con el filtro de estado actual.")
    with right:
        st.plotly_chart(ch.variation_bars(m, "cancelada_var_pct", "Variación % de cancelaciones vs mes anterior", False),
                        width="stretch")

    t = m[["mes", "gestionada", "realizada", "cancelada", "cancelada_var_abs", "cancelada_var_pct",
           "tasa_cancelacion", "tasa_var_pp", "tasa_cancelacion_finalizadas"]].rename(columns={
        "mes": "Mes", "gestionada": "Gestionadas", "realizada": "Realizadas", "cancelada": "Cancelaciones",
        "cancelada_var_abs": "Var. abs.", "cancelada_var_pct": "Var. %", "tasa_cancelacion": "% cancelación",
        "tasa_var_pp": "Var. tasa (p.p.)", "tasa_cancelacion_finalizadas": "% canc. s/ finalizadas"})
    ui.table(t, {"Var. %": ui.PCT, "% cancelación": ui.PCT, "% canc. s/ finalizadas": ui.PCT, "Var. tasa (p.p.)": ui.PP})
    st.markdown("#### Estado de recupero de las cancelaciones")
    rec = (df[df["cancelada"] == 1].groupby("estado_recupero", dropna=False).size().rename("cancelaciones")
           .reset_index().sort_values("cancelaciones", ascending=False))
    rec["estado_recupero"] = rec["estado_recupero"].fillna("SIN INFORMAR")
    rec["%"] = rec["cancelaciones"] / rec["cancelaciones"].sum() * 100
    ui.table(rec.rename(columns={"estado_recupero": "Estado de recupero", "cancelaciones": "Cancelaciones"}), {"%": ui.PCT})
    ui.download({"Cancelaciones por mes": t, "Recupero": rec}, "cancelaciones_por_mes.xlsx", key="dl_canc")
