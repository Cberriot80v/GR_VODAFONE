"""Conector de SALIDA: publica el resumen en un canal de Microsoft Teams (webhook entrante / Workflows).

Pon la URL del webhook en .env como TEAMS_WEBHOOK_URL y "activo": True.
"""
import json
import os
import urllib.request

CONECTOR = {"nombre": "Resumen a Teams", "tipo": "salida", "activo": False,
            "descripcion": "Envía el resumen del GTR a un canal de Teams"}


def ejecutar(ctx):
    url = os.getenv("TEAMS_WEBHOOK_URL")
    if not url:
        raise RuntimeError("Falta TEAMS_WEBHOOK_URL en .env")
    body = json.dumps({"text": f"**{ctx.asunto}**\n\n" + (ctx.resumen_texto or "").replace("\n", "\n\n")}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30)
