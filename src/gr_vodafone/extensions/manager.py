"""Sistema de extensiones: lo que le "enseñas" al bot sin tocar el código principal.

Estructura (carpeta ``extensiones/`` en la raíz del proyecto, configurable con EXTENSIONES_DIR):

    extensiones/
    ├── reglas.toml        # Sin programar: equivalencias nuevas y alertas por umbral
    ├── skills/            # Nuevos análisis (un .py por skill)
    └── conectores/        # Nuevas entradas de datos o salidas de informes (un .py por conector)

Skill (``skills/mi_skill.py``)::

    SKILL = {"nombre": "Mi análisis", "descripcion": "...", "activo": True}
    def ejecutar(ctx):            # ctx: Contexto
        return {"tablas": {"Título": dataframe}, "conclusiones": [("alerta", "texto")]}

Conector (``conectores/mi_conector.py``)::

    CONECTOR = {"nombre": "...", "tipo": "entrada" | "salida", "activo": True}
    def ejecutar(ctx):            # entrada: trae archivos a ctx.carpeta_datos · salida: usa ctx.informe_html, ctx.adjuntos

Cada extensión se ejecuta aislada: si falla, se registra en el log y en el informe, y el resto sigue.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import operator
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

import pandas as pd

from ..analytics import metrics as mt
from ..config import PROJECT_ROOT
from ..data import normalize as nz

log = logging.getLogger("gr_vodafone.extensiones")

OPS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le, "==": operator.eq}


def ext_dir() -> Path:
    return Path(os.getenv("EXTENSIONES_DIR", str(PROJECT_ROOT / "extensiones")))


@dataclass
class Contexto:
    """Lo que recibe cada skill o conector."""
    datos: pd.DataFrame | None = None          # líneas consolidadas con indicadores (gestionada, cancelada...)
    mes_actual: pd.Timestamp | None = None
    carpeta_datos: Path | None = None
    informe_html: str | None = None
    asunto: str | None = None
    resumen_texto: str | None = None
    adjuntos: list[Path] = field(default_factory=list)
    config: dict = field(default_factory=dict)  # sección [config] de reglas.toml
    mt = mt                                     # funciones de métricas reutilizables
    log: logging.Logger = log


@dataclass
class Resultado:
    tablas: dict[str, pd.DataFrame] = field(default_factory=dict)
    conclusiones: list[tuple[str, str]] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ reglas sin código
def load_rules() -> dict:
    path = ext_dir() / "reglas.toml"
    if not path.exists():
        return {}
    try:
        rules = tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        log.error("reglas.toml no es válido: %s", exc)
        return {"_error": str(exc)}
    eq = rules.get("equivalencias", {})
    nz.register_equivalences(eq.get("motivos"), eq.get("agentes"))
    log.info("Reglas cargadas: %d equivalencias de motivo, %d de agente, %d alertas",
             len(eq.get("motivos", {})), len(eq.get("agentes", {})), len(rules.get("alerta", [])))
    return rules


def _metric(df: pd.DataFrame, regla: dict) -> float | None:
    d = df
    if regla.get("linea_negocio"):
        d = d[d["linea_negocio"] == nz.clean_text(regla["linea_negocio"])]
    if regla.get("agente"):
        d = d[d["agente"] == nz._agent_key(regla["agente"])]
    t = mt.totals(d)
    m = regla.get("metrica", "tasa")
    if m == "pct_motivo":
        canc = d[d["cancelada"] == 1]
        if canc.empty:
            return None
        return float((canc["motivo"] == nz.clean_text(regla.get("motivo", ""))).mean() * 100)
    if m == "cancelaciones_motivo":
        return float(((d["cancelada"] == 1) & (d["motivo"] == nz.clean_text(regla.get("motivo", "")))).sum())
    return {"tasa": t["tasa"], "cancelaciones": t["canceladas"], "pendientes": t["pendientes"],
            "realizadas": t["realizadas"], "gestionadas": t["gestionadas"]}.get(m)


def evaluate_alerts(rules: dict, df: pd.DataFrame) -> Resultado:
    """Evalúa las [[alerta]] de reglas.toml sobre el mes en curso (o 'periodo = "ultimos3"')."""
    res = Resultado()
    if df is None or df.empty:
        return res
    periods = sorted(df["periodo"].unique())
    filas = []
    for r in rules.get("alerta", []):
        if not r.get("activo", True):
            continue
        try:
            scope = df[df["periodo"].isin(periods[-3:])] if r.get("periodo") == "ultimos3" else df[df["periodo"] == periods[-1]]
            val = _metric(scope, r)
            op = OPS[r.get("operador", ">")]
            disparada = val is not None and val == val and op(val, float(r["valor"]))
            filas.append({"Regla": r.get("nombre", "sin nombre"),
                          "Valor actual": "n/d" if val is None or val != val else f"{val:,.1f}".replace(",", "X").replace(".", ",").replace("X", "."),
                          "Condición":
                          f"{r.get('operador', '>')} {r['valor']}", "Disparada": "SÍ" if disparada else "no"})
            if disparada:
                texto = r.get("mensaje", r.get("nombre", "Regla disparada")).replace(
                    "{valor}", f"{int(val)}" if float(val).is_integer() else f"{val:.1f}".replace(".", ","))
                res.conclusiones.append((r.get("nivel", "alerta"), texto))
        except Exception as exc:
            res.errores.append(f"Regla '{r.get('nombre')}': {exc}")
    if filas:
        res.tablas["Reglas personalizadas (reglas.toml)"] = pd.DataFrame(filas)
    return res


# ------------------------------------------------------------------ skills y conectores en Python
def _load_module(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"ext_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def discover(kind: str) -> list[tuple[Path, dict, ModuleType | None, str | None]]:
    """Lista (ruta, metadatos, módulo, error) de skills o conectores."""
    folder = ext_dir() / kind
    out = []
    if not folder.exists():
        return out
    attr = "SKILL" if kind == "skills" else "CONECTOR"
    for p in sorted(folder.glob("*.py")):
        if p.name.startswith("_"):
            continue
        try:
            mod = _load_module(p)
            meta = dict(getattr(mod, attr, {}))
            meta.setdefault("nombre", p.stem)
            meta.setdefault("activo", True)
            if not hasattr(mod, "ejecutar"):
                raise AttributeError("falta la función ejecutar(ctx)")
            out.append((p, meta, mod, None))
        except Exception as exc:
            log.exception("No se pudo cargar %s", p.name)
            out.append((p, {"nombre": p.stem, "activo": False}, None, str(exc)))
    return out


def run_skills(ctx: Contexto) -> Resultado:
    res = Resultado()
    for path, meta, mod, err in discover("skills"):
        if err:
            res.errores.append(f"Skill {path.name}: {err}")
            continue
        if not meta.get("activo"):
            continue
        try:
            out = mod.ejecutar(ctx) or {}
            for k, v in (out.get("tablas") or {}).items():
                res.tablas[f"{k}"] = v
            res.conclusiones.extend(out.get("conclusiones") or [])
            log.info("Skill '%s' ejecutada", meta["nombre"])
        except Exception as exc:
            log.exception("Skill %s falló", path.name)
            res.errores.append(f"Skill '{meta['nombre']}': {exc}")
    return res


def run_connectors(tipo: str, ctx: Contexto) -> list[str]:
    errores = []
    for path, meta, mod, err in discover("conectores"):
        if err:
            errores.append(f"Conector {path.name}: {err}")
            continue
        if not meta.get("activo") or meta.get("tipo") != tipo:
            continue
        try:
            mod.ejecutar(ctx)
            log.info("Conector de %s '%s' ejecutado", tipo, meta["nombre"])
        except Exception as exc:
            log.exception("Conector %s falló", path.name)
            errores.append(f"Conector '{meta['nombre']}': {exc}")
    return errores


def inventory() -> pd.DataFrame:
    rows = []
    for kind in ("skills", "conectores"):
        for path, meta, _, err in discover(kind):
            rows.append({"Tipo": "Skill" if kind == "skills" else f"Conector ({meta.get('tipo', '?')})",
                         "Nombre": meta.get("nombre"), "Archivo": path.name,
                         "Activo": "sí" if meta.get("activo") and not err else "no",
                         "Descripción": meta.get("descripcion", ""), "Error": err or ""})
    rules = load_rules()
    for r in rules.get("alerta", []):
        rows.append({"Tipo": "Regla (reglas.toml)", "Nombre": r.get("nombre"), "Archivo": "reglas.toml",
                     "Activo": "sí" if r.get("activo", True) else "no", "Descripción": r.get("mensaje", ""), "Error": ""})
    return pd.DataFrame(rows)


SKILL_TEMPLATE = '''"""Skill: {nombre}

