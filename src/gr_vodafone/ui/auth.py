"""Protección de acceso por contraseña (hash SHA-256 guardado en secretos)."""
from __future__ import annotations

import hashlib
import hmac
import logging

import streamlit as st

from ..config import Settings

log = logging.getLogger("gr_vodafone.auth")


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def require_login(settings: Settings) -> bool:
    """Devuelve True si el usuario puede ver el dashboard."""
    if st.session_state.get("auth_ok"):
        return True
    if not settings.password_sha256:
        if settings.is_production:
            st.error("Acceso bloqueado: falta configurar DASHBOARD_PASSWORD_SHA256 en los secretos de producción.")
            return False
        st.sidebar.warning("Modo desarrollo: acceso sin contraseña (configura DASHBOARD_PASSWORD_SHA256).")
        return True

    st.markdown("### 🔒 Acceso restringido · GR_VODAFONE")
    with st.form("login"):
        pwd = st.text_input("Contraseña", type="password")
        ok = st.form_submit_button("Entrar", type="primary")
    if ok:
        if hmac.compare_digest(hash_password(pwd), str(settings.password_sha256).lower()):
            st.session_state["auth_ok"] = True
            log.info("Inicio de sesión correcto")
            st.rerun()
        else:
            log.warning("Intento de acceso fallido")
            st.error("Contraseña incorrecta.")
    return False
