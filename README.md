# CongresoTransparente

Bot de Telegram en Python que consulta datos oficiales del Congreso de los Diputados y del BOE. Guarda iniciativas, votaciones, resultados por grupos y detalle nominal disponible en SQLite, y permite buscar, seguir normas y recibir avisos.

## Capturas de texto

Ejecuta `python scripts/preview_pantallas.py` para regenerar una vista completa a partir de la base guardada. Ejemplos:

```text
===== Inicio =====
<b>CongresoTransparente</b>
Datos oficiales del Congreso y el BOE.
Botones: Leyes y decretos / Votaciones / Buscar / Avisos / Ayuda

===== Menú de votaciones =====
Votaciones del Congreso
Recientes · Por fecha
Botones: Recientes / Por fecha / Inicio

===== Calendario con días de datos =====
Calendario de votaciones
Solo aparecen meses y días con datos guardados.
Botones: 10/2026 / 11/2026 / ...
```

Las pantallas usan HTML y enlaces oficiales, se dividen en partes aceptadas por Telegram y no muestran IDs internos.

## Instalación

Requiere Python 3.10 o posterior.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Crear el bot con `@BotFather`, pegar el token en `.env` y arrancar:

```bash
python main.py
```

SQLite se crea o migra al arrancar. La carga periódica comienza después del intervalo configurado y no repite una carga pesada en el arranque.

## Variables de entorno

| Variable | Predeterminado | Uso |
|---|---:|---|
| `TELEGRAM_BOT_TOKEN` | obligatorio | Token privado de BotFather |
| `DB_PATH` | `transparencia.db` | Ruta de SQLite |
| `UPDATE_INTERVAL_HOURS` | `6` | Intervalo de actualización |
| `REQUEST_TIMEOUT` | `10` | Tiempo máximo de HTTP |
| `LOG_LEVEL` | `INFO` | Nivel de logging |
| `DEMO_MODE` | `0` | Permite datos demo marcados solo como prueba |
| `VOTACIONES_DIAS_ATRAS` | `7` | Ventana de votaciones recientes |
| `MAX_DETALLES_POR_CICLO` | `30` | Máximo de detalles nominales por ciclo |
| `BOE_DIAS_MAX_REINTENTO` | `45` | Reintentos máximos de enlace BOE |
| `MAX_SEGUIMIENTOS` | `20` | Seguimientos máximos por chat |
| `ADMIN_CHAT_ID` | vacío | Chat autorizado para `/estado`; sin valor el comando no existe |
| `LOG_FILE` | `logs/congreso.log` | Archivo principal de logs |
| `LOG_MAX_BYTES` | `5242880` | Tamaño antes de rotar |
| `LOG_BACKUP_COUNT` | `5` | Copias de log retenidas |
| `BACKUP_DB_DIR` | `backups` | Carpeta de copias SQLite |
| `BACKUP_DB_RETENTION` | `7` | Número de copias SQLite retenidas |
| `BACKUP_DB_INTERVAL_HOURS` | `24` | Intervalo de copia automática |
| `DETALLE_MAX_INTENTOS_RED` | `3` | Reintentos de red de detalle |
| `DETALLE_REINTENTO_SIN_DETALLE_HORAS` | `24` | Espera tras sesión sin detalle |
| `DETALLE_VENTANA_SIN_DETALLE_DIAS` | `14` | Ventana de reintento sin detalle |
| `BOE_VENTANA_DIAS_RDL` | `7` | Ventana BOE de decretos-leyes |
| `BOE_VENTANA_DIAS_LEYES` | `30` | Ventana BOE de leyes |
| `MAX_BOE_SUMARIOS_POR_CICLO` | `30` | Máximo de sumarios BOE por ciclo |
| `ACCESO_CONGRESO` | `auto` | `auto`, `requests` o `navegador` |
| `NAV_COMANDO` | `flatpak run com.brave.Browser` | Comando para Brave |
| `NAV_CDP_PORT` | `9222` | Puerto CDP |
| `NAV_PERFIL` | perfil propio de Flatpak | Perfil persistente |
| `NAV_RETARDO_MIN` | `5` | Retardo mínimo, nunca inferior a 4 s |
| `NAV_RETARDO_MAX` | `15` | Retardo máximo |
| `NAV_LOTE_MIN` | `30` | Navegaciones mínimas por lote |
| `NAV_LOTE_MAX` | `50` | Navegaciones máximas por lote |
| `NAV_PAUSA_LOTE_MIN` | `180` | Pausa mínima entre lotes |
| `NAV_PAUSA_LOTE_MAX` | `480` | Pausa máxima entre lotes |
| `NAV_MAX_DIA` | `600` | Máximo de navegaciones diarias |
| `NAV_MAX_CICLO` | `20` | Máximo de navegaciones del ciclo |
| `NAV_VENTANA_INICIO` | `8` | Inicio horario Europe/Madrid |
| `NAV_VENTANA_FIN` | `22` | Fin horario Europe/Madrid |
| `NAV_IDLE_CIERRE_MIN` | `10` | Cierre automático tras inactividad |
| `SONDEO_REQUESTS_HORAS` | `24` | Periodo del sondeo requests |

