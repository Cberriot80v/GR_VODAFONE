"""Pestaña: lo que el bot ha aprendido (skills, reglas y conectores) aplicado a los filtros actuales."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ...extensions import manager as ext
from .. import components as ui
from . import Ctx


def render(df: pd.DataFrame, ctx: Ctx) -> None:
    st.markdown('<p class="section-note">Añade análisis nuevos en <code>extensiones/skills</code>, reglas sin programar '
                'en <code>extensiones/reglas.toml</code> y conectores en <code>extensiones/conectores</code>. '
                'Se aplican aquí y en el informe GTR del bot.</p>', unsafe_allow_html=True)
    rules = ext.load_rules()
    if rules.get("_error"):
        st.error(f"reglas.toml tiene un error: {rules['_error']}")
    reglas = ext.evaluate_alerts(rules, df)
    skills = ext.run_skills(ext.Contexto(datos=df, mes_actual=df["periodo"].max(), config=rules.get("config", {})))
    concl = reglas.conclusiones + skills.conclusiones
    if concl:
        ui.insights(concl)
    for e in reglas.errores + skills.errores:
        st.error(e)
    for name, table in {**reglas.tablas, **skills.tablas}.items():
        st.markdown(f"#### {name}")
        cfg = {c: ui.PCT for c in table.columns if "%" in str(c)}
        ui.table(table, cfg)
    with st.expander("Inventario de extensiones"):
        ui.table(ext.inventory())
