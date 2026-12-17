"""Pruebas del informe GTR, avisos y orquestador del bot (datos sintéticos)."""
import os
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gr_vodafone.bot import alerts, report  # noqa: E402
from gr_vodafone.bot.runner import BotRunner  # noqa: E402
from gr_vodafone.config import get_settings  # noqa: E402


def _excel(path: Path, n_canc: int):
    rows = []
    for mes, fecha in (("OCTUBRE", "2026-10-05"), ("NOVIEMBRE", "2026-11-05"), ("DICIEMBRE", "2026-12-03")):
        for i in range(40):
            estado = "CANCELADA" if i < n_canc else ("ABIERTA" if i % 7 == 0 else "CERRADA")
            rows.append({"MUESTRA BO": mes, "ESTADO OT": estado, "AGENTE DE VENTA": f"AGENTE {i % 4}",
                         "Id. Orden": f"{mes}{i}", "FECHA VENTA": pd.Timestamp(fecha),
                         "MOTIVO CANCELACION": "Contraoferta" if estado == "CANCELADA" else None,
                         "CAMPAÑA": "Partis Perú"})
    with pd.ExcelWriter(path) as w:
        pd.DataFrame(rows).to_excel(w, sheet_name="BASE DICIEMBRE", index=False)
    old = time.time() - 120
    os.utime(path, (old, old))


def test_runner_detecta_cambios_genera_informe_y_avisa(tmp_path, monkeypatch):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("INFORMES_DIR", str(tmp_path / "inf"))
    monkeypatch.delenv("S3_BUCKET", raising=False)
    sent = []
    monkeypatch.setattr(alerts, "dispatch", lambda subj, html, text, att: sent.append((subj, text, att)) or {"email": True})
    src = tmp_path / "src"
    src.mkdir()
    _excel(src / "BACKLOG VODAFONE_16122026.xlsx", n_canc=10)

    runner = BotRunner(get_settings(), src)
    r1 = runner.run()
    assert r1["estado"] == "actualizado" and Path(r1["informe"]).exists()
    assert "Primera carga" in sent[0][1]
    assert runner.run()["estado"] == "sin_cambios" and len(sent) == 1

    _excel(src / "BACKLOG VODAFONE_17122026.xlsx", n_canc=12)  # nuevo corte diario
    r3 = runner.run()
    assert r3["estado"] == "actualizado" and len(sent) == 2
    assert "+6 cancelaciones" in sent[1][1]  # 3 meses x 2 cancelaciones más
    assert all(p.exists() for p in sent[1][2])


def test_email_smtp(monkeypatch):
    calls = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            calls["host"] = host

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context=None):
            calls["tls"] = True

        def login(self, u, p):
            calls["login"] = u

        def send_message(self, msg):
            calls["to"] = msg["To"]

    monkeypatch.setattr(alerts.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setenv("SMTP_USER", "bot@test")
    monkeypatch.setenv("ALERTA_EMAIL_PARA", "jefe@test")
    assert alerts.send_email("s", "<p>h</p>", "t", [])
    assert calls == {"host": "smtp.test", "tls": True, "login": "bot@test", "to": "jefe@test"}


def test_html_informe():
    rep = report.GtrReport(pd.Timestamp("2026-12-17").to_pydatetime(), "17/12/2026", "ROJO", "Titular",
                           {"mes": "Diciembre 2026", "gestionadas": 10, "realizadas": 5, "canceladas": 4,
                            "pendientes": 1, "tasa": 40.0, "tasa_ref_3m": 30.0, "dif_pp": 10.0, "archivos": ["a.xlsx"]},
                           {}, {"T": pd.DataFrame({"x": [1]})}, [("alerta", "Algo <sube>")])
    h = report.to_html(rep)
    assert "Semáforo ROJO" in h and "&lt;sube&gt;" in h


def test_extensiones_reglas_skills_y_plantilla(tmp_path, monkeypatch):
    from gr_vodafone.analytics import metrics as mt
    from gr_vodafone.data import normalize as nz
    from gr_vodafone.extensions import manager as ext

    monkeypatch.setenv("EXTENSIONES_DIR", str(tmp_path))
    (tmp_path / "reglas.toml").write_text('''
[equivalencias.motivos]
"ARREPENTIDO" = "CANCELACION POR EL CLIENTE"
[[alerta]]
nombre = "Tasa alta"
metrica = "tasa"
operador = ">"
valor = 20
mensaje = "Tasa {valor}%"
''', encoding="utf-8")
    rules = ext.load_rules()
    assert nz.normalize_motivo(pd.Series(["Arrepentido"])).iloc[0] == "CANCELACION POR EL CLIENTE"
    df = mt.add_flags(pd.DataFrame({"periodo": pd.to_datetime(["2026-12-01"] * 4), "estado": ["CANCELADA", "CERRADA",
                                    "CERRADA", "CERRADA"], "motivo": ["X", None, None, None], "linea_negocio": "L",
                                    "agente": "A"}))
    res = ext.evaluate_alerts(rules, df)
    assert res.conclusiones == [("alerta", "Tasa 25,0%")]

    path = ext.create_skill("Mi analisis")
    assert path.exists()
    (tmp_path / "skills" / "rota.py").write_text("SKILL={}\ndef ejecutar(ctx):\n    raise ValueError('x')\n")
    df["tipo_linea"] = "VOZ"
    out = ext.run_skills(ext.Contexto(datos=df, mes_actual=df["periodo"].max()))
    assert "Mi analisis" in out.tablas and any("rota" in e for e in out.errores)
    nz.MOTIVO_EQUIVALENCIAS.pop("ARREPENTIDO", None)
