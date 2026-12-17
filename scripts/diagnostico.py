"""Diagnóstico de estructura de los Excel (sin abrir el dashboard).

Uso: python scripts/diagnostico.py [carpeta]
Muestra hojas detectadas/ignoradas, registros por línea de negocio y mes, y controles de calidad.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from gr_vodafone.config import get_settings  # noqa: E402
from gr_vodafone.data.loader import load_all  # noqa: E402
from gr_vodafone.data.sources import list_local  # noqa: E402

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else get_settings().data_dir
res = load_all(list_local(folder))
print(f"\nCarpeta: {folder}\n")
for s in res.sheets:
    print(f"[{s.esquema or 'IGNORADA':14}] {s.archivo} / {s.hoja}: {s.filas_leidas} filas -> {s.mensaje}")
print("\nErrores:", res.errors or "ninguno")
print("\nRegistros por línea de negocio, mes y estado:")
d = res.data
print(pd.crosstab([d["linea_negocio"], d["periodo"].dt.strftime("%Y-%m")], d["estado"], margins=True).to_string())
print("\nCalidad:")
for k, v in res.quality.items():
    if not isinstance(v, pd.DataFrame):
        print(f"  {k}: {v}")
