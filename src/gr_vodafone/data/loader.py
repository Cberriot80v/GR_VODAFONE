"""Lectura, consolidación y control de calidad de los Excel.

Flujo:
1. Se leen todas las hojas de todos los Excel del origen.
2. Se detecta el esquema de cada hoja (fila de cabecera incluida).
3. Se mapean las columnas a un modelo canónico y se normalizan los valores.
4. Se eliminan los arrastres entre hojas (una misma línea que reaparece en la
   hoja del mes siguiente) conservando la versión más reciente.
5. Se genera un informe de calidad: hojas leídas/ignoradas, nulos, duplicados,
   fechas inválidas y estados no reconocidos.
"""
from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from . import normalize as nz
from .schemas import CANONICAL_COLUMNS, SCHEMAS, SheetSchema
from .sources import SourceFile, latest_per_family

log = logging.getLogger("gr_vodafone.loader")

HEADER_SCAN_ROWS = 10


@dataclass
class SheetReport:
    archivo: str
    hoja: str
    esquema: str | None
    filas_leidas: int = 0
    filas_validas: int = 0
    mensaje: str = ""


@dataclass
class LoadResult:
    data: pd.DataFrame
    sheets: list[SheetReport]
    errors: list[str]
    quality: dict
    files: list[dict]
    loaded_at: datetime = field(default_factory=datetime.now)


# ---------------------------------------------------------------- lectura
def _clean_header(values) -> list[str]:
    names, seen = [], {}
    for i, v in enumerate(values):
        name = re.sub(r"\s+", " ", str(v)).strip() if v is not None and str(v).strip() not in ("", "nan") else f"_col{i}"
        if name in seen:
            seen[name] += 1
            name = f"{name}.{seen[name]}"
        else:
            seen[name] = 0
        names.append(name)
    return names


def _detect(raw: pd.DataFrame) -> tuple[SheetSchema, int] | None:
    for idx in range(min(HEADER_SCAN_ROWS, len(raw))):
        header = set(_clean_header(raw.iloc[idx].tolist()))
        for schema in SCHEMAS:
            if all(col in header for col in schema.required):
                return schema, idx
    return None


def _read_workbook(file: SourceFile) -> dict[str, pd.DataFrame]:
    engine = "xlrd" if file.name.lower().endswith(".xls") else "openpyxl"
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.read_excel(io.BytesIO(file.content), sheet_name=None, header=None, dtype=object, engine=engine)


# ---------------------------------------------------------------- transformación
def _pick(df: pd.DataFrame, options: tuple[str, ...]) -> pd.Series:
    for opt in options:
        if opt in df.columns:
            return df[opt]
    return pd.Series([None] * len(df), index=df.index, dtype=object)


def _to_datetime(s: pd.Series) -> pd.Series:
    """Convierte fechas; valores numéricos de serie Excel fuera de rango -> NaT."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        out = pd.to_datetime(s, errors="coerce", dayfirst=True)
    return out.where((out >= "2015-01-01") & (out <= "2035-12-31"))


def _sheet_order(sheet: str, position: int) -> int:
    m = nz.month_from_text(sheet)
    y = nz.year_from_text(sheet) or 0
    return y * 100 + m if m else 10_000 + position


def _transform(df: pd.DataFrame, schema: SheetSchema, file: SourceFile, sheet: str, position: int,
               header_row: int) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for canon, options in schema.mapping.items():
        out[canon] = _pick(df, options)

    out["archivo_origen"] = file.name
    out["hoja_origen"] = sheet
    out["fila_origen"] = df.index + header_row + 2  # fila Excel (1-based, tras cabecera)
    out["orden_hoja"] = _sheet_order(sheet, position)
    out["esquema"] = schema.name

    # Clave técnica de línea (no contiene datos personales: ids de pedido/producto)
    key_cols = [c for c in schema.key if c in df.columns]
    out["clave_linea"] = df[key_cols].astype(str).agg("|".join, axis=1) if key_cols else df.index.astype(str)

    # Normalización
    out["agente"] = nz.normalize_agent(out["agente"])
    out["coordinador"] = nz.clean_series(out["coordinador"])
    out["campana"] = nz.clean_series(out["campana"])
    out["estado_original"] = out["estado"]
    out["estado"] = nz.normalize_estado(out["estado"])
    out["motivo"] = nz.normalize_motivo(out["motivo"])
    out["submotivo"] = nz.clean_series(out["submotivo"])
    out["estado_recupero"] = nz.clean_series(out["estado_recupero"])
    out["tipo_linea"] = nz.clean_series(out["tipo_linea"])
    out["producto"] = nz.clean_series(out["producto"])
    out["segmento_valor"] = nz.clean_series(out["segmento_valor"])
    out["desconectada"] = nz.clean_series(out["desconectada"])
    out["fecha_venta"] = _to_datetime(out["fecha_venta"])
    out["fecha_cierre"] = _to_datetime(out["fecha_cierre"])
    out["cliente_unico"] = pd.to_numeric(out["cliente_unico"], errors="coerce").fillna(0).astype(int)
    out["id_orden"] = out["id_orden"].astype(str)

    # Línea de negocio
    if schema.linea_negocio_default == "VODAFONE":
        is_cartera = out["campana"].fillna("").str.contains("CARTERA")
        out["linea_negocio"] = np.where(is_cartera, "VODAFONE CARTERA", "VODAFONE PARTICULARES")
    else:
        out["linea_negocio"] = schema.linea_negocio_default

    # Mes de gestión: mes del texto (MUESTRA BO / MES); año desde la fecha de venta,
    # y si no hay, desde el nombre de la hoja o del archivo.
    mes = out["mes_gestion"].map(nz.month_from_text)
    year = out["fecha_venta"].dt.year
    fallback_year = nz.year_from_text(sheet) or nz.year_from_text(file.name[-13:]) or datetime.now().year
    year = year.fillna(fallback_year)
    sale_month = out["fecha_venta"].dt.month
    year = np.where((mes == 1) & (sale_month == 12), year + 1, year)
    year = np.where((mes == 12) & (sale_month == 1), year - 1, year)
    out["periodo"] = pd.to_datetime(
        {"year": pd.Series(year, index=out.index), "month": mes, "day": 1}, errors="coerce"
    )
    return out[[c for c in out.columns if c not in ("mes_gestion",)]]


# ---------------------------------------------------------------- consolidación
def _deduplicate(data: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Elimina arrastres entre hojas conservando la hoja más reciente.

    Dentro de una misma hoja, líneas repetidas con la misma clave son líneas
    distintas del pedido (p. ej. varias altas móviles con número provisional),
    por eso se numeran con ``ocurrencia`` y no se eliminan.
    """
    data = data.copy()
    grp = ["archivo_origen", "hoja_origen", "clave_linea", "periodo"]
    data["ocurrencia"] = data.groupby(grp, dropna=False).cumcount()
    within_sheet_repeat = int((data["ocurrencia"] > 0).sum())
    data = data.sort_values(["esquema", "orden_hoja"])
    dup_mask = data.duplicated(["esquema", "clave_linea", "periodo", "ocurrencia"], keep="last")
    removed = data[dup_mask]
    data = data[~dup_mask].drop(columns=["ocurrencia"])
    info = {
        "arrastres_eliminados": int(len(removed)),
        "lineas_repetidas_misma_hoja": within_sheet_repeat,
        "arrastres_por_hoja": removed.groupby(["archivo_origen", "hoja_origen"]).size().rename("filas").reset_index(),
    }
    return data.sort_index(), info


