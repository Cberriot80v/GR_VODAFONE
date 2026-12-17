"""Pestaña 3: Instalaciones por mes."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ...analytics import insights as ins
from ...analytics import metrics as mt
from .. import charts as ch
from .. import components as ui
from . import Ctx


def render(df: pd.DataFrame, ctx: Ctx) -> None:
    m = mt.monthly(df)
    if m.empty:
        st.info("Sin datos para los filtros seleccionados.")
        return
    st.markdown('<p class="section-note">Instalaciones <b>realizadas</b> = líneas CERRADAS. '
                'Instalaciones <b>gestionadas</b> = todas las líneas del mes (cerradas + canceladas + abiertas).</p>',
                unsafe_allow_html=True)
    last = m.iloc[-1]
    slope = ins.trend_slope(m, "realizada")
    c = st.columns(4)
    with c[0]:
        ui.kpi("Realizadas en el periodo", ui.fmt_int(m["realizada"].sum()), f"{len(m)} meses", "grey")
    with c[1]:
        ui.kpi(f"Realizadas {last['mes']}", ui.fmt_int(last["realizada"]),
               "vs mes anterior " + ui.delta_html(last["realizada_var_pct"], True), "grey")
    with c[2]:
        va = last["realizada_var_abs"]
        ui.kpi("Variación absoluta último mes", "n/d" if va != va else f"{int(va):+,}".replace(",", "."), "", "grey")
    with c[3]:
        if slope is None:
            ui.kpi("Tendencia", "n/d", "Se necesitan ≥ 3 meses", "grey", small=True)
        else:
            ui.kpi("Tendencia", "Crecimiento" if slope > 0 else "Disminución",
                   f"{ui.fmt_num(slope, 0)} realizadas/mes (regresión lineal)", "grey", small=True)

    left, right = st.columns([3, 2])
    with left:
        st.plotly_chart(ch.monthly_bars(m, [("gestionada", "Gestionadas", ch.GREY_LIGHT), ("realizada", "Realizadas", ch.GREY)],
                                        "Instalaciones gestionadas vs realizadas por mes"), width="stretch")
    with right:
        st.plotly_chart(ch.monthly_lines(m, [("realizada", "Realizadas", ch.GREY)], "Evolución de instalaciones realizadas"),
                        width="stretch")
    st.plotly_chart(ch.variation_bars(m, "realizada_var_pct", "Variación % de instalaciones realizadas vs mes anterior", True),
                    width="stretch")

    t = m[["mes", "gestionada", "realizada", "realizada_var_abs", "realizada_var_pct", "gestionada_var_abs",
           "gestionada_var_pct"]].copy()
    t["tendencia"] = t["realizada_var_abs"].map(lambda v: "—" if v != v else "▲ Sube" if v > 0 else "▼ Baja" if v < 0 else "■ Igual")
    t = t.rename(columns={"mes": "Mes", "gestionada": "Gestionadas", "realizada": "Realizadas",
                          "realizada_var_abs": "Var. abs. realizadas", "realizada_var_pct": "Var. % realizadas",
                          "gestionada_var_abs": "Var. abs. gestionadas", "gestionada_var_pct": "Var. % gestionadas",
                          "tendencia": "Tendencia"})
    ui.table(t, {"Var. % realizadas": ui.PCT, "Var. % gestionadas": ui.PCT})
    b = mt.breakdown(df, "linea_negocio").rename(columns={"linea_negocio": "Línea de negocio"})
    with st.expander("Desglose por línea de negocio y tipo de línea"):
        ui.table(b, {"tasa_cancelacion": ui.PCT})
        ui.table(mt.breakdown(df, "tipo_linea").rename(columns={"tipo_linea": "Tipo de línea"}), {"tasa_cancelacion": ui.PCT})
    ui.download({"Instalaciones por mes": t, "Por línea de negocio": b}, "instalaciones_por_mes.xlsx", key="dl_inst")
