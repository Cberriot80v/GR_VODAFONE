"""Skill: Submotivos que más crecen.

Compara los submotivos del mes en curso con el mes anterior para detectar causas nuevas.
"""

SKILL = {"nombre": "Submotivos que más crecen", "descripcion": "Top submotivos mes actual vs anterior",
         "activo": True}


def ejecutar(ctx):
    df = ctx.datos
    periodos = sorted(df["periodo"].unique())
    if len(periodos) < 2:
        return {}
    prev, cur = periodos[-2], periodos[-1]
    c = df[(df["cancelada"] == 1) & df["periodo"].isin([prev, cur]) & df["submotivo"].notna()]
    t = c.pivot_table(index="submotivo", columns="periodo", values="cancelada", aggfunc="sum", fill_value=0)
    t = t.reindex(columns=[prev, cur], fill_value=0)
    t.columns = ["Mes anterior", "Mes actual"]
    t["Variación"] = t["Mes actual"] - t["Mes anterior"]
    t = t.sort_values("Variación", ascending=False).head(10).reset_index().rename(columns={"submotivo": "Submotivo"})
    concl = []
    if not t.empty and t["Variación"].iloc[0] > 0:
        concl.append(("alerta", f"El submotivo «{t['Submotivo'].iloc[0]}» es el que más crece "
                                f"({int(t['Variación'].iloc[0]):+d} cancelaciones vs el mes anterior)."))
    return {"tablas": {"Submotivos que más crecen": t}, "conclusiones": concl}
