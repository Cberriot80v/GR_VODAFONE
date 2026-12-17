"""Identidad visual (colores corporativos Vodafone) y plantilla de gráficos."""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

RED = "#E60000"          # rojo Vodafone: cancelaciones / color principal
RED_DARK = "#A8000B"
GREY = "#4A4D4E"         # gris Vodafone: instalaciones realizadas
GREY_LIGHT = "#BEBEBE"   # gestionadas / referencia
AMBER = "#F2A600"        # pendientes
GOOD = "#008A17"
BAD = "#E60000"
BG = "#F4F4F4"
TEXT = "#25282B"
TEXT_2 = "#666666"

# Paleta categórica fija (validada) para motivos; el color sigue al motivo, no a su posición.
CATEGORICAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OTHER = "#9C9C9C"

pio.templates["vodafone"] = go.layout.Template(
    layout=go.Layout(
        font=dict(family="Inter, Segoe UI, Arial, sans-serif", color=TEXT, size=13),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        colorway=[RED, GREY, AMBER] + CATEGORICAL,
        xaxis=dict(showgrid=False, linecolor="#D9D9D9", ticks="", title=None),
        yaxis=dict(gridcolor="#EEEEEE", zeroline=False, title=None),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, title=None),
        margin=dict(l=10, r=10, t=40, b=10),
        hoverlabel=dict(bgcolor="#FFFFFF", font_size=12),
        bargap=0.25,
    )
)
pio.templates.default = "vodafone"

CSS = f"""
<style>
.block-container {{ padding-top: 1.2rem; max-width: 1500px; }}
.vf-header {{ display:flex; align-items:center; gap:14px; padding:14px 20px; background:{RED};
  color:#fff; border-radius:12px; margin-bottom:14px; }}
.vf-header h1 {{ color:#fff; font-size:1.55rem; margin:0; line-height:1.2; }}
.vf-header p {{ margin:0; opacity:.9; font-size:.9rem; }}
.vf-logo {{ width:42px; height:42px; border-radius:50%; background:#fff; display:flex; align-items:center;
  justify-content:center; color:{RED}; font-weight:800; font-size:1.4rem; flex-shrink:0; }}
.kpi {{ background:#fff; border-radius:12px; padding:14px 16px; border-left:5px solid {RED};
  box-shadow:0 1px 3px rgba(0,0,0,.08); height:100%; }}
.kpi.grey {{ border-left-color:{GREY}; }}
.kpi.amber {{ border-left-color:{AMBER}; }}
.kpi .lbl {{ font-size:.78rem; color:{TEXT_2}; text-transform:uppercase; letter-spacing:.03em; }}
.kpi .val {{ font-size:1.65rem; font-weight:700; color:{TEXT}; line-height:1.25; word-break:break-word; }}
.kpi .val.small {{ font-size:1.0rem; }}
.kpi .sub {{ font-size:.8rem; color:{TEXT_2}; }}
.delta-good {{ color:{GOOD}; font-weight:600; }}
.delta-bad {{ color:{BAD}; font-weight:600; }}
.delta-neutral {{ color:{TEXT_2}; font-weight:600; }}
.insight {{ background:#fff; border-radius:10px; padding:10px 14px; margin-bottom:8px; border-left:4px solid {GREY_LIGHT}; }}
.insight.alerta {{ border-left-color:{RED}; }}
.insight.positivo {{ border-left-color:{GOOD}; }}
.section-note {{ color:{TEXT_2}; font-size:.85rem; }}
div[data-testid="stTabs"] button[aria-selected="true"] p {{ color:{RED}; font-weight:700; }}
</style>
"""
