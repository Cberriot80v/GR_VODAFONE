"""Bot de alimentación del dashboard GR_VODAFONE.

Vigila la carpeta local (DATA_DIR, por defecto D:\\GR_VODAFONE) y sube al bucket de producción los
Excel nuevos o modificados. Configuración en el archivo .env (ver .env.example).

Uso:
    python scripts/bot_alimentacion.py            # vigila en bucle (cada BOT_INTERVALO_SEGUNDOS)
    python scripts/bot_alimentacion.py --una-vez  # un solo ciclo (para el Programador de tareas)
    python scripts/bot_alimentacion.py --simular  # valida y muestra qué subiría, sin subir nada
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gr_vodafone.bot.sync import FeederBot  # noqa: E402
from gr_vodafone.config import get_settings  # noqa: E402
from gr_vodafone.logging_setup import setup_logging  # noqa: E402


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Sincroniza D:\\GR_VODAFONE con el almacenamiento de producción")
    parser.add_argument("--carpeta", type=Path, default=settings.data_dir, help="Carpeta con los Excel")
    parser.add_argument("--una-vez", action="store_true", help="Ejecuta un solo ciclo y termina")
    parser.add_argument("--simular", action="store_true", help="No sube nada; solo valida y lista")
    parser.add_argument("--intervalo", type=int, default=int(os.getenv("BOT_INTERVALO_SEGUNDOS", "300")),
                        help="Segundos entre ciclos (por defecto 300)")
    args = parser.parse_args()

    setup_logging(settings.log_dir)
    bot = FeederBot(settings, args.carpeta, dry_run=args.simular)
    if args.una_vez or args.simular:
        res = bot.run_once()
        print(res.resumen())
        for name, err in res.rechazados.items():
            print(f"  RECHAZADO {name}: {err}")
        return 1 if res.rechazados else 0
    bot.run_forever(args.intervalo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
