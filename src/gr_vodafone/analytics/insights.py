"""Análisis cuantitativo y conclusiones automáticas en lenguaje de negocio.

Todas las frases se construyen a partir de los datos filtrados; si no hay datos
suficientes para una afirmación, no se genera.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.normalize import month_label, pretty
from . import metrics as mt


def fmt_pct(v: float, dec: int = 1) -> str:
    return "n/d" if v is None or v != v else f"{v:,.{dec}f}%".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_num(v: float, dec: int = 1, sign: bool = True) -> str:
    if v is None or v != v:
        return "n/d"
    txt = f"{v:+,.{dec}f}" if sign else f"{v:,.{dec}f}"
    return txt.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_int(v) -> str:
    return f"{int(v):,}".replace(",", ".")


def spearman(x: pd.Series, y: pd.Series) -> float:
    """Correlación de Spearman sin depender de scipy (Pearson sobre rangos)."""
    return float(x.rank().corr(y.rank()))


def concentration(df: pd.DataFrame) -> dict:
    """Concentración de cancelaciones: % que acumula el 20% de agentes con más cancelaciones
    y número de motivos que explican el 80% (Pareto)."""
    c = df[df["cancelada"] == 1]
    out = {}
    if c.empty:
        return out
    by_agent = c.groupby("agente").size().sort_values(ascending=False)
    top_n = max(1, int(np.ceil(len(by_agent) * 0.2)))
    out["agentes_con_cancelacion"] = len(by_agent)
    out["top20_agentes_n"] = top_n
    out["top20_agentes_pct"] = by_agent.head(top_n).sum() / by_agent.sum() * 100
    by_mot = c.groupby("motivo").size().sort_values(ascending=False)
    cum = by_mot.cumsum() / by_mot.sum() * 100
    out["motivos_80"] = int((cum < 80).sum() + 1)
    out["motivos_total"] = len(by_mot)
    shares = by_mot / by_mot.sum()
    out["hhi_motivos"] = float((shares ** 2).sum() * 10_000)
    return out


def outliers(agents: pd.DataFrame, z: float = 2.0) -> pd.DataFrame:
    """Agentes con muestra suficiente cuya tasa se desvía de forma significativa de la media
    (z binomial > |2|) o fuera del rango intercuartílico ampliado (Tukey)."""
    a = agents[agents["muestra_suficiente"]].copy()
    if a.empty:
        return a
    q1, q3 = a["tasa_cancelacion"].quantile([0.25, 0.75])
    iqr = q3 - q1
    a["atipico_iqr"] = (a["tasa_cancelacion"] > q3 + 1.5 * iqr) | (a["tasa_cancelacion"] < q1 - 1.5 * iqr)
    a["atipico_z"] = a["z_score"].abs() > z
    a = a[a["atipico_iqr"] | a["atipico_z"]]
    a["tipo"] = np.where(a["dif_vs_media_pp"] > 0, "Por encima de la media", "Por debajo de la media")
    return a.sort_values("z_score", ascending=False)


def correlations(df: pd.DataFrame, agents: pd.DataFrame) -> list[dict]:
    """Correlaciones descriptivas (Spearman) cuando hay datos suficientes."""
    res = []
    a = agents[agents["muestra_suficiente"]]
    if len(a) >= 8:
        r = spearman(a["gestionada"], a["tasa_cancelacion"])
        res.append({"variables": "Volumen gestionado del agente vs % cancelación", "n": len(a), "spearman": r})
    m = mt.monthly(df)
    if len(m) >= 4:
        r = spearman(m["gestionada"], m["tasa_cancelacion"])
        res.append({"variables": "Volumen mensual gestionado vs % cancelación del mes", "n": len(m), "spearman": r})
    seg = df.groupby("tipo_linea")[["gestionada", "cancelada"]].sum()
    seg = seg[seg["gestionada"] >= 30]
    if len(seg) >= 3:
        seg["tasa"] = seg["cancelada"] / seg["gestionada"] * 100
        res.append({"variables": "Tasa por tipo de línea: máx. vs mín. (p.p.)", "n": len(seg),
                    "spearman": np.nan, "detalle": f"{seg['tasa'].idxmax()} {fmt_pct(seg['tasa'].max())} vs "
                                                   f"{seg['tasa'].idxmin()} {fmt_pct(seg['tasa'].min())}"})
    return res


def _strength(r: float) -> str:
    r = abs(r)
    return "muy débil" if r < 0.2 else "débil" if r < 0.4 else "moderada" if r < 0.6 else "fuerte"


def trend_slope(monthly: pd.DataFrame, col: str = "tasa_cancelacion") -> float | None:
    m = monthly.dropna(subset=[col])
    if len(m) < 3:
        return None
    x = np.arange(len(m))
    return float(np.polyfit(x, m[col].to_numpy(), 1)[0])


def conclusions(df: pd.DataFrame, min_gestiones: int, rate_ok: bool = True) -> list[tuple[str, str]]:
    """Devuelve lista de (nivel, frase). nivel: 'alerta' | 'positivo' | 'info'."""
    out: list[tuple[str, str]] = []
    tot = mt.totals(df)
    if tot["gestionadas"] == 0:
        return [("info", "No hay registros con los filtros seleccionados.")]

    monthly = mt.monthly(df)
    if rate_ok:
        out.append(("info", f"La operación gestionó {fmt_int(tot['gestionadas'])} líneas con "
                            f"{fmt_int(tot['canceladas'])} cancelaciones: una tasa global de "
                            f"{fmt_pct(tot['tasa'])} ({fmt_pct(tot['tasa_finalizadas'])} sobre líneas finalizadas)."))
    # Evolución último mes
    if len(monthly) >= 2:
        last, prev = monthly.iloc[-1], monthly.iloc[-2]
        dv = last["cancelada_var_pct"]
        verbo = "aumentó" if last["cancelada"] > prev["cancelada"] else "disminuyó" if last["cancelada"] < prev["cancelada"] else "se mantuvo"
        nivel = "alerta" if verbo == "aumentó" else "positivo" if verbo == "disminuyó" else "info"
        out.append((nivel, f"El volumen de cancelaciones {verbo} en {last['mes']} respecto a {prev['mes']} "
                           f"({fmt_int(prev['cancelada'])} → {fmt_int(last['cancelada'])}; {fmt_pct(dv)})."))
        if rate_ok and last["tasa_var_pp"] == last["tasa_var_pp"]:
            pp = last["tasa_var_pp"]
            out.append(("alerta" if pp > 0 else "positivo",
                        f"La tasa de cancelación pasó de {fmt_pct(prev['tasa_cancelacion'])} a "
                        f"{fmt_pct(last['tasa_cancelacion'])} ({fmt_num(pp)} p.p.)."))
        if last["periodo"] == df["periodo"].max() and last["periodo"].to_period("M") == pd.Timestamp.today().to_period("M"):
            out.append(("info", f"{last['mes']} es el mes en curso: sus cifras son parciales y pueden cambiar."))
    slope = trend_slope(monthly)
    if rate_ok and slope is not None and abs(slope) >= 0.3:
        out.append(("alerta" if slope > 0 else "positivo",
                    f"Tendencia {'creciente' if slope > 0 else 'decreciente'} de la tasa de cancelación: "
                    f"{fmt_num(slope, 2)} p.p. por mes de media en el periodo analizado."))
    # Motivos
    mot = mt.motive_ranking(df)
    if not mot.empty:
        top = mot.iloc[0]
        out.append(("alerta", f"El motivo «{pretty(top['motivo'])}» representa el mayor porcentaje de "
                              f"cancelaciones: {fmt_pct(top['pct_sobre_cancelaciones'])} ({fmt_int(top['cancelaciones'])})."))
        conc = concentration(df)
        if conc.get("motivos_80"):
            out.append(("info", f"Existe una concentración significativa: {conc['motivos_80']} de "
                                f"{conc['motivos_total']} motivos explican el 80% de las cancelaciones."
                        if conc["motivos_80"] <= max(3, conc["motivos_total"] // 2) else
                        f"Las cancelaciones están repartidas: se necesitan {conc['motivos_80']} de "
                        f"{conc['motivos_total']} motivos para explicar el 80%."))
        l3 = mt.last_n_periods(df, 3)
        mm = mt.motive_by_month(df[df["periodo"].isin(l3)], l3)
        if "Var. peso (p.p.) 1º→último" in mm:
            up = mm.sort_values("Var. peso (p.p.) 1º→último", ascending=False).iloc[0]
            dn = mm.sort_values("Var. peso (p.p.) 1º→último").iloc[0]
            if up["Var. peso (p.p.) 1º→último"] > 1:
                out.append(("alerta", f"«{pretty(up['motivo'])}» es el motivo que más gana peso en los últimos meses "
                                      f"({fmt_num(up['Var. peso (p.p.) 1º→último'])} p.p.)."))
            if dn["Var. peso (p.p.) 1º→último"] < -1:
                out.append(("positivo", f"«{pretty(dn['motivo'])}» es el motivo que más reduce su peso "
                                        f"({fmt_num(dn['Var. peso (p.p.) 1º→último'])} p.p.)."))
    # Agentes
    agents = mt.agent_table(df, min_gestiones)
    if rate_ok:
        ok = agents[agents["muestra_suficiente"]]
        if not ok.empty:
            worst = ok.sort_values("tasa_cancelacion", ascending=False).iloc[0]
            out.append(("alerta", f"El agente {worst['agente']} presenta la tasa de cancelación más alta entre los "
                                  f"agentes con muestra suficiente: {fmt_pct(worst['tasa_cancelacion'])} "
                                  f"({fmt_num(worst['dif_vs_media_pp'])} p.p. sobre la media, "
                                  f"{fmt_int(worst['cancelada'])} de {fmt_int(worst['gestionada'])} gestiones)."))
            n_above = int(((ok["z_score"] > 2)).sum())
            if n_above:
                out.append(("alerta", f"{n_above} agente(s) tienen una tasa significativamente superior a la media "
                                      f"(desviación > 2σ). Ver la pestaña de análisis cuantitativo."))
        insuf = int((~agents["muestra_suficiente"]).sum())
        if insuf:
            out.append(("info", f"{insuf} agente(s) con menos de {min_gestiones} gestiones se excluyen del ranking "
                                f"por porcentaje por muestra insuficiente."))
    conc = concentration(df)
    if conc.get("top20_agentes_pct"):
        out.append(("info", f"El 20% de agentes con más cancelaciones ({conc['top20_agentes_n']} agentes) concentra el "
                            f"{fmt_pct(conc['top20_agentes_pct'])} de las cancelaciones; hay que leerlo junto a su volumen gestionado."))
    for c in correlations(df, agents):
        if c["spearman"] == c["spearman"]:
            out.append(("info", f"Correlación {_strength(c['spearman'])} ({fmt_num(c['spearman'], 2)}) entre "
                                f"{c['variables'].lower()} (n={c['n']}). Es descriptiva, no implica causalidad."))
    return out
