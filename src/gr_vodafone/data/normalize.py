"""Normalización de textos, meses, agentes, estados y motivos."""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

MESES = {
    "ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AGO": 8, "SEP": 9, "SET": 9, "OCT": 10, "NOV": 11, "DIC": 12,
}
MESES_NOMBRE = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
                "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]

# Equivalencias de motivos detectadas en los Excel reales. La clave es el texto
# normalizado (mayúsculas, sin tildes ni espacios dobles); el valor, el motivo canónico.
MOTIVO_EQUIVALENCIAS = {
    "KO TECNICO": "INCIDENCIA TECNICA",              # Lowi; en Vodafone es submotivo de Incidencia Técnica
    "CONTROL FRAUDE": "DEPARTAMENTO DE FRAUDE",      # Lowi; en Vodafone es submotivo de Dpto. de fraude
    "CANCELACION SCORING": "CANCELACION POR SCORING",
}
SIN_MOTIVO = "SIN MOTIVO INFORMADO"

# Alias de agentes aprendidos (extensiones/reglas.toml): nombre normalizado -> nombre canónico
AGENTE_ALIAS: dict[str, str] = {}


def register_equivalences(motivos: dict[str, str] | None = None, agentes: dict[str, str] | None = None) -> None:
    """Añade equivalencias enseñadas por el usuario (se normalizan claves y valores)."""
    for k, v in (motivos or {}).items():
        MOTIVO_EQUIVALENCIAS[clean_text(k)] = clean_text(v)
    for k, v in (agentes or {}).items():
        AGENTE_ALIAS[_agent_key(k)] = _agent_key(v)


def _agent_key(v: str) -> str:
    t = clean_text(v) or ""
    return re.sub(r"\s+", " ", t.replace(",", " ")).strip()

ESTADOS_VALIDOS = {"ABIERTA", "CERRADA", "CANCELADA"}


def clean_text(value) -> str | None:
    """Mayúsculas, sin tildes, sin espacios repetidos. None si vacío."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "#n/a", "#n/d", "0"}:
        return None
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("Ã±", "N").replace("Ãº", "U")
    text = re.sub(r"\s+", " ", text).strip().upper()
    return text or None


def clean_series(s: pd.Series) -> pd.Series:
    uniq = {v: clean_text(v) for v in s.dropna().unique()}
    return s.map(uniq)


def normalize_agent(s: pd.Series) -> pd.Series:
    """'Flores Flores, Gabriel ' -> 'FLORES FLORES GABRIEL'; 'Chero Samamé' -> 'CHERO SAMAME'."""
    out = clean_series(s)
    out = out.str.replace(",", " ", regex=False).str.replace(r"\s+", " ", regex=True).str.strip()
    return out.replace(AGENTE_ALIAS) if AGENTE_ALIAS else out


def normalize_motivo(s: pd.Series) -> pd.Series:
    out = clean_series(s)
    return out.replace(MOTIVO_EQUIVALENCIAS)


def normalize_estado(s: pd.Series) -> pd.Series:
    out = clean_series(s)
    return out.where(out.isin(ESTADOS_VALIDOS))


def month_from_text(value) -> int | None:
    text = clean_text(value)
    if not text:
        return None
    for token in re.findall(r"[A-Z]+", text):
        m = MESES.get(token[:3])
        if m:
            return m
    return None


def year_from_text(value) -> int | None:
    found = re.findall(r"(20\d{2})", str(value or ""))
    return int(found[-1]) if found else None


DISPLAY = {
    "CANCELACION POR EL CLIENTE": "Cancelación por el cliente",
    "CANCELACION ADMINISTRATIVA": "Cancelación administrativa",
    "CANCELACION POR SCORING": "Cancelación por scoring",
    "INCIDENCIA TECNICA": "Incidencia técnica",
    "DEPARTAMENTO DE FRAUDE": "Departamento de fraude",
    "PERMANENCIA VIGENTE": "Permanencia vigente",
    "CONTRAOFERTA": "Contraoferta",
    "ID CHECK": "ID Check",
    SIN_MOTIVO: "Sin motivo informado",
}


def pretty(value: str | None) -> str:
    """Formato de presentación: 'CANCELACION POR EL CLIENTE' -> 'Cancelación por el cliente'."""
    if not value or not isinstance(value, str):
        return value
    return DISPLAY.get(value, value[:1] + value[1:].lower())


def month_short(period: pd.Timestamp) -> str:
    return f"{MESES_NOMBRE[period.month][:3]}-{str(period.year)[2:]}"


def month_label(period: pd.Timestamp) -> str:
    return f"{MESES_NOMBRE[period.month]} {period.year}"
