"""Pestaña 7: Calidad de datos y trazabilidad de la carga."""
from __future__ import annotations

from dataclasses import asdict

import pandas as pd
import streamlit as st

from ...data.loader import LoadResult
from .. import components as ui


def render(result: LoadResult) -> None:
    q = result.quality
    st.markdown(f"**Última actualización de datos:** {result.loaded_at:%d/%m/%Y %H:%M:%S}")
    c = st.columns(4)
    with c[0]:
        ui.kpi("Registros utilizados", ui.fmt_int(q.get("registros_utilizados", 0)), "líneas tras consolidar", "grey")
    with c[1]:
        ui.kpi("Arrastres eliminados", ui.fmt_int(q.get("arrastres_eliminados", 0)),
               "misma línea repetida en la hoja del mes siguiente", "grey")
    with c[2]:
        ui.kpi("Cancelaciones sin motivo", ui.fmt_int(q.get("cancelaciones_sin_motivo", 0)), "→ 'Sin motivo informado'", "amber")
    with c[3]:
        ui.kpi("No canceladas con motivo", ui.fmt_int(q.get("no_canceladas_con_motivo", 0)),
               "no se cuentan como cancelación", "amber")

    if result.errors:
        st.error("Errores de lectura:\n\n" + "\n".join(f"- {e}" for e in result.errors))
    else:
        st.success("Todos los archivos se leyeron sin errores.")

    st.markdown("#### Archivos procesados")
    ui.table(pd.DataFrame(result.files).rename(columns={"archivo": "Archivo", "modificado": "Modificado",
                                                        "tamano_kb": "Tamaño (KB)", "huella": "Huella SHA-256", "estado": "Estado"}))
    st.markdown("#### Hojas leídas e ignoradas")
    sheets = pd.DataFrame([asdict(s) for s in result.sheets]).rename(columns={
        "archivo": "Archivo", "hoja": "Hoja", "esquema": "Esquema detectado", "filas_leidas": "Filas leídas",
        "filas_validas": "Filas válidas", "mensaje": "Resultado"})
    ui.table(sheets, height=420)
    st.markdown("#### Validaciones")
    val = pd.DataFrame([
        ("Estados no reconocidos (≠ ABIERTA/CERRADA/CANCELADA)", q.get("estado_no_reconocido", 0)),
        ("Filas sin mes de gestión válido", q.get("periodo_invalido", 0)),
        ("Fechas de venta inválidas o vacías", q.get("fecha_venta_invalida", 0)),
        ("Líneas repetidas dentro de la misma hoja (se conservan: líneas distintas de un pedido)",
         q.get("lineas_repetidas_misma_hoja", 0)),
    ], columns=["Validación", "Registros"])
    ui.table(val)
    if isinstance(q.get("nulos"), pd.DataFrame):
        st.markdown("#### Valores nulos en campos clave")
        ui.table(q["nulos"])
    if isinstance(q.get("arrastres_por_hoja"), pd.DataFrame) and not q["arrastres_por_hoja"].empty:
        with st.expander("Arrastres eliminados por hoja"):
            ui.table(q["arrastres_por_hoja"])
    ui.download({"Archivos": pd.DataFrame(result.files), "Hojas": sheets, "Validaciones": val},
                "calidad_datos.xlsx", key="dl_calidad")
