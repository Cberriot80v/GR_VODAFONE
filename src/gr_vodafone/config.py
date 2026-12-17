"""Configuración centralizada.

Prioridad de lectura: variables de entorno > st.secrets > valores por defecto.
Así el mismo código funciona en local (.env) y en producción (secrets de la nube).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # python-dotenv es opcional en producción
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _secret(name: str, default=None):
    """Lee primero del entorno y después de st.secrets (si existe)."""
    value = os.getenv(name)
    if value not in (None, ""):
        return value
    try:
        import streamlit as st

        if name in st.secrets:
            return st.secrets[name]
    except Exception:  # sin secrets.toml o fuera de Streamlit
        pass
    return default


@dataclass(frozen=True)
class Settings:
    app_env: str
    data_source: str
    data_dir: Path
    min_gestiones_agente: int
    password_sha256: str | None
    s3_bucket: str | None
    s3_prefix: str
    s3_endpoint_url: str | None
    log_dir: Path
    cache_dir: Path

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


def get_settings() -> Settings:
    default_dir = r"D:\GR_VODAFONE" if os.name == "nt" else str(PROJECT_ROOT / "data")
    return Settings(
        app_env=str(_secret("APP_ENV", "development")),
        data_source=str(_secret("DATA_SOURCE", "local")).lower(),
        data_dir=Path(str(_secret("DATA_DIR", default_dir))),
        min_gestiones_agente=int(_secret("MIN_GESTIONES_AGENTE", 30)),
        password_sha256=(_secret("DASHBOARD_PASSWORD_SHA256") or None),
        s3_bucket=_secret("S3_BUCKET"),
        s3_prefix=str(_secret("S3_PREFIX", "gr_vodafone/")),
        s3_endpoint_url=_secret("S3_ENDPOINT_URL") or None,
        log_dir=Path(str(_secret("LOG_DIR", PROJECT_ROOT / "logs"))),
        cache_dir=Path(str(_secret("CACHE_DIR", PROJECT_ROOT / ".cache"))),
    )
