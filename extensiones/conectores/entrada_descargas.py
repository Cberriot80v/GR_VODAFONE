"""Conector de ENTRADA: trae los Excel de seguimiento desde la carpeta Descargas.

Útil si los Excel te llegan por correo o portal y se guardan en Descargas: el bot los mueve a
D:\\GR_VODAFONE antes de analizar. Actívalo poniendo "activo": True.
"""
import shutil
from pathlib import Path

CONECTOR = {"nombre": "Excel desde Descargas", "tipo": "entrada", "activo": False,
            "descripcion": "Copia SEGUIMIENTO BACKLOG*.xlsx de Descargas a la carpeta de datos"}

ORIGEN = Path.home() / "Downloads"
PATRON = "SEGUIMIENTO BACKLOG*.xlsx"


def ejecutar(ctx):
    for f in ORIGEN.glob(PATRON):
        destino = ctx.carpeta_datos / f.name
        if not destino.exists() or f.stat().st_mtime > destino.stat().st_mtime:
            shutil.copy2(f, destino)
            ctx.log.info("Copiado %s a %s", f.name, ctx.carpeta_datos)
