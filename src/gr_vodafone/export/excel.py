"""Exportación de tablas y resultados a Excel (en memoria, sin datos personales)."""
from __future__ import annotations

import io
import re
from datetime import datetime

import pandas as pd

RED = "E60000"


def _prepare(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m")
        elif pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].round(2)
    return out


def to_excel_bytes(sheets: dict[str, pd.DataFrame], meta: dict | None = None) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        info = {"Generado": datetime.now().strftime("%d/%m/%Y %H:%M"), "Herramienta": "GR_VODAFONE Dashboard"}
        info.update(meta or {})
        pd.DataFrame(list(info.items()), columns=["Campo", "Valor"]).to_excel(writer, sheet_name="Info", index=False)
        for name, df in sheets.items():
            if df is None or df.empty:
                continue
            sheet = re.sub(r"[\[\]:*?/\\]", "-", name)[:31]
            _prepare(df).to_excel(writer, sheet_name=sheet, index=False)
            ws = writer.sheets[sheet]
            from openpyxl.styles import Font, PatternFill

            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor=RED)
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col[:200])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 50)
            ws.freeze_panes = "A2"
    return buf.getvalue()
