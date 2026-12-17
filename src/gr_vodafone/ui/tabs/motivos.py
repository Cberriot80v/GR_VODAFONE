"""Pestaña 2: Análisis de motivos de cancelación (últimos 3 meses disponibles)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ...analytics import metrics as mt
from ...data.normalize import month_label, pretty
from .. import charts as ch
from .. import components as ui
from . import Ctx


def render(df: pd.DataFrame, ctx: Ctx) -> None:
    last3 = mt.last_n_periods(df, 3)
    if not last3:
        st.info("Sin datos para los filtros seleccionados.")
        return
    d = df[df["periodo"].isin(last3)]
    labels = [month_label(p) for p in last3]
    st.markdown(f'<p class="section-note">Periodo analizado (3 últimos meses con datos): <b>{" · ".join(labels)}</b>. '
                f'Porcentajes calculados sobre el total de cancelaciones del periodo.</p>', unsafe_allow_html=True)

    rank = mt.motive_ranking(d)
    if rank.empty:
        st.info("No hay cancelaciones en el periodo con los filtros actuales.")
        return
    mm = mt.motive_by_month(d, last3)

    c = st.columns(4)
    with c[0]:
        ui.kpi("Cancelaciones (3 meses)", ui.fmt_int(rank["cancelaciones"].sum()))
    with c[1]:
        ui.kpi("Motivo principal", pretty(rank.iloc[0]["motivo"]), ui.fmt_pct(rank.iloc[0]["pct_sobre_cancelaciones"]), small=True)
    if "Var. peso (p.p.) 1º→último" in mm:
        up = mm.sort_values("Var. peso (p.p.) 1º→último", ascending=False).iloc[0]
        dn = mm.sort_values("Var. peso (p.p.) 1º→último").iloc[0]
        with c[2]:
            ui.kpi("Motivo que más aumenta", pretty(up["motivo"]),
                   ui.delta_html(up["Var. peso (p.p.) 1º→último"], False, " p.p. de peso"), small=True)
        with c[3]:
            ui.kpi("Motivo que más disminuye", pretty(dn["motivo"]),
                   ui.delta_html(dn["Var. peso (p.p.) 1º→último"], False, " p.p. de peso"), small=True, variant="grey")

    left, right = st.columns([3, 2])
    with left:
        st.plotly_chart(ch.hbar(rank, "motivo", "cancelaciones", "Ranking de motivos (mayor a menor)",
                                pct_col="pct_sobre_cancelaciones"), width="stretch")
    with right:
        st.plotly_chart(ch.donut(rank, "motivo", "cancelaciones", ctx.motive_colors, "Distribución porcentual"),
                        width="stretch")
    left, right = st.columns(2)
    with left:
        st.plotly_chart(ch.motive_evolution(mm, labels, ctx.motive_colors, "Evolución mensual por motivo (cantidad)"),
                        width="stretch")
    with right:
        st.plotly_chart(ch.motive_share_stacked(mm, labels, ctx.motive_colors, "Peso de cada motivo por mes (%)"),
                        width="stretch")

    st.markdown("#### Tabla comparativa mensual")
    show = mm.copy()
    show["motivo"] = show["motivo"].map(pretty)
    show = show.rename(columns={"motivo": "Motivo"})
    cfg = {c: ui.PCT for c in show.columns if c.startswith("% ") or c == "Var. último mes (%)"}
    cfg["Var. peso (p.p.) 1º→último"] = ui.PP
    ui.table(show, cfg)

    st.markdown("#### Submotivos más frecuentes")
    sub = (d[d["cancelada"] == 1].groupby(["motivo", "submotivo"]).size().rename("cancelaciones")
           .reset_index().sort_values("cancelaciones", ascending=False))
    sub["% sobre cancelaciones"] = sub["cancelaciones"] / sub["cancelaciones"].sum() * 100
    sub["motivo"] = sub["motivo"].map(pretty)
    ui.table(sub.head(25).rename(columns={"motivo": "Motivo", "submotivo": "Submotivo", "cancelaciones": "Cancelaciones"}),
             {"% sobre cancelaciones": ui.PCT}, height=380)
    r = rank.copy()
    r["motivo"] = r["motivo"].map(pretty)
    ui.download({"Ranking motivos": r, "Comparativa mensual": show, "Submotivos": sub},
                "motivos_cancelacion_3_meses.xlsx", key="dl_motivos")
