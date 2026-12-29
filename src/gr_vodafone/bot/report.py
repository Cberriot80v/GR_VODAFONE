"""Análisis tipo GTR (Gestión en Tiempo Real) que el bot genera en cada actualización.

Contenido:
- Cambios desde la última actualización (nuevas gestiones, instalaciones, cancelaciones, backlog).
- Mes en curso vs mismo día del mes anterior (MTD) por fecha de venta.
- Semáforo de la tasa de cancelación del mes vs media de los 3 meses anteriores.
- Desglose por línea de negocio.
- Motivos de cancelación: mes en curso vs mes anterior.
- Backlog pendiente (ABIERTA) por antigüedad.
- Agentes en alerta (tasa significativamente superior a la media, últimos 3 meses).
- Conclusiones ejecutivas automáticas.
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from ..analytics import insights as ins
from ..analytics import metrics as mt
from ..data.normalize import month_label, pretty

fmt_int, fmt_pct, fmt_num = ins.fmt_int, ins.fmt_pct, ins.fmt_num


@dataclass
class GtrReport:
    generado: datetime
    corte: str
    semaforo: str                      # VERDE | AMBAR | ROJO
    titular: str
    kpis: dict
    cambios: dict
    tablas: dict[str, pd.DataFrame] = field(default_factory=dict)
    conclusiones: list[tuple[str, str]] = field(default_factory=list)


# ------------------------------------------------------------------ instantánea para comparar cargas
def snapshot(df: pd.DataFrame) -> dict:
    """Resumen agregado (sin datos personales) para comparar con la siguiente carga."""
    agg = df.groupby(["linea_negocio", "estado"]).size()
    return {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "por_estado": {f"{k[0]}|{k[1]}": int(v) for k, v in agg.items()},
        "total": {e: int(v) for e, v in df.groupby("estado").size().items()},
        "registros": int(len(df)),
    }


def _diff(curr: dict, prev: dict | None) -> dict:
    if not prev:
        return {}
    out = {}
    for e in ("ABIERTA", "CERRADA", "CANCELADA"):
        out[e] = curr["total"].get(e, 0) - prev.get("total", {}).get(e, 0)
    out["registros"] = curr["registros"] - prev.get("registros", 0)
    out["desde"] = prev.get("fecha")
    return out


# ------------------------------------------------------------------ análisis
def _mtd(df: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Mes en curso hasta el día de corte vs mismo tramo del mes anterior, por fecha de venta."""
    cur_p = corte.to_period("M")
    prev_p = cur_p - 1
    day = corte.day
    rows = []
    for label, p in (("Mes en curso", cur_p), ("Mes anterior (mismo tramo)", prev_p)):
        d = df[(df["fecha_venta"].dt.to_period("M") == p) & (df["fecha_venta"].dt.day <= day)]
        t = mt.totals(d)
        rows.append({"Tramo": f"{label}: {month_label(p.to_timestamp())} 1–{day}", "Gestionadas": t["gestionadas"],
                     "Realizadas": t["realizadas"], "Cancelaciones": t["canceladas"], "Pendientes": t["pendientes"],
                     "% cancelación": t["tasa"]})
    out = pd.DataFrame(rows)
    if len(out) == 2:
        a, b = out.iloc[0], out.iloc[1]
        out.loc[len(out)] = {"Tramo": "Variación (unidades; tasa en p.p.)", "Gestionadas": a["Gestionadas"] - b["Gestionadas"],
                             "Realizadas": a["Realizadas"] - b["Realizadas"],
                             "Cancelaciones": a["Cancelaciones"] - b["Cancelaciones"],
                             "Pendientes": a["Pendientes"] - b["Pendientes"],
                             "% cancelación": a["% cancelación"] - b["% cancelación"]}
    return out


