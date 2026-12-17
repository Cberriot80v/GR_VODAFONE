"""Genera el hash SHA-256 de la contraseña del dashboard.

Uso: python scripts/hash_password.py
Copia el resultado en DASHBOARD_PASSWORD_SHA256 (.env o secrets de Streamlit).
"""
import getpass
import hashlib

pwd = getpass.getpass("Nueva contraseña del dashboard: ")
if pwd != getpass.getpass("Repite la contraseña: "):
    raise SystemExit("Las contraseñas no coinciden.")
print(hashlib.sha256(pwd.encode("utf-8")).hexdigest())
