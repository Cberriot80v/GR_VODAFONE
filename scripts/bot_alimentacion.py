"""Bot de alimentación y análisis GTR del dashboard GR_VODAFONE.

Lee los Excel de la carpeta local (DATA_DIR, por defecto D:\\GR_VODAFONE). Cuando detecta archivos nuevos
o modificados:
  1. los sube al bucket de producción (si S3_BUCKET está configurado),
  2. genera un informe GTR (HTML + Excel) en la carpeta informes/,
  3. envía el aviso por email (y notificación de Windows) con el análisis.
Configuración en .env (ver .env.example).

Uso:
    python scripts/bot_alimentacion.py               # una ejecución (lo que usa la tarea programada)
    python scripts/bot_alimentacion.py --forzar      # genera informe y aviso aunque no haya cambios
    python scripts/bot_alimentacion.py --sin-aviso   # genera informe sin enviar avisos
    python scripts/bot_alimentacion.py --bucle       # se queda vigilando (cada BOT_INTERVALO_SEGUNDOS)
    python scripts/bot_alimentacion.py --simular     # valida los Excel sin subir ni avisar
"""
import argparse
import logging
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gr_vodafone.bot.runner import BotRunner, notify_error  # noqa: E402
from gr_vodafone.bot.sync import FeederBot  # noqa: E402
from gr_vodafone.config import get_settings  # noqa: E402
from gr_vodafone.logging_setup import setup_logging  # noqa: E402


def main() -> int:
    settings = get_settings()
    p = argparse.ArgumentParser(description="Bot de actualización y análisis GTR GR_VODAFONE")
    p.add_argument("--carpeta", type=Path, default=settings.data_dir)
    p.add_argument("--forzar", action="store_true")
    p.add_argument("--sin-aviso", action="store_true")
    p.add_argument("--bucle", action="store_true")
    p.add_argument("--simular", action="store_true")
    p.add_argument("--probar-email", action="store_true", help="Envía un email de prueba y termina")
    p.add_argument("--extensiones", action="store_true", help="Lista skills, conectores y reglas")
    p.add_argument("--nueva-skill", metavar="NOMBRE", help="Crea una skill nueva desde plantilla")
    p.add_argument("--intervalo", type=int, default=int(os.getenv("BOT_INTERVALO_SEGUNDOS", "300")))
    a = p.parse_args()

    setup_logging(settings.log_dir)
    log = logging.getLogger("gr_vodafone.bot")
    if a.extensiones or a.nueva_skill:
        import pandas as pd

        from gr_vodafone.extensions import manager as ext

        if a.nueva_skill:
            path = ext.create_skill(a.nueva_skill)
            print(f"Skill creada: {path}\nEdítala y se ejecutará en la próxima actualización.")
            return 0
        inv = ext.inventory()
        with pd.option_context("display.max_colwidth", 60, "display.width", 200):
            print(inv.to_string(index=False) if not inv.empty else "No hay extensiones.")
        return 0
    if a.probar_email:
        from gr_vodafone.bot import alerts

        ok = alerts.send_email("[GR_VODAFONE] Prueba de aviso del bot",
                               "<p>Si lees esto, el bot puede enviarte los informes GTR.</p>",
                               "Si lees esto, el bot puede enviarte los informes GTR.", [])
        print("Email enviado correctamente" if ok else "No se pudo enviar: revisa SMTP_* y ALERTA_EMAIL_PARA en .env y logs/bot.log")
        return 0 if ok else 1
    if a.simular:
        r = FeederBot(settings, a.carpeta, dry_run=True).run_once()
        print(r.resumen())
        for name, err in r.rechazados.items():
            print(f"  RECHAZADO {name}: {err}")
        return 1 if r.rechazados else 0

    runner = BotRunner(settings, a.carpeta)
    while True:
        try:
            res = runner.run(force=a.forzar, notify=not a.sin_aviso)
            log.info("Resultado: %s", res)
            print(res)
        except Exception as exc:
            log.exception("Fallo del bot")
            if "en curso" not in str(exc):
                notify_error(exc)
            if not a.bucle:
                return 1
        if not a.bucle:
            return 0
        a.forzar = False
        time.sleep(a.intervalo)


if __name__ == "__main__":
    raise SystemExit(main())
