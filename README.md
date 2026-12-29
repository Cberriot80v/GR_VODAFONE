# GR_VODAFONE · Dashboard de control y análisis de cancelaciones

Herramienta de Business Intelligence para el Back Office: consolida automáticamente los Excel de seguimiento
(Vodafone Particulares, Vodafone Cartera y Lowi). Calcula instalaciones, cancelaciones, motivos y rendimiento por
agente, y genera conclusiones ejecutivas a partir de los datos reales.

> **Los datos no se guardan en este repositorio.** Los Excel, credenciales y logs están excluidos por `.gitignore`
> y la CI falla si alguien intenta versionarlos.

## Contenido

| Pestaña | Qué muestra |
|---|---|
| Resumen ejecutivo | KPI globales, variación vs mes anterior, motivo principal, agentes destacados, evolución mensual y conclusiones |
| Motivos de cancelación | Últimos 3 meses **detectados en los datos**: ranking, %, distribución, evolución, comparativa y tendencia por motivo, submotivos |
| Instalaciones por mes | Gestionadas vs realizadas, variación absoluta y %, tendencia (regresión lineal) |
| Cancelaciones por mes | Cancelaciones, % sobre gestionadas y sobre finalizadas, meses de mayor/menor incidencia, recupero |
| Ranking de agentes | Ranking 1 por número de cancelaciones, Ranking 2 por % (solo con muestra suficiente) y diferencia vs media |
| Análisis cuantitativo | Estadística descriptiva, concentración (Pareto, HHI), atípicos (z binomial e IQR), correlaciones, segmentos |
| Calidad de datos | Archivos, hojas leídas/ignoradas, arrastres eliminados, nulos, validaciones, fecha de última actualización |

Filtros globales en el panel lateral: línea de negocio, campaña, periodo, mes, agente, coordinador, motivo y estado de
gestión. Cada tabla se puede exportar a Excel y hay un informe completo descargable.

## Definiciones (reglas de análisis)

| Indicador | Fórmula |
|---|---|
| Instalaciones gestionadas | Todas las líneas del mes de gestión (ABIERTA + CERRADA + CANCELADA) |
| Instalaciones realizadas | Líneas con estado CERRADA |
| Cancelaciones | Líneas con estado CANCELADA |
| % cancelación | Cancelaciones / gestionadas × 100 (misma población) |
| % cancelación s/ finalizadas | Cancelaciones / (realizadas + cancelaciones) × 100 |
| % por motivo | Cancelaciones del motivo / total cancelaciones × 100 |
| % cancelación agente | Cancelaciones del agente / gestionadas por el agente × 100 |

- 1 fila = 1 línea de producto de un pedido (misma unidad que las tablas dinámicas de los Excel).
- Mes de gestión = `MUESTRA BO` (Vodafone) o `MES` (Lowi).
- Filtrar por **motivo** reduce solo las cancelaciones contadas; el denominador no cambia.
- Filtrar por **estado** hace que la tasa no sea calculable; el dashboard lo indica en lugar de mostrar un valor erróneo.
- Agentes con menos de `MIN_GESTIONES_AGENTE` gestiones (30 por defecto) quedan fuera del ranking por porcentaje.

## Estructura

```
GR_VODAFONE/
├── app.py                       # Punto de entrada Streamlit
├── src/gr_vodafone/
│   ├── config.py                # Configuración por variables de entorno / secrets
│   ├── logging_setup.py         # Logs (consola + logs/app.log rotativo)
│   ├── app_main.py              # Composición: login, carga, filtros, pestañas
│   ├── data/
│   │   ├── sources.py           # Orígenes: carpeta local o bucket S3/R2
│   │   ├── schemas.py           # Esquemas de hoja reconocidos y mapeo de columnas
│   │   ├── normalize.py         # Normalización de agentes, motivos, estados y meses
│   │   └── loader.py            # Lectura, consolidación, deduplicación y calidad
│   ├── analytics/
│   │   ├── metrics.py           # KPI, series mensuales, rankings
│   │   └── insights.py          # Concentración, atípicos, correlaciones, conclusiones
│   ├── export/excel.py          # Exportación a Excel
│   └── ui/                      # Tema Vodafone, componentes, gráficos, login y pestañas
├── scripts/                     # diagnostico.py, hash_password.py
├── tests/                       # Pruebas unitarias (datos sintéticos)
├── .streamlit/                  # Tema y plantilla de secrets
└── .github/workflows/ci.yml     # Pruebas + control de datos sensibles
```

## Instalación (desarrollo local, Windows)

