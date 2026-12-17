"""Pruebas del bot de alimentación contra un S3 simulado (moto). Datos sintéticos."""
import os
import sys
import time
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

moto = pytest.importorskip("moto")
boto3 = pytest.importorskip("boto3")

from gr_vodafone.bot import sync  # noqa: E402
from gr_vodafone.config import get_settings  # noqa: E402
from gr_vodafone.data.sources import family_key, file_date  # noqa: E402


def _excel(path: Path, estado="CERRADA"):
    df = pd.DataFrame({"MUESTRA BO": ["NOVIEMBRE"], "ESTADO OT": [estado], "AGENTE DE VENTA": ["AGENTE PRUEBA"],
                       "Id. Orden": [1], "FECHA VENTA": [pd.Timestamp("2026-11-03")]})
    with pd.ExcelWriter(path) as w:
        df.to_excel(w, sheet_name="BASE NOVIEMBRE", index=False)
        pd.DataFrame({"x": [1]}).to_excel(w, sheet_name="TOTAL", index=False)
    old = time.time() - 120
    os.utime(path, (old, old))


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "bucket-test")
    monkeypatch.setenv("S3_PREFIX", "gr_vodafone/")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "x")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "x")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("S3_ENDPOINT_URL", raising=False)
    with moto.mock_aws():
        boto3.client("s3").create_bucket(Bucket="bucket-test")
        yield tmp_path


def _keys():
    return sorted(o["Key"] for o in boto3.client("s3").list_objects_v2(Bucket="bucket-test").get("Contents", []))


def test_familia_y_fecha():
    assert family_key("SEGUIMIENTO BACKLOG LOWI ACTUALIZADO_17122026.xlsx") == \
        family_key("SEGUIMIENTO BACKLOG LOWI ACTUALIZADO_18122026.xlsx")
    assert family_key("SEGUIMIENTO BACKLOG VODAFONE ACTUALIZADO_17122026.xlsx") != \
        family_key("SEGUIMIENTO BACKLOG VODAFONE CARTERA ACTUALIZADO _17122026.xlsx")
    assert file_date("X_17122026.xlsx").day == 17


def test_sube_solo_nuevos_y_archiva_cortes_antiguos(env):
    src = env / "src"
    src.mkdir()
    _excel(src / "BACKLOG VODAFONE_16122026.xlsx")
    (src / "~$BACKLOG VODAFONE_16122026.xlsx").write_bytes(b"temporal")
    (src / "roto_17122026.xlsx").write_bytes(b"no es un excel")
    old = time.time() - 120
    os.utime(src / "roto_17122026.xlsx", (old, old))

    bot = sync.FeederBot(get_settings(), src)
    r1 = bot.run_once()
    assert r1.subidos == ["BACKLOG VODAFONE_16122026.xlsx"]
    assert "roto_17122026.xlsx" in r1.rechazados
    assert _keys() == ["gr_vodafone/BACKLOG VODAFONE_16122026.xlsx"]

    r2 = sync.FeederBot(get_settings(), src).run_once()  # estado persistido: nada que subir
    assert r2.subidos == [] and r2.sin_cambios == ["BACKLOG VODAFONE_16122026.xlsx"]

    _excel(src / "BACKLOG VODAFONE_17122026.xlsx", estado="CANCELADA")
    r3 = bot.run_once()
    assert r3.subidos == ["BACKLOG VODAFONE_17122026.xlsx"]
    assert r3.archivados == ["BACKLOG VODAFONE_16122026.xlsx"]
    assert _keys() == ["gr_vodafone/BACKLOG VODAFONE_17122026.xlsx",
                       "gr_vodafone/historico/BACKLOG VODAFONE_16122026.xlsx"]
    assert (env / "logs" / "bot_envios.csv").read_text(encoding="utf-8").count("SUBIDO") == 2


def test_simulacion_no_sube(env):
    src = env / "src"
    src.mkdir()
    _excel(src / "BACKLOG LOWI_17122026.xlsx")
    r = sync.FeederBot(get_settings(), src, dry_run=True).run_once()
    assert r.subidos == ["BACKLOG LOWI_17122026.xlsx"] and _keys() == []


def test_dashboard_lee_del_bucket(env):
    from gr_vodafone.data.loader import load_all
    from gr_vodafone.data.sources import list_s3

    src = env / "src"
    src.mkdir()
    _excel(src / "BACKLOG VODAFONE_17122026.xlsx")
    sync.FeederBot(get_settings(), src).run_once()
    res = load_all(list_s3(get_settings()))
    assert len(res.data) == 1 and res.data["estado"].iloc[0] == "CERRADA"