## Acceso al Congreso

El acceso autorizado usa `acceso_congreso.obtener()` para todas las URLs de `congreso.es`. En modo `auto`, una sola petición con `requests` activa el respaldo a Brave; si ya está seleccionado el navegador, no se vuelve a probar `requests` salvo el sondeo diario de `robots.txt`. Los modos `requests` y `navegador` fuerzan el transporte.

Brave se lanza en Flatpak con perfil propio y CDP, reutiliza una instancia ya activa en el puerto configurado y solo cierra el proceso propio. HTML, JSON y XML se leen de `page.goto()`/`response.body()`; PDF y ZIP usan descarga o navegación del navegador; CSV reales pueden obtenerse por `fetch` del mismo origen después de cargar una página. No se usa `context.request`, stealth, falsificación de identidad, proxies, resolución de CAPTCHA ni evasión de límites.

Los valores conservadores son retardo 5–15 s con mínimo absoluto de 4 s, lotes de 30–50 navegaciones y pausas de 3–8 minutos, máximo 600/día, 20 por ciclo y actividad entre 08:00 y 22:00 Europe/Madrid. Caché por hash; las páginas de menos de 30 días no se cachean. Un bloqueo 403/429 o Akamai detiene reintentos según backoff y, a la tercera incidencia seguida, marca acceso bloqueado hasta intervención manual.

La pantalla de escritorio es necesaria para Brave. Sin `DISPLAY`/`WAYLAND_DISPLAY`, Flatpak o la aplicación, el módulo queda pendiente y el bot conserva los datos; no muestra avisos ni modifica `ultima_actualizacion`. Esta autorización es de navegación humana y ritmo conservador; una máquina servidor sin pantalla no actualizará el Congreso salvo otra autorización confirmada del titular.

## Comandos y navegación

Comandos visibles:

```text
start - Iniciar el bot
leyes - Consultar leyes y decretos
votaciones - Consultar votaciones
buscar - Buscar normas, votaciones y diputados
avisos - Gestionar avisos
seguir - Seguir una norma
ayuda - Cómo funciona el bot
glosario - Consultar el glosario
```

Atajos ocultos compatibles: `/ultimas_leyes`, `/ultimas_votaciones`, `/votacion <sesion>/<numero>`, `/ley <texto>`, `/diputado <nombre>`, `/historial <dd/mm/aaaa o aaaa-mm-dd>`, `/suscribirse`, `/cancelar`, `/como_funciona`, `/fuentes`. `/estado` es oculto y solo responde al `ADMIN_CHAT_ID`.

Los botones permiten Inicio, normas por categoría, fichas, votaciones enlazadas, votaciones recientes, calendario, grupos, sentidos nominales y seguimientos.

## Explicaciones automáticas de títulos

En las fichas de normas y votaciones, el botón de explicación muestra texto en lenguaje sencillo generado localmente por Ollama. El modelo recibe únicamente el título de la iniciativa y las definiciones revisadas y coincidentes del glosario; no descarga ni recibe textos o PDF del BOE, no accede a Internet y no acepta mensajes libres de usuarios. Las explicaciones no afirman efectos que no estén en el título o en el glosario, y se sustituyen por una descripción básica cuando la verificación automática las rechaza o cuando el título requiere respaldo permanente.

