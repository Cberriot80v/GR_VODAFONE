"""Pruebas del seguimiento de pedidos pendientes (datos sintéticos)."""
import os
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gr_vodafone.bot import alerts, report, seguimiento as sg  # noqa: E402
from gr_vodafone.bot.runner import BotRunner  # noqa: E402
from gr_vodafone.config import get_settings  # noqa: E402

CORTE = pd.Timestamp("2026-12-20")


def _df(filas):
    base = {"esquema": "V", "orden_hoja": 202612, "estado": "ABIERTA", "linea_negocio": "LOWI", "agente": "ANA",
            "coordinador": None, "fecha_venta": pd.Timestamp("2026-12-15")}
    rows = [{**base, "id_orden": str(i), "clave_linea": f"k{i}", **f} for i, f in enumerate(filas)]
    return pd.DataFrame(rows)


def test_situacion_y_limites_del_plazo():
    dias = lambda n: CORTE - pd.Timedelta(days=n)  # noqa: E731
    p = sg.pedidos_pendientes(_df([{"fecha_venta": dias(24)}, {"fecha_venta": dias(25)}, {"fecha_venta": dias(30)},
                                   {"fecha_venta": dias(31)}, {"fecha_venta": pd.NaT}, {"estado": "CERRADA"}]), CORTE)
    s = p.set_index("Pedido")["Situación"].to_dict()
    assert s == {"0": sg.EN_PLAZO, "1": sg.PRONTO, "2": sg.PRONTO, "3": sg.FUERA, "4": sg.SIN_FECHA}
    assert p["Pedido"].iloc[0] == "3"


def test_agrupa_lineas_y_no_mezcla_pedidos_sin_id():
    p = sg.pedidos_pendientes(_df([{"id_orden": "A"}, {"id_orden": "A"}, {"id_orden": "nan"}, {"id_orden": "None"}]), CORTE)
    assert len(p) == 3
    assert p.set_index("Pedido").loc["A", "Líneas abiertas"] == 2


def test_linea_cerrada_en_hoja_posterior_no_sigue_pendiente():
    df = _df([{"clave_linea": "x", "orden_hoja": 202611}, {"clave_linea": "x", "estado": "CERRADA"}])
    assert sg.pedidos_pendientes(df, CORTE).empty


def test_plazo_por_linea_de_negocio():
    df = _df([{"linea_negocio": "LOWI"}, {"linea_negocio": "VODAFONE CARTERA"}])
    p = sg.pedidos_pendientes(df, CORTE, {"plazos_dias": {"LOWI": 3, "DEFECTO": 60}})
    assert p.set_index("Línea de negocio")["Situación"].to_dict() == {"LOWI": sg.FUERA, "VODAFONE CARTERA": sg.EN_PLAZO}


def test_archivo_por_agente(tmp_path):
    p = sg.pedidos_pendientes(_df([{"agente": "ANA"}, {"agente": "LUIS / BO"}, {"agente": "LUIS : BO"}]), CORTE)
    rutas = sg.guardar_por_agente(p, tmp_path / "x", "20/12/2026")
    assert len({r.name.lower() for r in rutas}) == 3 and all(r.exists() for r in rutas)
    d = pd.read_excel(tmp_path / "x" / "ANA.xlsx", sheet_name="Pedidos pendientes")
    assert d["Agente"].tolist() == ["ANA"]


def test_html_limita_filas():
    h = report._table_html(pd.DataFrame({"x": range(60)}))
    assert h.count("<tr>") == 51 and "50 de 60" in h


def test_bot_completo_incluye_seguimiento(tmp_path, monkeypatch):
    for k, v in (("CACHE_DIR", "cache"), ("LOG_DIR", "logs"), ("INFORMES_DIR", "inf")):
        monkeypatch.setenv(k, str(tmp_path / v))
    monkeypatch.delenv("S3_BUCKET", raising=False)
    sent = []
    monkeypatch.setattr(alerts, "dispatch", lambda s, h, t, a: sent.append((h, t, a)) or {})
    src = tmp_path / "src"
    src.mkdir()
    f = src / "BACKLOG VODAFONE_16122026.xlsx"
    pd.DataFrame([{"MUESTRA BO": m, "ESTADO OT": e, "AGENTE DE VENTA": a, "Id. Orden": i, "FECHA VENTA": pd.Timestamp(d),
                   "CAMPAÑA": "Partis"} for m, e, a, i, d in [
        ("OCTUBRE", "ABIERTA", "ANA", "P1", "2026-10-05"), ("DICIEMBRE", "ABIERTA", "LUIS", "P2", "2026-12-15"),
        ("DICIEMBRE", "CERRADA", "LUIS", "P3", "2026-12-15"),
    ]]).to_excel(f, sheet_name="BASE DICIEMBRE", index=False)
    os.utime(f, (time.time() - 120,) * 2)
    r = BotRunner(get_settings(), src).run()
    html, texto, adjuntos = sent[0]
    assert r["archivos_agente"] == 2 and "Fuera de plazo: 1" in texto and "Pedidos por agente" in html
    assert not any("Seguimiento de pedidos:" in x for x in html.splitlines())
    hojas = pd.read_excel(adjuntos[1], sheet_name=None)
    assert hojas["Pedidos pendientes (detalle)"]["Pedido"].tolist() == ["P1", "P2"]
    assert len(adjuntos) == 2