```bat
git clone https://github.com/<usuario>/GR_VODAFONE.git
cd GR_VODAFONE
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env
```

Edita `.env`:

```ini
APP_ENV=development
DATA_SOURCE=local
DATA_DIR=D:\GR_VODAFONE
MIN_GESTIONES_AGENTE=30
```

Ejecuta:

```bat
streamlit run app.py
```

(o doble clic en `run_dashboard.bat`). Se abre en http://localhost:8501.

Diagnóstico de estructura sin abrir la app: `python scripts\diagnostico.py D:\GR_VODAFONE`.

## Actualizar los datos

1. Copia los nuevos Excel en la carpeta (`D:\GR_VODAFONE` en local, o el bucket en producción). No hay que cambiar
   código: las hojas se detectan por sus columnas.
2. Pulsa **Recargar archivos** en el panel lateral. También puedes subirlos desde **Incorporar nuevos Excel**.
3. La pestaña **Calidad de datos** muestra qué se leyó, qué se ignoró, errores y la hora de la última actualización.
   Cada carga queda registrada en `logs/actualizaciones.csv` con la huella SHA-256 de cada archivo.

Si llega un Excel con una estructura nueva, añade un `SheetSchema` en `src/gr_vodafone/data/schemas.py`.

## Bot de actualización y análisis GTR (vive en tu PC)

`bot_alimentacion.bat` revisa `D:\GR_VODAFONE`. Cuando hay Excel nuevos o modificados (el corte diario):

1. Los valida (rechaza archivos corruptos o sin hojas de detalle) y, si hay bucket configurado, los sube a producción.
2. Genera el **informe GTR** (HTML + Excel) en `INFORMES_DIR`, con:
   - semáforo de la tasa del mes frente a la media de los 3 meses anteriores;
   - cambios desde la última carga;
   - mes en curso frente al mismo tramo del mes anterior;
   - desglose por línea de negocio y motivos que suben o bajan;
   - backlog pendiente por antigüedad y agentes en alerta;
   - conclusiones del analista;
   - **seguimiento de pedidos**: qué pedidos pendientes están fuera de plazo o vencen pronto, por coordinador y agente.
     En la carpeta `por_agente` del informe queda un Excel por agente, listo para reenviar (el bot no los envía).
     Los plazos se cambian en `extensiones/reglas.toml` → `[config.plazos_dias]`.
3. Envía el aviso por **email** (con el informe adjunto) y una notificación de Windows.

Si no hay cambios, no hace nada ni avisa. Si falla, avisa del error.

| Comando | Qué hace |
|---|---|
| `bot_alimentacion.bat` | Una ejecución ahora (la primera vez crea el entorno e instala las librerías) |
| `bot_alimentacion.bat probar-email` | Envía un email de prueba |
| `bot_alimentacion.bat forzar` | Informe y aviso aunque no haya cambios |
| `bot_alimentacion.bat simular` | Valida los Excel sin subir ni avisar |
| `bot_alimentacion.bat programar` | Lo deja en segundo plano: cada día desde `BOT_HORA_INICIO`, cada `BOT_REPETIR_MINUTOS`, oculto, despertando el PC y sin solaparse |

