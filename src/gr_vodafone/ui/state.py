"""Carga de datos con caché, trazabilidad de actualizaciones y filtros globales."""
from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from datetime import datetime

import pandas as pd
import streamlit as st

from ..analytics import metrics as mt
from ..config import Settings
from ..data import sources
from ..data.loader import LoadResult, load_all
from ..data.normalize import month_label, pretty

log = logging.getLogger("gr_vodafone.state")


@st.cache_data(show_spinner="Leyendo y consolidando los Excel…", max_entries=3)
def _cached_load(signature: tuple, _settings: Settings) -> LoadResult:
    files = sources.list_files(_settings)
    result = load_all(files)
    _register_update(_settings, result)
    return result


def _register_update(settings: Settings, result: LoadResult) -> None:
    """Traza de actualizaciones: una fila por carga en logs/actualizaciones.csv."""
    try:
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        path = settings.log_dir / "actualizaciones.csv"
        new = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, delimiter=";")
            if new:
                w.writerow(["fecha_carga", "archivos", "huellas", "registros", "errores"])
            w.writerow([result.loaded_at.isoformat(timespec="seconds"),
                        "|".join(f["archivo"] for f in result.files),
                        "|".join(f["huella"] for f in result.files),
                        len(result.data), len(result.errors)])
    except OSError as exc:
        log.warning("No se pudo registrar la actualización: %s", exc)


def load(settings: Settings) -> LoadResult | None:
    try:
        from ..extensions.manager import ext_dir

        rules = ext_dir() / "reglas.toml"
        sig = sources.file_signature(settings)
        sig = sig + ((("reglas.toml", rules.stat().st_mtime),) if rules.exists() and sig else ())
    except Exception as exc:
        st.error(f"No se puede acceder al origen de datos: {exc}")
        log.exception("Error accediendo al origen")
        return None
    if not sig:
        return None
    return _cached_load(sig, settings)


def clear_cache() -> None:
    _cached_load.clear()


@dataclass
class Filters:
    lineas: list[str]
    campanas: list[str]
    periodos: list[pd.Timestamp]
    agentes: list[str]
    coordinadores: list[str]
    motivos: list[str]
    estados: list[str]
    excluir_mes_en_curso: bool

    @property
    def rate_ok(self) -> bool:
        return mt.rate_is_valid(self.estados)


def sidebar_filters(data: pd.DataFrame) -> Filters:
    sb = st.sidebar
    sb.markdown("## 🎛️ Filtros")
    lineas = sb.multiselect("Línea de negocio", sorted(data["linea_negocio"].unique()), placeholder="Todas")
    base = data[data["linea_negocio"].isin(lineas)] if lineas else data
    campanas = sb.multiselect("Campaña", sorted(base["campana"].dropna().unique()), placeholder="Todas")

    periods = sorted(base["periodo"].unique())
    labels = [month_label(pd.Timestamp(p)) for p in periods]
    if len(periods) > 1:
        start, end = sb.select_slider("Periodo", options=labels, value=(labels[0], labels[-1]))
        i0, i1 = labels.index(start), labels.index(end)
        periods_range = periods[i0:i1 + 1]
    else:
        periods_range = periods
    meses_sel = sb.multiselect("Mes", [month_label(pd.Timestamp(p)) for p in periods_range], placeholder="Todos los del periodo")
    if meses_sel:
        periods_range = [p for p in periods_range if month_label(pd.Timestamp(p)) in meses_sel]

    agentes = sb.multiselect("Agente", sorted(base["agente"].dropna().unique()), placeholder="Todos")
    coordinadores = sb.multiselect("Coordinador", sorted(base["coordinador"].dropna().unique()), placeholder="Todos")
    motivos_all = base.loc[base["estado"] == "CANCELADA", "motivo"].value_counts().index.tolist()
    motivos = sb.multiselect("Motivo de cancelación", motivos_all, format_func=pretty, placeholder="Todos")
    estados = sb.multiselect("Estado de gestión", ["CERRADA", "CANCELADA", "ABIERTA"], placeholder="Todos",
                             format_func=lambda e: {"CERRADA": "Cerrada (realizada)", "CANCELADA": "Cancelada",
                                                    "ABIERTA": "Abierta (pendiente)"}[e])
    excluir = sb.toggle("Excluir mes en curso (datos parciales)", value=False)
    return Filters(lineas, campanas, [pd.Timestamp(p) for p in periods_range], agentes, coordinadores,
                   motivos, estados, excluir)


def apply_filters(data: pd.DataFrame, f: Filters) -> pd.DataFrame:
    d = data
    if f.lineas:
        d = d[d["linea_negocio"].isin(f.lineas)]
    if f.campanas:
        d = d[d["campana"].isin(f.campanas)]
    if f.periodos:
        d = d[d["periodo"].isin(f.periodos)]
    if f.excluir_mes_en_curso:
        current = pd.Timestamp(datetime.now().year, datetime.now().month, 1)
        d = d[d["periodo"] < current]
    if f.agentes:
        d = d[d["agente"].isin(f.agentes)]
    if f.coordinadores:
        d = d[d["coordinador"].isin(f.coordinadores)]
    if f.estados:
        d = d[d["estado"].isin(f.estados)]
    return mt.add_flags(d, f.motivos)
