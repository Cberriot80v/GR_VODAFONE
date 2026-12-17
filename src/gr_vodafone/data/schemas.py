"""Esquemas de hoja reconocidos y su mapeo a columnas canónicas.

Un esquema se detecta por la presencia de sus columnas obligatorias en una de las
primeras filas de la hoja. Las hojas que no encajan en ningún esquema (tablas
dinámicas, resúmenes, auxiliares) se registran como ignoradas.
Para soportar un nuevo formato de Excel basta con añadir un ``SheetSchema``.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SheetSchema:
    name: str
    required: tuple[str, ...]
    # canónica -> lista de posibles nombres de columna en el Excel (se usa el primero que exista)
    mapping: dict[str, tuple[str, ...]]
    # columnas que identifican una línea de pedido (para detectar duplicados entre hojas)
    key: tuple[str, ...]
    linea_negocio_default: str
    extra: dict = field(default_factory=dict)


VODAFONE_BASE = SheetSchema(
    name="VODAFONE_BASE",
    required=("MUESTRA BO", "ESTADO OT", "AGENTE DE VENTA", "Id. Orden"),
    mapping={
        "mes_gestion": ("MUESTRA BO",),
        "campana": ("CAMPAÑA",),
        "agente": ("AGENTE DE VENTA",),
        "coordinador": ("COORDINADOR VENTA",),
        "estado": ("ESTADO OT",),
        "motivo": ("MOTIVO CANCELACION",),
        "submotivo": ("SUBMOTIVO CANCELACION",),
        "comentario_cancelacion": ("COMENTARIO DE CANCELACION",),
        "estado_recupero": ("ESTADO RECUPERO",),
        "tipo_linea": ("TIPO DE LINEA",),
        "producto": ("PRODUCTO",),
        "segmento_valor": ("PRODUCTO2",),
        "fecha_venta": ("FECHA VENTA", "FECHA VODAGEST"),
        "fecha_cierre": ("Fecha Cierre",),
        "id_orden": ("Id. Orden",),
        "cliente_unico": ("CLIENTE",),
        "desconectada": ("DESCONECTADAS",),
    },
    key=("Id. Orden", "LINEA A PORTAR", "PRODUCTO", "TIPO DE LINEA"),
    linea_negocio_default="VODAFONE",
)

LOWI_BITACORA = SheetSchema(
    name="LOWI_BITACORA",
    required=("MES", "ESTADO", "ASESOR", "ID SUSCRIPCION"),
    mapping={
        "mes_gestion": ("MES",),
        "campana": ("PIL/LOW",),
        "agente": ("ASESOR",),
        "coordinador": ("COORDINACION",),
        "estado": ("ESTADO",),
        "motivo": ("MOTIVO",),
        "submotivo": ("SUB MOTIVO",),
        "comentario_cancelacion": ("OBS",),
        "estado_recupero": ("RECUPERADO",),
        "tipo_linea": ("PRODUCTO",),
        "producto": ("PRODUCTO.1", "PRODUCTO 1"),
        "segmento_valor": ("TIPO DE VENTA",),
        "fecha_venta": ("FECHA",),
        "fecha_cierre": ("FECHA CIERRE",),
        "id_orden": ("ID COMPRA",),
        "cliente_unico": ("CL UNICOS",),
        "desconectada": ("DESCONECTADO",),
    },
    key=("ID COMPRA", "ID SUSCRIPCION", "NUMERO SIM", "PRODUCTO"),
    linea_negocio_default="LOWI",
)

SCHEMAS: tuple[SheetSchema, ...] = (VODAFONE_BASE, LOWI_BITACORA)

CANONICAL_COLUMNS = list(VODAFONE_BASE.mapping.keys())
