# Cómo enseñarle algo nuevo al bot

1. **Sin programar**: edita `extensiones/reglas.toml` (equivalencias y alertas por umbral).
2. **Una skill nueva** (un análisis nuevo): `bot_alimentacion.bat nueva-skill "Nombre de la skill"`
   crea `extensiones/skills/nombre_de_la_skill.py` con una plantilla comentada. Edítala y listo.
3. **Un conector nuevo**: copia uno de `extensiones/conectores/` y cambia `tipo` ("entrada" trae datos,
   "salida" envía el informe a otro sitio).
4. Comprueba lo que el bot sabe: `bot_alimentacion.bat extensiones`.

Los archivos que empiezan por `_` se ignoran. Si una extensión falla, el bot sigue y lo indica en el informe.