Configuración del correo en `.env`: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERTA_EMAIL_PARA`
(Outlook/Office 365: `smtp.office365.com:587`; Gmail: `smtp.gmail.com:587` con contraseña de aplicación).

Trazabilidad: `logs\bot.log`, `logs\bot_envios.csv` (subidas) y un informe fechado por cada actualización.
Cuando llega un corte nuevo (`..._18122026.xlsx`), el anterior del mismo backlog deja de usarse (y en el bucket pasa a
`historico/`), así no se duplican datos.

## Enseñarle cosas nuevas al bot (skills, reglas y conectores)

Todo lo que el bot aprende vive en la carpeta `extensiones/`, separado del código principal:

| Qué quieres enseñarle | Dónde | Cómo |
|---|---|---|
| Que dos textos significan lo mismo (motivos, agentes) | `extensiones/reglas.toml` → `[equivalencias]` | Sin programar |
| Una alerta nueva (umbral de tasa, motivo, pendientes, por línea o agente) | `extensiones/reglas.toml` → `[[alerta]]` | Sin programar |
| Un análisis nuevo | `extensiones/skills/*.py` | `bot_alimentacion.bat nueva-skill "Nombre"` crea la plantilla |
| Traer datos de otro sitio / enviar el informe a otro sitio | `extensiones/conectores/*.py` | Copia un ejemplo y cambia `tipo` (`entrada` o `salida`) |

- Lo aprendido se aplica en el informe GTR y el email, y en la pestaña **🧠 Skills y reglas** del dashboard.
- Para ver lo que sabe el bot: `bot_alimentacion.bat extensiones`.
- Ejemplos incluidos:
  - skills «Recupero de cancelaciones» y «Submotivos que más crecen»;
  - 4 alertas en `reglas.toml`;
  - conectores de ejemplo (traer los Excel desde Descargas, copiar el informe a una carpeta compartida, publicar en Teams), desactivados.
- Si una extensión falla, el bot sigue funcionando y lo indica en el informe.

## Producción (Streamlit Community Cloud)

En producción el servidor **no puede leer `D:\GR_VODAFONE`**. Los datos se leen de un bucket compatible S3
(AWS S3, Cloudflare R2, MinIO…) privado, que es donde el futuro bot de alimentación subirá los Excel.

1. Crea un bucket privado y sube los Excel bajo el prefijo `gr_vodafone/`.
2. Genera el hash de la contraseña: `python scripts/hash_password.py`.
3. En https://share.streamlit.io → **Create app** → repositorio `GR_VODAFONE`, rama `main`, archivo `app.py`.
4. En **Advanced settings → Secrets** pega el contenido de `.streamlit/secrets.toml.example` con tus valores
   (`APP_ENV="production"`, `DATA_SOURCE="s3"`, credenciales del bucket y `DASHBOARD_PASSWORD_SHA256`).
5. Opcional: en **Settings → Sharing** limita los visitantes a correos concretos (doble protección).

En producción, si falta la contraseña la app se bloquea (no se publica abierta por error).

## Flujo de trabajo

```
Desarrollo local → pytest → git commit → git push → GitHub (CI) → Streamlit Cloud (despliegue automático de main)
```

- Rama `develop` para cambios; `main` = producción. Streamlit Cloud redepliega al hacer push a `main`.
- `APP_ENV=development` (local, sin contraseña obligatoria) vs `APP_ENV=production` (contraseña obligatoria).

## Seguridad

- No se versionan Excel, CSV, `.env`, `secrets.toml` ni logs.
- Las tablas exportadas son agregadas: no incluyen DNI, teléfonos ni nombres de clientes.
- Credenciales solo por variables de entorno / secrets.

## Dashboard web (sin instalar nada)

`docs/index.html`: dashboard HTML con usuario y contraseña y dos perfiles:

- **Back Office** (`perfil back`): carga los Excel y actualiza los datos.
- **Dirección** (`perfil jefe`): solo lectura; no ve la opción de cargar.

Los Excel se leen en el navegador. Solo se guarda un **resumen agregado** (mes, línea, agente, estado, motivo y conteos), nunca filas de clientes:
en la versión alojada en Claude se guarda en su base de datos compartida (Dirección la ve sin cargar nada); fuera de ella, en el navegador (`localStorage`).
En **GitHub Pages**, Dirección ve los datos publicados en `docs/datos/dataset.json` (solo agregados: mes, línea, agente, estado, motivo y conteos; incluye nombres de agentes y el repositorio es público, decisión tomada el 17/12/2026).
Para actualizarlo: entra como Back Office, carga los Excel, pulsa **📤 Paquete para Dirección** y sube el `dataset.json` descargado a `docs/datos/` en GitHub (Add file → Upload files), sustituyendo el anterior.

- Conteo por defecto **por clientes**: Vodafone columna `CLIENTE = 1`, Lowi columna `CL UNICOS = 1` (selector "Contar por" para ver líneas).
- Pestaña **Comparativa mensual** (mes A vs mes B por línea, motivo y agente) y tablas mes a mes.
- Pestaña **🎯 Objetivos y plan de acción**: punto de partida, meta y fecha, camino previsto y acciones con responsable, fechas, estado y avance. Lo editan Back Office y Dirección; en GitHub Pages se guarda en el navegador y se comparte con `plan.json` (Dirección lo descarga, Back Office lo importa y lo publica en `docs/datos/`).
- Filtro de **semana** y selector **Ver evolutivo por** mes / semana / día (día y semana según la fecha de venta).
- Pestaña **📄 Informe**: el informe en pantalla (lectura rápida, objetivos, evolutivo por mes, semana y día, hallazgos, motivos y agentes) con descarga en PDF.
- Botón **Informe PDF** con resumen, lo detectado, comparativa del último mes, evolución, motivos y agentes.

Para cambiar las credenciales, edita `CREDS`: clave = SHA-256 de `usuario:contraseña` (con `python scripts/hash_password.py`, escribiendo `usuario:contraseña` con el usuario en minúsculas cuando pida la contraseña), valor = `back` o `jefe`.
