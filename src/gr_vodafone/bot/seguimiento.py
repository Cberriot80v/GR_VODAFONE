"""Seguimiento de pedidos pendientes: sustituye la revisión manual de pedidos en el Excel.

Un pedido está pendiente si tiene alguna línea ABIERTA. Según los días desde la venta y el plazo de su
línea de negocio queda FUERA DE PLAZO, VENCE PRONTO, EN PLAZO o SIN FECHA.
Los plazos se cambian en ``extensiones/reglas.toml`` → ``[config.plazos_dias]``.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd

from ..export.excel import to_excel_bytes

log = logging.getLogger("gr_vodafone.bot.seguimiento")

PLAZO_DEFECTO = 30
AVISO_DEFECTO = 5
FUERA, PRONTO, EN_PLAZO, SIN_FECHA = "FUERA DE PLAZO", "VENCE PRONTO", "EN PLAZO", "SIN FECHA"
ESTADOS = [FUERA, PRONTO, SIN_FECHA, EN_PLAZO]          # por prioridad
SIN_ID = {"", "nan", "none", "nat", "<na>"}


def pedidos_pendientes(df: pd.DataFrame, corte: pd.Timestamp, config: dict | None = None) -> pd.DataFrame:
    """Una fila por pedido pendiente, los más urgentes primero. No incluye datos personales del cliente."""
    config = config or {}
    plazos = {str(k).strip().upper(): int(v) for k, v in config.get("plazos_dias", {}).items()}
    defecto = plazos.get("DEFECTO", PLAZO_DEFECTO)
    aviso = int(config.get("aviso_dias_antes", AVISO_DEFECTO))

    # Si una línea reaparece en una hoja posterior con otro mes de gestión, solo cuenta su versión más reciente
    ultima = df.groupby(["esquema", "clave_linea"])["orden_hoja"].transform("max")
    a = df[(df["orden_hoja"] == ultima) & (df["estado"] == "ABIERTA")].copy()
    if a.empty:
        return pd.DataFrame()
    a["coordinador"] = a["coordinador"].fillna("SIN COORDINADOR")
    ident = a["id_orden"].astype(str).str.strip()
    sin_id = ident.str.lower().isin(SIN_ID)
    a["Pedido"] = ident.mask(sin_id, "SIN ID")
    a["_grupo"] = ident.mask(sin_id, "fila " + a.index.astype(str))   # sin id no se pueden agrupar

    p = (a.sort_values("fecha_venta").groupby(["linea_negocio", "_grupo"], sort=False)
         .agg(Pedido=("Pedido", "first"), Agente=("agente", "first"), Coordinador=("coordinador", "first"),
              venta=("fecha_venta", "min"), lineas=("estado", "size")).reset_index())
    p["dias"] = (corte - p["venta"]).dt.days
    p["plazo"] = p["linea_negocio"].map(lambda x: plazos.get(x, defecto))
    p["quedan"] = p["plazo"] - p["dias"]
    p["Situación"] = EN_PLAZO
    p.loc[p["quedan"] <= aviso, "Situación"] = PRONTO
    p.loc[p["quedan"] < 0, "Situación"] = FUERA
    p.loc[p["venta"].isna(), "Situación"] = SIN_FECHA
    p["_orden"] = p["Situación"].map(ESTADOS.index)
    p = p.sort_values(["_orden", "quedan"]).reset_index(drop=True)
    return pd.DataFrame({
        "Situación": p["Situación"], "Pedido": p["Pedido"], "Línea de negocio": p["linea_negocio"],
        "Agente": p["Agente"], "Coordinador": p["Coordinador"],
        "Fecha venta": p["venta"].dt.strftime("%d/%m/%Y").fillna(""), "Días desde la venta": p["dias"],
        "Plazo (días)": p["plazo"], "Líneas abiertas": p["lineas"]})


def resumen(pedidos: pd.DataFrame, por: str) -> pd.DataFrame:
    """Pedidos pendientes por situación para cada agente o coordinador."""
    if pedidos.empty:
        return pd.DataFrame()
    t = pd.crosstab(pedidos[por], pedidos["Situación"]).reindex(columns=ESTADOS, fill_value=0)
    t["Total pendientes"] = t.sum(axis=1)
    t = t.sort_values([FUERA, PRONTO, "Total pendientes"], ascending=False).reset_index()
    t.columns.name = None
    return t


def conclusiones(pedidos: pd.DataFrame) -> list[tuple[str, str]]:
    if pedidos.empty:
        return [("positivo", "No hay pedidos pendientes.")]
    n = pedidos["Situación"].value_counts()
    fuera, pronto, sin_fecha = (int(n.get(s, 0)) for s in (FUERA, PRONTO, SIN_FECHA))
    out = [("alerta" if fuera else "positivo",
            f"Pedidos pendientes: {len(pedidos)}. Fuera de plazo: {fuera}. Vencen pronto: {pronto}.")]
    if sin_fecha:
        out.append(("info", f"Pedidos pendientes sin fecha de venta válida, revisar a mano: {sin_fecha}."))
    return out


def tablas(pedidos: pd.DataFrame) -> dict[str, pd.DataFrame]:
    # El nombre de cada hoja de Excel son los 31 primeros caracteres: deben ser distintos
    return {"Pedidos por coordinador": resumen(pedidos, "Coordinador"),
            "Pedidos por agente": resumen(pedidos, "Agente"),
            "Pedidos pendientes (detalle)": pedidos}


def guardar_por_agente(pedidos: pd.DataFrame, carpeta: Path, corte: str) -> list[Path]:
    """Un Excel por agente con sus pedidos pendientes, listo para reenviar. El bot no los envía."""
    if pedidos.empty:
        return []
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas, usados = [], set()
    for agente, d in pedidos.groupby("Agente"):
        base = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(agente)).strip(" .")[:80] or "SIN AGENTE"
        nombre, i = base, 2
        while nombre.lower() in usados:
            nombre, i = f"{base} ({i})", i + 1
        usados.add(nombre.lower())
        ruta = carpeta / f"{nombre}.xlsx"
        ruta.write_bytes(to_excel_bytes({"Pedidos pendientes": d.reset_index(drop=True)},
                                        {"Agente": str(agente), "Corte": corte}))
        rutas.append(ruta)
    log.info("Seguimiento por agente: %d archivos en %s", len(rutas), carpeta)
    return rutas
