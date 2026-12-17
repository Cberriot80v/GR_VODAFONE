"""Composición del dashboard: autenticación, carga, filtros y pestañas."""
from __future__ import annotations

import logging

import pandas as pd
import streamlit as st

from .analytics import insights as ins
from .analytics import metrics as mt
from .config import get_settings
from .data import sources
from .data.normalize import month_label, pretty
from .export.excel import to_excel_bytes
from .logging_setup import setup_logging
from .ui import auth, state
from .ui import components as ui
from .extensions import manager as ext
from .ui.tabs import Ctx, agentes, calidad, cancelaciones, cuantitativo, instalaciones, motivos, resumen, skills
from .ui.theme import CSS


def _sidebar_data_panel(settings) -> None:
    sb = st.sidebar
    sb.markdown("## 📂 Datos")
    origen = f"Carpeta: `{settings.data_dir}`" if settings.data_source == "local" else \
        f"Bucket: `{settings.s3_bucket}/{settings.s3_prefix}`"
    sb.caption(f"Entorno: **{settings.app_env}** · {origen}")
    if sb.button("🔄 Recargar archivos", width="stretch"):
        state.clear_cache()
        logging.getLogger("gr_vodafone").info("Recarga manual solicitada")
        st.rerun()
    with sb.expander("⬆️ Incorporar nuevos Excel"):
        files = st.file_uploader("Arrastra los Excel de seguimiento", type=["xlsx", "xls"], accept_multiple_files=True)
        if files and st.button("Guardar y recargar", type="primary"):
            for f in files:
                try:
                    dest = sources.save_uploaded(settings, f.name, f.getvalue())
                    st.success(f"Guardado: {dest}")
                except Exception as exc:  # noqa: BLE001
                    st.error(f"{f.name}: {exc}")
            state.clear_cache()
            st.rerun()


def main() -> None:
    settings = get_settings()
    log = setup_logging(settings.log_dir)
    st.markdown(CSS, unsafe_allow_html=True)

    if not auth.require_login(settings):
        st.stop()

    _sidebar_data_panel(settings)
    ext.load_rules()  # equivalencias aprendidas antes de normalizar
    result = state.load(settings)
    if result is None or result.data.empty:
        ui.header("Sin datos cargados")
        st.warning("No se han encontrado Excel en el origen de datos configurado. "
                   "Copia los archivos en la carpeta o súbelos desde el panel lateral «Incorporar nuevos Excel».")
        if result is not None and result.errors:
            st.error("\n".join(result.errors))
        st.stop()

    data = result.data
    filters = state.sidebar_filters(data)
    df = state.apply_filters(data, filters)
    log.info("Vista filtrada: %d registros", len(df))

    periods = sorted(df["periodo"].unique()) if not df.empty else []
    rango = f"{month_label(pd.Timestamp(periods[0]))} – {month_label(pd.Timestamp(periods[-1]))}" if periods else "sin datos"
    ui.header(f"Back Office · {rango} · {ui.fmt_int(len(df))} líneas · Actualizado {result.loaded_at:%d/%m/%Y %H:%M}")
    if result.errors:
        st.error(f"{len(result.errors)} error(es) de lectura. Revisa la pestaña «Calidad de datos».")
    if not filters.rate_ok:
        st.warning("El filtro «Estado de gestión» excluye parte de la población: los porcentajes de cancelación "
                   "no se pueden calcular correctamente y se muestran como no calculables.")

    motive_order = data.loc[data["estado"] == "CANCELADA", "motivo"].value_counts().index.tolist()
    ctx = Ctx(settings.min_gestiones_agente, ui.motive_colors(motive_order), filters.rate_ok, filters.motivos)

    if df.empty:
        st.info("No hay registros con los filtros seleccionados.")
        st.stop()

    tabs = st.tabs(["📌 Resumen ejecutivo", "❌ Motivos de cancelación", "🛠️ Instalaciones por mes",
                    "📉 Cancelaciones por mes", "🏅 Ranking de agentes", "🔬 Análisis cuantitativo", "🧠 Skills y reglas", "✅ Calidad de datos"])
    renderers = [resumen.render, motivos.render, instalaciones.render, cancelaciones.render, agentes.render,
                 cuantitativo.render, skills.render]
    for tab, fn in zip(tabs[:-1], renderers):
        with tab:
            try:
                fn(df, ctx)
            except Exception as exc:  # una pestaña con error no debe tumbar el resto
                log.exception("Error en pestaña %s", fn.__module__)
                st.error(f"Error al generar esta sección: {exc}")
    with tabs[-1]:
        calidad.render(result)

    # Exportación global
    st.sidebar.markdown("## 📤 Exportar")
    if st.sidebar.button("Preparar informe completo", width="stretch"):
        m = mt.monthly(df)
        l3 = mt.last_n_periods(df, 3)
        last3 = df[df["periodo"].isin(l3)]
        agents_t = mt.agent_table(df, settings.min_gestiones_agente)
        mot = mt.motive_ranking(last3)
        mot["motivo"] = mot["motivo"].map(pretty)
        sheets = {
            "Resumen mensual": m.drop(columns=["periodo"]),
            "Motivos 3 meses": mot,
            "Comparativa motivos": mt.motive_by_month(last3, l3),
            "Ranking cantidad": mt.ranking_by_count(agents_t),
            "Ranking porcentaje": mt.ranking_by_rate(agents_t),
            "Conclusiones": pd.DataFrame(ins.conclusions(df, settings.min_gestiones_agente, filters.rate_ok),
                                         columns=["nivel", "conclusion"]),
        }
        meta = {"Periodo": rango, "Registros": len(df), "Datos actualizados": f"{result.loaded_at:%d/%m/%Y %H:%M}"}
        st.session_state["informe"] = to_excel_bytes(sheets, meta)
    if "informe" in st.session_state:
        st.sidebar.download_button("⬇️ Descargar informe Excel", st.session_state["informe"],
                                   file_name="informe_cancelaciones_gr_vodafone.xlsx", width="stretch",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