La generación de cobertura se ejecuta en segundo plano con concurrencia uno. Cuando no existe una explicación guardada, la ficha permite solicitarla; varias solicitudes para el mismo título comparten una sola generación. Si Ollama no está disponible, la solicitud queda pendiente con reintentos y caduca tras `EXPLICACION_SOLICITUD_CADUCIDAD_HORAS` (48 horas por defecto). `EXPLICACION_ACTIVO=0` desactiva los botones y la generación.

Para avisarte, se guarda temporalmente el `chat_id` junto al hash del título, el origen y la fecha de solicitud en `explicaciones_solicitudes`. La fila se elimina después de notificar, al borrar tus datos desde `/avisos`, si el bot recibe `Forbidden` o al notificar la caducidad. La tabla no almacena el texto que escriba el usuario: no existe entrada libre al modelo.

Variables principales: `OLLAMA_URL` (solo loopback), `OLLAMA_MODEL` (`gemma3:4b` provisional), `EXPLICACION_MAX_POR_CHAT_HORA` (10), `EXPLICACION_SOLICITUDES_MAX_POR_CHAT` (3) y `EXPLICACION_SOLICITUD_CADUCIDAD_HORAS` (48). `/estado` del administrador muestra disponibilidad de Ollama, modelo, colas, estados de generación, latencia mediana e informes anónimos de error.

## Fuentes y licencias

- Congreso: [datos abiertos](https://www.congreso.es/es/opendata), [votaciones](https://www.congreso.es/opendata/votaciones), [diputados](https://www.congreso.es/es/opendata/diputados) y [aviso legal](https://www.congreso.es/es/aviso-legal).
- BOE: [API](https://www.boe.es/datosabiertos/api/) y [aviso legal](https://www.boe.es/legislacion/aviso_legal.php).

Las condiciones exactas de reutilización corresponden a sus titulares. Este proyecto no modifica su licencia ni sustituye las publicaciones oficiales. Ante un efecto jurídico prevalece el texto oficial publicado en el BOE.

## Límites conocidos

- Cobertura limitada a fechas disponibles en la fuente y a la legislatura consultada.
- Algunas sesiones no publican detalle nominal; pueden quedar `sin_detalle` o con error.
- Legislaturas anteriores no se cargan automáticamente.
- Pueden existir resoluciones que citan una norma sin ser la disposición original enlazable.
- La cobertura y los enlaces BOE dependen de publicaciones tardías y de coincidencias inequívocas.

## Operación y pruebas

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q
.venv/bin/python scripts/auditoria.py
.venv/bin/python scripts/preview_pantallas.py
.venv/bin/python scripts/backup_db.py
```

Backfill reanudable:

```bash
DB_PATH=transparencia.db .venv/bin/python scripts/backfill_votaciones.py --desde AAAA-MM-DD --hasta AAAA-MM-DD --legislatura XV --max-detalles 30
```

Enlace BOE:

```bash
DB_PATH=transparencia.db .venv/bin/python scripts/enlazar_boe.py --desde 2023-12-19
```

Evaluación pareada local, con y sin glosario, para 30 títulos seleccionados de la base:

```bash
DB_PATH=transparencia.db .venv/bin/python scripts/evaluar_explicaciones.py
```

El informe `docs/evaluacion_explicaciones.md` deja en blanco la rúbrica humana; el script no modifica la caché de producción y comparte el lock de Ollama con el worker y los lotes.

Antes de migraciones o backfills históricos se crea una copia fechada; mantén además las copias configuradas por `BACKUP_DB_RETENTION`.

## Perfil en @BotFather

Configura el nombre visible y una descripción breve sobre consulta de datos oficiales del Congreso y BOE.

**Description**

```text
Consulta iniciativas, votaciones y publicaciones oficiales del Congreso y el BOE.
```

**About**

```text
Datos oficiales del Congreso y el BOE; búsqueda, calendario y seguimientos.
```

Foto: icono neutro 512 × 512 px con una lectura parlamentaria o documental.

En `@BotFather` usa `/setcommands` y pega exactamente:

```text
start - Iniciar el bot
leyes - Consultar leyes y decretos
votaciones - Consultar votaciones
buscar - Buscar normas, votaciones y diputados
avisos - Gestionar avisos
seguir - Seguir una norma
ayuda - Cómo funciona el bot
glosario - Consultar el glosario
```
