"""Canales de aviso del bot. Se activan con ALERTA_CANALES en el .env (separados por comas).

- ``email``: SMTP (Outlook/Office 365, Gmail con contraseña de aplicación, servidor corporativo).
- ``windows``: notificación emergente en el escritorio (sin configuración).
"""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
import subprocess
import sys
from email.message import EmailMessage
from pathlib import Path

log = logging.getLogger("gr_vodafone.alerts")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def channels() -> list[str]:
    return [c.strip().lower() for c in _env("ALERTA_CANALES", "windows,email").split(",") if c.strip()]


def send_email(subject: str, html_body: str, text_body: str, attachments: list[Path]) -> bool:
    host, to = _env("SMTP_HOST"), _env("ALERTA_EMAIL_PARA")
    if not host or not to:
        log.warning("Email no configurado (SMTP_HOST / ALERTA_EMAIL_PARA); se omite.")
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = _env("SMTP_FROM") or _env("SMTP_USER")
    msg["To"] = to
    if _env("ALERTA_EMAIL_CC"):
        msg["Cc"] = _env("ALERTA_EMAIL_CC")
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    for p in attachments:
        if p and p.exists():
            sub = "html" if p.suffix == ".html" else "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            maintype = "text" if p.suffix == ".html" else "application"
            msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=sub, filename=p.name)
    port = int(_env("SMTP_PORT", "587"))
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=30) as s:
                s.login(_env("SMTP_USER"), _env("SMTP_PASSWORD"))
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=30) as s:
                s.starttls(context=ssl.create_default_context())
                if _env("SMTP_USER"):
                    s.login(_env("SMTP_USER"), _env("SMTP_PASSWORD"))
                s.send_message(msg)
        log.info("Email enviado a %s", to)
        return True
    except Exception:
        log.exception("No se pudo enviar el email")
        return False


def notify_windows(title: str, text: str, open_path: Path | None = None) -> bool:
    if not sys.platform.startswith("win"):
        return False
    safe_t = title.replace("'", "''")
    safe_x = text.replace("'", "''")[:240]
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        f"$x=$t.GetElementsByTagName('text');$x.Item(0).AppendChild($t.CreateTextNode('{safe_t}'))>$null;"
        f"$x.Item(1).AppendChild($t.CreateTextNode('{safe_x}'))>$null;"
        "$n=[Windows.UI.Notifications.ToastNotification]::new($t);"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('GR_VODAFONE Bot').Show($n)"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                       check=False, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except Exception:
        log.exception("No se pudo mostrar la notificación de Windows")
        return False


def dispatch(subject: str, html_body: str, text_body: str, attachments: list[Path]) -> dict[str, bool]:
    res = {}
    for ch in channels():
        if ch == "email":
            res[ch] = send_email(subject, html_body, text_body, attachments)
        elif ch == "windows":
            res[ch] = notify_windows(subject, text_body.splitlines()[1] if "\n" in text_body else text_body)
        else:
            log.warning("Canal de alerta desconocido: %s", ch)
    return res