def _backlog(df: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    a = df[df["estado"] == "ABIERTA"].copy()
    if a.empty:
        return pd.DataFrame()
    dias = (corte - a["fecha_venta"]).dt.days
    a["antiguedad"] = pd.cut(dias, [-1, 7, 15, 30, 10_000], labels=["0-7 días", "8-15 días", "16-30 días", "> 30 días"])
    t = a.pivot_table(index="linea_negocio", columns="antiguedad", values="gestionada", aggfunc="sum",
                      fill_value=0, observed=False)
    t["Total pendientes"] = t.sum(axis=1)
    return t.reset_index().rename(columns={"linea_negocio": "Línea de negocio"})


def build(data: pd.DataFrame, min_gestiones: int, prev_snapshot: dict | None, archivos: list[str]) -> tuple[GtrReport, dict]:
    df = mt.add_flags(data)
    corte = df["fecha_venta"].max().normalize() if df["fecha_venta"].notna().any() else pd.Timestamp.today().normalize()
    periods = sorted(df["periodo"].unique())
    cur = pd.Timestamp(periods[-1])
    m = mt.monthly(df)
    snap = snapshot(df)
    cambios = _diff(snap, prev_snapshot)

    # Semáforo: tasa del mes actual vs media de los 3 meses anteriores
    cur_row = m.iloc[-1]
    prev3 = m.iloc[-4:-1]
    ref = float(prev3["cancelada"].sum() / prev3["gestionada"].sum() * 100) if len(prev3) else np.nan
    dif = cur_row["tasa_cancelacion"] - ref if ref == ref else np.nan
    semaforo = "VERDE" if dif != dif or dif <= 0 else "AMBAR" if dif <= 2 else "ROJO"

    last3_p = mt.last_n_periods(df, 3)
    l3 = df[df["periodo"].isin(last3_p)]
    agents = mt.agent_table(l3, min_gestiones)
    alerta_ag = ins.outliers(agents)
    alerta_ag = alerta_ag[alerta_ag["dif_vs_media_pp"] > 0].head(10)

    cur_df = df[df["periodo"] == cur]
    top_cur = (cur_df[cur_df["cancelada"] == 1].groupby("agente").size().sort_values(ascending=False).head(10)
               .rename("Cancelaciones mes").reset_index().rename(columns={"agente": "Agente"}))

    mm = mt.motive_by_month(df[df["periodo"].isin(periods[-2:])], [pd.Timestamp(p) for p in periods[-2:]])
    if not mm.empty:
        mm["motivo"] = mm["motivo"].map(pretty)
        mm = mm.rename(columns={"motivo": "Motivo"})

    lineas = mt.breakdown(cur_df, "linea_negocio").rename(columns={
        "linea_negocio": "Línea de negocio", "gestionada": "Gestionadas", "realizada": "Realizadas",
        "cancelada": "Cancelaciones", "pendiente": "Pendientes", "tasa_cancelacion": "% cancelación"})

    resumen_m = m[["mes", "gestionada", "realizada", "cancelada", "pendiente", "tasa_cancelacion"]].tail(6).rename(columns={
        "mes": "Mes", "gestionada": "Gestionadas", "realizada": "Realizadas", "cancelada": "Cancelaciones",
        "pendiente": "Pendientes", "tasa_cancelacion": "% cancelación"})

    ag_tab = pd.DataFrame()
    if not alerta_ag.empty:
        ag_tab = alerta_ag[["agente", "gestionada", "cancelada", "tasa_cancelacion", "dif_vs_media_pp"]].rename(columns={
            "agente": "Agente", "gestionada": "Gestionadas (3m)", "cancelada": "Cancelaciones (3m)",
            "tasa_cancelacion": "% cancelación", "dif_vs_media_pp": "Dif. vs media (p.p.)"})

    t = mt.totals(cur_df)
    kpis = {"mes": month_label(cur), "gestionadas": t["gestionadas"], "realizadas": t["realizadas"],
            "canceladas": t["canceladas"], "pendientes": t["pendientes"], "tasa": t["tasa"], "tasa_ref_3m": ref,
            "dif_pp": dif, "archivos": archivos}

    if cambios:
        titular = (f"Datos actualizados: {fmt_num(cambios['CANCELADA'], 0)} cancelaciones, "
                   f"{fmt_num(cambios['CERRADA'], 0)} instalaciones y {fmt_num(cambios['ABIERTA'], 0)} pendientes "
                   f"desde la última carga.")
    else:
        titular = "Primera carga registrada por el bot: se toma como referencia para las próximas comparaciones."

    rep = GtrReport(
        generado=datetime.now(), corte=corte.strftime("%d/%m/%Y"), semaforo=semaforo, titular=titular,
        kpis=kpis, cambios=cambios,
        tablas={"Mes en curso vs mes anterior (mismo tramo)": _mtd(df, corte),
                "Evolución últimos 6 meses": resumen_m,
                f"Mes en curso por línea de negocio ({month_label(cur)})": lineas,
                "Motivos de cancelación: mes en curso vs anterior": mm,
                "Backlog pendiente (líneas ABIERTAS) por antigüedad desde la venta · revisar las de más de 30 días": _backlog(df, corte),
                "Agentes en alerta (últimos 3 meses, tasa significativamente superior)": ag_tab,
                f"Agentes con más cancelaciones en {month_label(cur)}": top_cur},
        conclusiones=ins.conclusions(l3, min_gestiones),
    )
    return rep, snap


# ------------------------------------------------------------------ salida
MAX_FILAS_HTML = 50   # el resto se consulta en el Excel adjunto
SEM_COLOR = {"VERDE": "#008A17", "AMBAR": "#F2A600", "ROJO": "#E60000"}


def _table_html(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return '<p style="color:#666">Sin datos.</p>'
    d = df.head(MAX_FILAS_HTML).copy()
    for c in d.columns:
        if "%" in str(c) or "p.p." in str(c):
            vals = []
            for i, v in enumerate(d[c]):
                is_var = "Tramo" in d.columns and str(d["Tramo"].iloc[i]).startswith("Variación")
                vals.append("n/d" if v != v else (fmt_num(v) + " p.p." if ("p.p." in str(c) or is_var) else fmt_pct(v)))
            d[c] = vals
        elif pd.api.types.is_numeric_dtype(d[c]):
            d[c] = d[c].map(lambda v: "" if v != v else fmt_int(v))
    head = "".join(f'<th style="background:#E60000;color:#fff;padding:6px 10px;text-align:left">{html.escape(str(c))}</th>'
                   for c in d.columns)
    rows = "".join("<tr>" + "".join(f'<td style="padding:5px 10px;border-bottom:1px solid #eee">{html.escape(str(v))}</td>'
                                    for v in r) + "</tr>" for r in d.itertuples(index=False))
    nota = (f'<p style="color:#666;font-size:12px">Se muestran {MAX_FILAS_HTML} de {len(df)} filas; el resto está en el Excel adjunto.</p>'
            if len(df) > MAX_FILAS_HTML else "")
    return f'<table style="border-collapse:collapse;font-size:13px;margin:6px 0 18px">{head and "<tr>" + head + "</tr>"}{rows}</table>{nota}'


def to_html(rep: GtrReport) -> str:
    k = rep.kpis
    color = SEM_COLOR[rep.semaforo]
    cards = [("Gestionadas", fmt_int(k["gestionadas"])), ("Realizadas", fmt_int(k["realizadas"])),
             ("Cancelaciones", fmt_int(k["canceladas"])), ("Pendientes", fmt_int(k["pendientes"])),
             ("% cancelación", fmt_pct(k["tasa"])), ("Media 3 meses previos", fmt_pct(k["tasa_ref_3m"]))]
    cards_html = "".join(
        f'<td style="background:#fff;border-left:4px solid #E60000;padding:10px 14px">'
        f'<div style="font-size:11px;color:#666;text-transform:uppercase">{a}</div>'
        f'<div style="font-size:22px;font-weight:700">{b}</div></td>' for a, b in cards)
    icon = {"alerta": "⚠️", "positivo": "✅", "info": "ℹ️"}
    concl = "".join(f"<li style='margin-bottom:6px'>{icon.get(lv, '')} {html.escape(tx)}</li>" for lv, tx in rep.conclusiones)
    tablas = "".join(f'<h3 style="color:#25282B;margin:18px 0 4px">{html.escape(n)}</h3>{_table_html(df)}'
                     for n, df in rep.tablas.items())
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<title>GTR GR_VODAFONE {rep.corte}</title></head>
<body style="font-family:Segoe UI,Arial,sans-serif;background:#F4F4F4;color:#25282B;margin:0;padding:18px">
<div style="max-width:980px;margin:auto">
<div style="background:#E60000;color:#fff;padding:16px 20px;border-radius:10px">
<div style="font-size:20px;font-weight:700">Informe GTR · Cancelaciones GR_VODAFONE</div>
<div style="opacity:.9">Corte de datos {rep.corte} · generado {rep.generado:%d/%m/%Y %H:%M}</div></div>
<div style="margin:14px 0;padding:12px 16px;background:#fff;border-left:6px solid {color};border-radius:8px">
<b>Semáforo {rep.semaforo}</b> · {k['mes']}: tasa de cancelación {fmt_pct(k['tasa'])} vs {fmt_pct(k['tasa_ref_3m'])} de media
en los 3 meses anteriores ({fmt_num(k['dif_pp'])} p.p.).<br>{html.escape(rep.titular)}</div>
<h3>Mes en curso · {k['mes']}</h3>
<table style="border-spacing:8px;margin-left:-8px"><tr>{cards_html}</tr></table>
<h3>Conclusiones del analista</h3><ul style="padding-left:18px">{concl}</ul>
{tablas}
<p style="color:#666;font-size:12px">Definiciones: % cancelación = cancelaciones / gestionadas. Mes = mes de gestión
(MUESTRA BO / MES). El mes en curso es parcial. Archivos: {html.escape(', '.join(k['archivos']))}.</p>
</div></body></html>"""


def to_text(rep: GtrReport) -> str:
    k = rep.kpis
    lines = [f"GTR GR_VODAFONE · corte {rep.corte} · semáforo {rep.semaforo}", rep.titular,
             f"{k['mes']}: {fmt_int(k['gestionadas'])} gestionadas, {fmt_int(k['realizadas'])} realizadas, "
             f"{fmt_int(k['canceladas'])} cancelaciones ({fmt_pct(k['tasa'])}; media 3m {fmt_pct(k['tasa_ref_3m'])}), "
             f"{fmt_int(k['pendientes'])} pendientes."]
    lines += [f"- {tx}" for lv, tx in rep.conclusiones if lv == "alerta"][:5]
    return "\n".join(lines)