def _quality(data: pd.DataFrame) -> dict:
    total = len(data)
    canc = data["estado"] == "CANCELADA"
    no_canc = data["estado"].isin(["CERRADA", "ABIERTA"])
    nulls = (data[["agente", "estado", "periodo", "fecha_venta", "campana"]].isna().sum()).rename("nulos")
    return {
        "registros": total,
        "nulos": nulls.reset_index().rename(columns={"index": "campo"}),
        "estado_no_reconocido": int(data["estado"].isna().sum()),
        "periodo_invalido": int(data["periodo"].isna().sum()),
        "cancelaciones_sin_motivo": int((canc & data["motivo"].isna()).sum()),
        "no_canceladas_con_motivo": int((no_canc & data["motivo"].notna()).sum()),
        "fecha_venta_invalida": int(data["fecha_venta"].isna().sum()),
    }


def load_all(files: list[SourceFile]) -> LoadResult:
    frames, reports, errors, file_info = [], [], [], []
    files, replaced = latest_per_family(files)
    for old in replaced:
        file_info.append({"archivo": old.name, "modificado": old.modified, "tamano_kb": round(old.size / 1024),
                          "huella": old.fingerprint, "estado": "Sustituido por un corte más reciente"})
        log.info("Archivo %s ignorado: existe un corte más reciente del mismo backlog", old.name)
    for file in files:
        file_info.append({"archivo": file.name, "modificado": file.modified, "tamano_kb": round(file.size / 1024),
                          "huella": file.fingerprint, "estado": "Leído"})
        try:
            book = _read_workbook(file)
        except Exception as exc:  # archivo corrupto, protegido, formato no soportado
            msg = f"No se pudo leer {file.name}: {exc}"
            log.exception(msg)
            errors.append(msg)
            continue
        for position, (sheet, raw) in enumerate(book.items()):
            detected = _detect(raw)
            if not detected:
                reports.append(SheetReport(file.name, sheet, None, len(raw), 0, "Ignorada: no es una base de detalle"))
                continue
            schema, header_row = detected
            try:
                df = raw.iloc[header_row + 1:].copy()
                df.columns = _clean_header(raw.iloc[header_row].tolist())
                df = df.dropna(how="all")
                df = df[df[list(schema.required)].notna().any(axis=1)]
                df = df.reset_index(drop=True)
                df.index = df.index + header_row  # para fila_origen
                t = _transform(df, schema, file, sheet, position, header_row)
                valid = t["periodo"].notna() & t["estado"].notna()
                frames.append(t)
                reports.append(SheetReport(file.name, sheet, schema.name, len(df), int(valid.sum()),
                                           "OK" if valid.all() else f"{int((~valid).sum())} filas sin mes o estado válido"))
            except Exception as exc:
                msg = f"Error procesando {file.name} / {sheet}: {exc}"
                log.exception(msg)
                errors.append(msg)
                reports.append(SheetReport(file.name, sheet, schema.name, len(raw), 0, f"ERROR: {exc}"))

    if not frames:
        empty = pd.DataFrame(columns=CANONICAL_COLUMNS + ["periodo", "linea_negocio"])
        return LoadResult(empty, reports, errors or ["No se encontraron hojas de detalle reconocibles."], {}, file_info)

    data = pd.concat(frames, ignore_index=True)
    data, dedup = _deduplicate(data)
    quality = _quality(data)
    quality.update(dedup)
    data = data[data["periodo"].notna() & data["estado"].notna()].reset_index(drop=True)
    quality["registros_utilizados"] = len(data)
    data["motivo"] = np.where((data["estado"] == "CANCELADA") & data["motivo"].isna(), nz.SIN_MOTIVO, data["motivo"])
    data["agente"] = data["agente"].fillna("SIN AGENTE")
    log.info("Carga completada: %d registros utilizados, %d arrastres eliminados, %d errores",
             len(data), dedup["arrastres_eliminados"], len(errors))
    return LoadResult(data, reports, errors, quality, file_info)
