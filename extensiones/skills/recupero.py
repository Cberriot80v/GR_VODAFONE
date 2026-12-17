"""Skill: Recupero de cancelaciones.

Mide cuántas cancelaciones se recuperan (por el canal o por otro canal) en los últimos 3 meses.
"""

SKILL = {"nombre": "Recupero de cancelaciones", "descripcion": "Tasa de recupero por mes y línea de negocio",
         "activo": True}


def ejecutar(ctx):
    df = ctx.datos
    periodos = sorted(df["periodo"].unique())[-3:]
    c = df[(df["cancelada"] == 1) & (df["periodo"].isin(periodos))].copy()
    if c.empty:
        return {}
    estado = c["estado_recupero"].fillna("")
    c["informado"] = estado != ""
    c["recuperada"] = estado.str.contains("RECUPERAD") & ~estado.str.startswith("NO ")
    tabla = (c.groupby(["periodo", "linea_negocio"])
             .agg(cancelaciones=("cancelada", "sum"), con_estado_recupero=("informado", "sum"),
                  recuperadas=("recuperada", "sum")).reset_index())
    # Denominador: solo cancelaciones con estado de recupero informado (no mezclar poblaciones)
    tabla["% recupero (s/ informadas)"] = tabla["recuperadas"] / tabla["con_estado_recupero"].where(tabla["con_estado_recupero"] > 0) * 100
    tabla["periodo"] = tabla["periodo"].dt.strftime("%Y-%m")
    inf = c[c["informado"]]
    if inf.empty:
        return {"tablas": {"Recupero de cancelaciones (últimos 3 meses)": tabla},
                "conclusiones": [("info", "No hay estado de recupero informado: la tasa de recupero no se puede calcular.")]}
    total = inf["recuperada"].mean() * 100
    nivel = "positivo" if total >= 15 else "alerta"
    return {"tablas": {"Recupero de cancelaciones (últimos 3 meses)": tabla},
            "conclusiones": [(nivel, f"Se recupera el {total:.1f}% de las cancelaciones con recupero informado ({len(inf)} de {len(c)}) en los últimos 3 meses.".replace(".", ",", 1))]}
