"""Pestaña 1: Resumen ejecutivo."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ...analytics import insights as ins
from ...analytics import metrics as mt
from ...data.normalize import pretty
from .. import charts as ch
from .. import components as ui
from . import Ctx


def render(df: pd.DataFrame, ctx: Ctx) -> None:
    tot = mt.totals(df)
    m = mt.monthly(df)
    last = m.iloc[-1] if len(m) else None
    mot = mt.motive_ranking(df)
    agents = mt.agent_table(df, ctx.min_gestiones)

    c = st.columns(4)
    with c[0]:
        ui.kpi("Instalaciones gestionadas", ui.fmt_int(tot["gestionadas"]),
               f"Pendientes: {ui.fmt_int(tot['pendientes'])}", "grey")
    with c[1]:
        ui.kpi("Instalaciones realizadas", ui.fmt_int(tot["realizadas"]),
               (f"{last['mes']}: {ui.fmt_int(last['realizada'])} " + ui.delta_html(last["realizada_var_pct"], True))
               if last is not None else "", "grey")
    with c[2]:
        ui.kpi("Cancelaciones", ui.fmt_int(tot["canceladas"]),
               (f"{last['mes']}: {ui.fmt_int(last['cancelada'])} " + ui.delta_html(last["cancelada_var_pct"], False))
               if last is not None else "")
    with c[3]:
        if ctx.rate_ok:
            ui.kpi("% cancelación global", ui.fmt_pct(tot["tasa"]),
                   f"Sobre finalizadas: {ui.fmt_pct(tot['tasa_finalizadas'])}"
                   + (f" · Últ. mes {ui.delta_html(last['tasa_var_pp'], False, ' p.p.')}" if last is not None else ""))
        else:
            ui.kpi("% cancelación global", "No calculable", "El filtro de estado excluye parte de la población.")

    st.write("")
    c = st.columns(3)
    with c[0]:
        if not mot.empty:
            ui.kpi("Principal motivo de cancelación", pretty(mot.iloc[0]["motivo"]),
                   f"{ui.fmt_int(mot.iloc[0]['cancelaciones'])} · {ui.fmt_pct(mot.iloc[0]['pct_sobre_cancelaciones'])} del total",
                   small=True)
        else:
            ui.kpi("Principal motivo de cancelación", "—", "Sin cancelaciones", small=True)
    with c[1]:
        if not agents.empty and agents["cancelada"].sum() > 0:
            top = agents.sort_values(["cancelada", "tasa_cancelacion"], ascending=False).iloc[0]
            ui.kpi("Agente con más cancelaciones", top["agente"],
                   f"{ui.fmt_int(top['cancelada'])} de {ui.fmt_int(top['gestionada'])} gestionadas "
                   f"({ui.fmt_pct(top['tasa_cancelacion'])})", small=True)
        else:
            ui.kpi("Agente con más cancelaciones", "—", "", small=True)
    with c[2]:
        ok = agents[agents["muestra_suficiente"]]
        if ctx.rate_ok and not ok.empty:
            top = ok.sort_values(["tasa_cancelacion", "cancelada"], ascending=False).iloc[0]
            ui.kpi("Agente con mayor % cancelación", top["agente"],
                   f"{ui.fmt_pct(top['tasa_cancelacion'])} ({ui.fmt_int(top['cancelada'])}/{ui.fmt_int(top['gestionada'])}) · "
                   f"mín. {ctx.min_gestiones} gestiones", small=True)
        else:
            ui.kpi("Agente con mayor % cancelación", "—", f"Ningún agente con ≥ {ctx.min_gestiones} gestiones", small=True)

    st.write("")
    if m.empty:
        st.info("Sin datos para los filtros seleccionados.")
        return
    left, right = st.columns([3, 2])
    with left:
        st.plotly_chart(ch.monthly_bars(m, [("realizada", "Realizadas", ch.GREY), ("cancelada", "Cancelaciones", ch.RED),
                                            ("pendiente", "Pendientes", ch.AMBER)],
                                        "Evolución mensual: instalaciones realizadas vs cancelaciones"),
                        width="stretch")
    with right:
        if ctx.rate_ok:
            st.plotly_chart(ch.monthly_lines(m, [("tasa_cancelacion", "% cancelación", ch.RED)],
                                             "% de cancelación mensual (sobre gestionadas)", pct=True),
                            width="stretch")
        else:
            st.warning("La tasa de cancelación no se puede calcular con el filtro de estado actual.")

    st.markdown("#### Conclusiones ejecutivas")
    ui.insights(ins.conclusions(df, ctx.min_gestiones, ctx.rate_ok)[:8])

    tabla = m[["mes", "gestionada", "realizada", "cancelada", "pendiente", "tasa_cancelacion",
               "tasa_cancelacion_finalizadas", "gestionada_var_pct", "cancelada_var_pct"]].rename(columns={
        "mes": "Mes", "gestionada": "Gestionadas", "realizada": "Realizadas", "cancelada": "Cancelaciones",
        "pendiente": "Pendientes", "tasa_cancelacion": "% cancelación", "tasa_cancelacion_finalizadas": "% canc. s/ finalizadas",
        "gestionada_var_pct": "Var. % gestionadas", "cancelada_var_pct": "Var. % cancelaciones"})
    with st.expander("Tabla mensual"):
        ui.table(tabla, {c: ui.PCT for c in tabla.columns if "%" in c})
        ui.download(tabla, "resumen_mensual.xlsx", key="dl_resumen")
