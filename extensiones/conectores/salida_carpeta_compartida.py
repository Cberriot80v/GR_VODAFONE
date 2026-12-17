"""Conector de SALIDA: deja una copia del informe GTR en una carpeta compartida (red, OneDrive, SharePoint sincronizado).

Cambia DESTINO y pon "activo": True.
"""
import shutil
from pathlib import Path

CONECTOR = {"nombre": "Informe a carpeta compartida", "tipo": "salida", "activo": False,
            "descripcion": "Copia el HTML y el Excel del informe GTR a una carpeta compartida"}

DESTINO = Path(r"\\SERVIDOR\Compartido\GR_VODAFONE\Informes")


def ejecutar(ctx):
    DESTINO.mkdir(parents=True, exist_ok=True)
    for p in ctx.adjuntos:
        shutil.copy2(p, DESTINO / p.name)
