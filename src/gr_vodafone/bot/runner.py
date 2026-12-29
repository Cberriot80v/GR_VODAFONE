"""Orquestador del bot: detectar cambios → (subir) → analizar → informar → avisar.

Pensado para ejecutarse desde el Programador de tareas de Windows en segundo plano.
Si no hay Excel nuevos o modificados, termina en silencio (solo deja traza en logs/bot.log).
"""
from __future__ import annotations

import json
import logging
import os
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd

from ..config import PROJECT_ROOT, Settings
from ..data.loader import load_all
from ..data.sources import _is_excel, latest_per_family, list_local
from ..export.excel import to_excel_bytes
from ..extensions import manager as ext
from . import alerts, report, seguimiento
from .sync import STABLE_SECONDS, FeederBot, _sha256

log = logging.getLogger("gr_vodafone.bot.runner")


@contextmanager
def single_instance(lock: Path, max_age: int = 3600):
    """Evita dos ejecuciones simultáneas (p. ej. tarea programada + doble clic)."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists() and time.time() - lock.stat().st_mtime < max_age:
        raise RuntimeError("Ya hay una ejecución del bot en curso.")
    lock.write_text(str(os.getpid()))
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


class BotRunner:
    def __init__(self, settings: Settings, source_dir: Path):
        self.settings = settings
        self.source_dir = source_dir
        self.state_path = settings.cache_dir / "bot_analisis.json"
        self.reports_dir = Path(os.getenv("INFORMES_DIR", str(PROJECT_ROOT / "informes")))

    def _state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, state: dict) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

    def _current_hashes(self) -> dict[str, str] | None:
        """Huella de los Excel estables. None si alguno se está copiando todavía."""
        hashes = {}
        for p in sorted(self.source_dir.iterdir()):
            if p.is_file() and _is_excel(p.name):
                if time.time() - p.stat().st_mtime < STABLE_SECONDS:
                    return None
                hashes[p.name] = _sha256(p)
        return hashes

    def run(self, force: bool = False, notify: bool = True) -> dict:
        with single_instance(self.settings.cache_dir / "bot.lock"):
            return self._run(force, notify)

    def _run(self, force: bool, notify: bool) -> dict:
        if not self.source_dir.exists():
            raise RuntimeError(f"La carpeta de origen no existe: {self.source_dir}")
        rules = ext.load_rules()
        ext_errors = ext.run_connectors("entrada", ext.Contexto(carpeta_datos=self.source_dir, config=rules.get("config", {})))
        hashes = self._current_hashes()
        if hashes is None:
            log.info("Hay archivos copiándose; se reintentará en la siguiente ejecución.")
            return {"estado": "esperando"}
        state = self._state()
        if not force and hashes == state.get("huellas"):
            log.info("Sin cambios en %s desde %s.", self.source_dir, state.get("ultima_actualizacion"))
            return {"estado": "sin_cambios"}
        if not hashes:
            log.warning("No hay Excel en %s.", self.source_dir)
            return {"estado": "sin_archivos"}

        resultado = {"estado": "actualizado"}
        # 1) Producción: subir al bucket si está configurado
        if self.settings.s3_bucket:
            sync = FeederBot(self.settings, self.source_dir).run_once()
            resultado["subida"] = sync.resumen()
            if sync.rechazados:
                resultado["rechazados"] = sync.rechazados

        # 2) Análisis con los datos locales (solo el corte más reciente de cada backlog)
        files = list_local(self.source_dir)
        vigentes, _ = latest_per_family(files)
        load = load_all(files)
        if load.data.empty:
            raise RuntimeError("Los Excel no contienen hojas de detalle válidas: " + "; ".join(load.errors))
        rep, snap = report.build(load.data, self.settings.min_gestiones_agente, state.get("snapshot"),
                                 [f.name for f in vigentes])

        # 2b) Lo aprendido: reglas.toml + skills
        from ..analytics import metrics as mt

        flagged = mt.add_flags(load.data)
        ctx = ext.Contexto(datos=flagged, mes_actual=flagged["periodo"].max(), carpeta_datos=self.source_dir,
                           config=rules.get("config", {}))
        reglas = ext.evaluate_alerts(rules, flagged)
        skills = ext.run_skills(ctx)
        rep.conclusiones = reglas.conclusiones + rep.conclusiones + skills.conclusiones
        rep.tablas.update(reglas.tablas)
        rep.tablas.update(skills.tablas)
        ext_errors += reglas.errores + skills.errores

        # 2c) Seguimiento de pedidos pendientes. Si falla, el informe GTR sale igualmente.
        pedidos = None
        try:
            # Una fecha de venta futura mal escrita no debe poner todos los pedidos fuera de plazo
            corte = min(flagged["fecha_venta"].max(), pd.Timestamp.today()).normalize()
            pedidos = seguimiento.pedidos_pendientes(flagged, corte, rules.get("config"))
            rep.conclusiones = seguimiento.conclusiones(pedidos) + rep.conclusiones
            rep.tablas = {**seguimiento.tablas(pedidos), **rep.tablas}
        except Exception as exc:
            log.exception("Falló el seguimiento de pedidos")
            ext_errors.append(f"Seguimiento de pedidos: {exc}")
        if ext_errors:
            rep.tablas["Avisos de extensiones"] = __import__("pandas").DataFrame({"Error": ext_errors})

        # 3) Guardar informe (HTML + Excel)
        out = self.reports_dir / datetime.now().strftime("%Y%m%d_%H%M")
        out.mkdir(parents=True, exist_ok=True)
        html_path = out / f"GTR_GR_VODAFONE_{datetime.now():%Y%m%d_%H%M}.html"
        xlsx_path = out / f"GTR_GR_VODAFONE_{datetime.now():%Y%m%d_%H%M}.xlsx"
        html_body = report.to_html(rep)
        html_path.write_text(html_body, encoding="utf-8")
        sheets = {name[:31]: df for name, df in rep.tablas.items() if df is not None and not df.empty}
        sheets["Conclusiones"] = __import__("pandas").DataFrame(rep.conclusiones, columns=["nivel", "conclusion"])
        xlsx_path.write_bytes(to_excel_bytes(sheets, {"Corte": rep.corte, "Semáforo": rep.semaforo}))
        if pedidos is not None:
            try:
                resultado["archivos_agente"] = len(seguimiento.guardar_por_agente(pedidos, out / "por_agente", rep.corte))
            except OSError as exc:
                log.exception("No se pudieron guardar los Excel por agente")
                resultado["error_por_agente"] = str(exc)
        resultado.update(informe=str(html_path), semaforo=rep.semaforo, errores_lectura=load.errors)
        log.info("Informe GTR generado: %s (semáforo %s)", html_path, rep.semaforo)

        # 4) Avisos
        if notify:
            subject = f"[GR_VODAFONE] Datos actualizados {rep.corte} · semáforo {rep.semaforo}"
            text = report.to_text(rep)
            if resultado.get("rechazados"):
                text += "\nArchivos rechazados: " + "; ".join(f"{k}: {v}" for k, v in resultado["rechazados"].items())
            resultado["avisos"] = alerts.dispatch(subject, html_body, text, [html_path, xlsx_path])
            out_errors = ext.run_connectors("salida", ext.Contexto(
                datos=flagged, carpeta_datos=self.source_dir, informe_html=html_body, asunto=subject,
                resumen_texto=text, adjuntos=[html_path, xlsx_path], config=rules.get("config", {})))
            if out_errors:
                resultado["errores_conectores"] = out_errors

        state.update(huellas=hashes, snapshot=snap, ultima_actualizacion=datetime.now().isoformat(timespec="seconds"),
                     ultimo_informe=str(html_path))
        self._save(state)
        return resultado


def notify_error(exc: Exception) -> None:
    """Aviso de fallo para que una caída del bot no pase desapercibida."""
    msg = f"El bot de GR_VODAFONE ha fallado: {exc}. Revisa logs\\bot.log."
    alerts.dispatch("[GR_VODAFONE] ERROR del bot de actualización", f"<p>{msg}</p>", msg, [])
