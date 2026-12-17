"""Pruebas unitarias con datos sintéticos mínimos (no se usan datos reales en el repositorio)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gr_vodafone.analytics import insights as ins  # noqa: E402
from gr_vodafone.analytics import metrics as mt  # noqa: E402
from gr_vodafone.data import normalize as nz  # noqa: E402
from gr_vodafone.data.loader import _deduplicate  # noqa: E402


def _df(rows):
    return pd.DataFrame(rows, columns=["periodo", "agente", "estado", "motivo"]).assign(
        periodo=lambda d: pd.to_datetime(d["periodo"]), tipo_linea="VOZ", linea_negocio="X", coordinador="C",
        estado_recupero=None, submotivo=None)


def test_normalizacion():
    assert nz.clean_text("  Cancelación  administrativa ") == "CANCELACION ADMINISTRATIVA"
    assert nz.normalize_agent(pd.Series(["Flores Flores, Gabriel", "CHERO SAMAMÉ"])).tolist() == [
        "FLORES FLORES GABRIEL", "CHERO SAMAME"]
    assert nz.normalize_motivo(pd.Series(["KO TECNICO", "Permanencia vigente "])).tolist() == [
        "INCIDENCIA TECNICA", "PERMANENCIA VIGENTE"]
    assert nz.month_from_text("BITACORA - LOWI - SETIEMBR 2026") == 9
    assert nz.month_from_text("BASE OCTUBRE.") == 10


def test_tasas_misma_poblacion():
    df = mt.add_flags(_df([
        ("2026-01-01", "A", "CERRADA", None), ("2026-01-01", "A", "CANCELADA", "CONTRAOFERTA"),
        ("2026-01-01", "B", "ABIERTA", None), ("2026-01-01", "B", "CANCELADA", "ID CHECK"),
    ]))
    t = mt.totals(df)
    assert t["gestionadas"] == 4 and t["canceladas"] == 2 and t["realizadas"] == 1
    assert t["tasa"] == pytest.approx(50.0)
    assert t["tasa_finalizadas"] == pytest.approx(200 / 3)


def test_filtro_motivo_no_cambia_denominador():
    df = mt.add_flags(_df([
        ("2026-01-01", "A", "CANCELADA", "CONTRAOFERTA"), ("2026-01-01", "A", "CANCELADA", "ID CHECK"),
        ("2026-01-01", "A", "CERRADA", None), ("2026-01-01", "A", "CERRADA", None),
    ]), motivos=["CONTRAOFERTA"])
    t = mt.totals(df)
    assert t["gestionadas"] == 4 and t["canceladas"] == 1 and t["tasa"] == pytest.approx(25.0)


def test_tasa_no_valida_con_filtro_estado():
    assert not mt.rate_is_valid(["CANCELADA"])
    assert mt.rate_is_valid([])


def test_ultimos_tres_meses_desde_datos():
    df = mt.add_flags(_df([(f"2026-{m:02d}-01", "A", "CERRADA", None) for m in (1, 3, 5, 7)]))
    assert [p.month for p in mt.last_n_periods(df)] == [3, 5, 7]


def test_ranking_excluye_muestra_insuficiente():
    rows = [("2026-01-01", "A", "CANCELADA", "X")] * 2 + [("2026-01-01", "B", "CERRADA", None)] * 40 \
        + [("2026-01-01", "B", "CANCELADA", "X")] * 10
    a = mt.agent_table(mt.add_flags(_df(rows)), min_gestiones=30)
    r = mt.ranking_by_rate(a)
    assert r["agente"].tolist() == ["B"]
    assert mt.ranking_by_count(a)["agente"].tolist()[0] == "B"


def test_dedup_conserva_hoja_mas_reciente_y_lineas_repetidas():
    base = dict(esquema="S", periodo=pd.Timestamp("2026-11-01"), archivo_origen="f")
    data = pd.DataFrame([
        {**base, "hoja_origen": "BASE NOVIEMBRE", "orden_hoja": 202611, "clave_linea": "1", "estado": "ABIERTA"},
        {**base, "hoja_origen": "BASE DICIEMBRE", "orden_hoja": 202612, "clave_linea": "1", "estado": "CANCELADA"},
        {**base, "hoja_origen": "BASE NOVIEMBRE", "orden_hoja": 202611, "clave_linea": "2", "estado": "CERRADA"},
        {**base, "hoja_origen": "BASE NOVIEMBRE", "orden_hoja": 202611, "clave_linea": "2", "estado": "CERRADA"},
    ])
    out, info = _deduplicate(data)
    assert info["arrastres_eliminados"] == 1
    assert len(out) == 3
    assert out[out["clave_linea"] == "1"]["estado"].tolist() == ["CANCELADA"]


def test_conclusiones_generadas():
    rows = [("2026-01-01", "A", "CERRADA", None)] * 30 + [("2026-02-01", "A", "CANCELADA", "CONTRAOFERTA")] * 10
    out = ins.conclusions(mt.add_flags(_df(rows)), 5)
    assert any("Contraoferta" in t for _, t in out)