Describe aquí qué aprende o analiza esta skill. Se ejecuta en cada actualización del bot y su resultado
se añade al informe GTR y al email. Pon "activo": False para desactivarla.
"""

SKILL = {{"nombre": "{nombre}", "descripcion": "Qué hace esta skill", "activo": True}}


def ejecutar(ctx):
    df = ctx.datos                                  # una fila por línea; columnas útiles:
    # periodo, linea_negocio, campana, agente, coordinador, estado, motivo, submotivo,
    # tipo_linea, producto, fecha_venta, gestionada, realizada, cancelada, pendiente
    mes = df[df["periodo"] == ctx.mes_actual]

    tabla = (mes.groupby("tipo_linea")[["gestionada", "cancelada"]].sum()
             .assign(tasa=lambda t: t["cancelada"] / t["gestionada"] * 100)
             .sort_values("tasa", ascending=False).reset_index())

    conclusiones = []
    if not tabla.empty and tabla["tasa"].iloc[0] > 40:
        conclusiones.append(("alerta", f"{{tabla['tipo_linea'].iloc[0]}} supera el 40% de cancelación este mes."))

    return {{"tablas": {{"{nombre}": tabla}}, "conclusiones": conclusiones}}
'''


def create_skill(nombre: str) -> Path:
    folder = ext_dir() / "skills"
    folder.mkdir(parents=True, exist_ok=True)
    slug = nz.clean_text(nombre).lower().replace(" ", "_")
    path = folder / f"{slug}.py"
    if path.exists():
        raise FileExistsError(f"Ya existe {path}")
    path.write_text(SKILL_TEMPLATE.format(nombre=nombre), encoding="utf-8")
    return path
