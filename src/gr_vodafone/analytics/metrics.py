"""Cálculo de indicadores.

Definiciones (misma población en numerador y denominador):

- Instalaciones gestionadas: todas las líneas del mes de gestión (ABIERTA + CERRADA + CANCELADA).
- Instalaciones realizadas: líneas con estado CERRADA.
- Cancelaciones: líneas con estado CANCELADA.
- Pendientes: líneas con estado ABIERTA.
- % cancelación (principal) = cancelaciones / gestionadas × 100.
- % cancelación sobre finalizadas = cancelaciones / (realizadas + cancelaciones) × 100.
- % por motivo = cancelaciones del motivo / total cancelaciones × 100 (población: cancelaciones).

Si el filtro de estado elimina alguna población necesaria, las tasas devuelven NaN
y la interfaz indica que no se pueden calcular.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.normalize import month_label, month_short


def _safe_rate(num, den):
    num = np.asarray(num, dtype=float)
    den = np.asarray(den, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(den > 0, num / den * 100, np.nan)
    return out


def add_flags(df: pd.DataFrame, motivos: list[str] | None = None) -> pd.DataFrame:
    """Añade indicadores 0/1. Con filtro de motivo, solo cuentan como cancelación
    las de los motivos elegidos; el denominador (gestionadas) no cambia."""
    out = df.copy()
    out["gestionada"] = 1
    out["realizada"] = (out["estado"] == "CERRADA").astype(int)
    out["pendiente"] = (out["estado"] == "ABIERTA").astype(int)
    canc = out["estado"] == "CANCELADA"
    if motivos:
        canc &= out["motivo"].isin(motivos)
    out["cancelada"] = canc.astype(int)
    return out


def rate_is_valid(estados_filtrados: list[str] | None) -> bool:
    """La tasa solo es correcta si la población incluye todos los estados."""
    return not estados_filtrados or set(estados_filtrados) >= {"ABIERTA", "CERRADA", "CANCELADA"}


def totals(df: pd.DataFrame) -> dict:
    g, r, c, p = (int(df[c].sum()) for c in ("gestionada", "realizada", "cancelada", "pendiente"))
    return {
        "gestionadas": g, "realizadas": r, "canceladas": c, "pendientes": p,
        "tasa": float(_safe_rate(c, g)), "tasa_finalizadas": float(_safe_rate(c, r + c)),
    }


def monthly(df: pd.DataFrame) -> pd.DataFrame:
    m = (df.groupby("periodo")[["gestionada", "realizada", "cancelada", "pendiente"]].sum()
         .sort_index().reset_index())
    m["mes"] = m["periodo"].map(month_label)
    m["mes_corto"] = m["periodo"].map(month_short)
    m["tasa_cancelacion"] = _safe_rate(m["cancelada"], m["gestionada"])
    m["tasa_cancelacion_finalizadas"] = _safe_rate(m["cancelada"], m["realizada"] + m["cancelada"])
    for col in ("gestionada", "realizada", "cancelada"):
        m[f"{col}_var_abs"] = m[col].diff()
        m[f"{col}_var_pct"] = _safe_rate(m[col].diff(), m[col].shift())
    m["tasa_var_pp"] = m["tasa_cancelacion"].diff()
    return m


def last_n_periods(df: pd.DataFrame, n: int = 3) -> list[pd.Timestamp]:
    periods = sorted(df["periodo"].dropna().unique())
    return [pd.Timestamp(p) for p in periods[-n:]]


def motive_ranking(df: pd.DataFrame) -> pd.DataFrame:
    c = df[df["cancelada"] == 1]
    r = c.groupby("motivo").size().rename("cancelaciones").sort_values(ascending=False).reset_index()
    r["pct_sobre_cancelaciones"] = _safe_rate(r["cancelaciones"], r["cancelaciones"].sum())
    r["pct_acumulado"] = r["pct_sobre_cancelaciones"].cumsum()
    r.insert(0, "posicion", range(1, len(r) + 1))
    return r


def motive_by_month(df: pd.DataFrame, periods: list | None = None) -> pd.DataFrame:
    """Tabla motivo × mes con cantidades, % del mes y variación entre el primer y último mes."""
    c = df[df["cancelada"] == 1]
    if c.empty:
        return pd.DataFrame()
    pv = c.pivot_table(index="motivo", columns="periodo", values="cancelada", aggfunc="sum", fill_value=0)
    pv = pv.reindex(sorted(periods) if periods else sorted(pv.columns), axis=1, fill_value=0)
    pv = pv.loc[pv.sum(axis=1).sort_values(ascending=False).index]
    pct = pv.div(pv.sum(axis=0).replace(0, np.nan), axis=1).fillna(0) * 100
    out = pd.DataFrame(index=pv.index)
    for p in pv.columns:
        out[month_label(p)] = pv[p]
    for p in pv.columns:
        out[f"% {month_label(p)}"] = pct[p].round(1)
    out["Total"] = pv.sum(axis=1)
    if len(pv.columns) >= 2:
        first, last = pv.columns[0], pv.columns[-1]
        prev = pv.columns[-2]
        out["Var. último mes (abs)"] = pv[last] - pv[prev]
        out["Var. último mes (%)"] = pd.Series(_safe_rate(pv[last] - pv[prev], pv[prev]), index=pv.index).round(1)
        out["Var. peso (p.p.) 1º→último"] = (pct[last] - pct[first]).round(1)
        out["Tendencia"] = np.select(
            [out["Var. peso (p.p.) 1º→último"] > 1, out["Var. peso (p.p.) 1º→último"] < -1],
            ["▲ Aumenta", "▼ Disminuye"], "■ Estable")
    return out.reset_index()


def agent_table(df: pd.DataFrame, min_gestiones: int) -> pd.DataFrame:
    a = df.groupby("agente")[["gestionada", "realizada", "cancelada", "pendiente"]].sum()
    tot = totals(df)
    a["tasa_cancelacion"] = _safe_rate(a["cancelada"], a["gestionada"])
    a["dif_vs_media_pp"] = a["tasa_cancelacion"] - tot["tasa"]
    a["muestra_suficiente"] = a["gestionada"] >= min_gestiones
    # Variación mensual de cancelaciones: último mes disponible vs anterior
    periods = sorted(df["periodo"].unique())
    if len(periods) >= 2:
        last, prev = periods[-1], periods[-2]
        cm = df[df["periodo"].isin([prev, last])].pivot_table(
            index="agente", columns="periodo", values="cancelada", aggfunc="sum", fill_value=0)
        a["canc_mes_anterior"] = cm.get(prev, 0)
        a["canc_ultimo_mes"] = cm.get(last, 0)
        a[["canc_mes_anterior", "canc_ultimo_mes"]] = a[["canc_mes_anterior", "canc_ultimo_mes"]].fillna(0)
        a["var_mensual_canc"] = a["canc_ultimo_mes"] - a["canc_mes_anterior"]
    # Desviación estadística respecto a la media (z binomial)
    p = tot["tasa"] / 100 if tot["tasa"] == tot["tasa"] else np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        a["z_score"] = (a["cancelada"] - a["gestionada"] * p) / np.sqrt(a["gestionada"] * p * (1 - p))
    return a.reset_index()


def ranking_by_count(agents: pd.DataFrame) -> pd.DataFrame:
    r = agents.sort_values(["cancelada", "tasa_cancelacion"], ascending=False).reset_index(drop=True)
    r.insert(0, "posicion", range(1, len(r) + 1))
    return r


def ranking_by_rate(agents: pd.DataFrame) -> pd.DataFrame:
    r = agents[agents["muestra_suficiente"]].sort_values(["tasa_cancelacion", "cancelada"], ascending=False)
    r = r.reset_index(drop=True)
    r.insert(0, "posicion", range(1, len(r) + 1))
    return r


def breakdown(df: pd.DataFrame, by: str) -> pd.DataFrame:
    b = df.groupby(by)[["gestionada", "realizada", "cancelada", "pendiente"]].sum()
    b["tasa_cancelacion"] = _safe_rate(b["cancelada"], b["gestionada"])
    return b.sort_values("gestionada", ascending=False).reset_index()
