# Configuración y navegación de Telegram

## Variables de entorno

Las filas con nombre y patrón proceden de `config.py` y `.env.example`; se pueden volver a imprimir desde AST con `scripts/verificar_documentacion.py --emitir-inventarios`. Los lectores son los módulos donde el AST encuentra acceso `config.NOMBRE`; la descripción del efecto es explicación humana del uso de código. Tipo indica el valor parseado por `config.py`, no necesariamente el tipo escrito en `.env`.

**Por qué hay 62 nombres y en Fase 1 se contaron 55 variables de entorno.** Los 62 nombres AST se componen de 55 variables que `config.py` obtiene del entorno (directamente con `os.getenv` o mediante `_positive_number`/`_boolean`) y siete constantes `RESUMEN_*` definidas con valores fijos. Esas siete constantes no son entradas de configuración y no aparecen en `.env.example`; se listan por compatibilidad y trazabilidad del pipeline BOE legado. Las 55 variables de entorno sí están en `.env.example`. Por tanto, las 62 filas del inventario AST suman configuración efectiva y constantes fijas, mientras que el recuento 55 se refería solo a nombres de entorno.

| Variable | Tipo / valor predeterminado | Efecto / lector principal |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | texto / vacío, obligatorio | Autentica el bot; `config.get_telegram_bot_token`, `main.py`, `bot.py`. No registrar ni compartir. |
| `DB_PATH` | ruta / `transparencia.db` | Base SQLite usada por aplicación y scripts. |
| `UPDATE_INTERVAL_HOURS` | entero positivo / `6` | Intervalo de actualización y primer disparo diferido; `main.py`. |
| `REQUEST_TIMEOUT` | número positivo / `10` s | Timeout de peticiones HTTP Congreso/BOE; `acceso_congreso.py`, `scraper.py`. |
| `LOG_LEVEL` | texto / `INFO` | Nivel del logging raíz; `config.py`. |
| `LOG_FILE` | ruta / `logs/congreso.log` | Archivo rotativo de log; `config.py`, lectura administrativa en `bot.py`. |
| `LOG_MAX_BYTES` | entero positivo / `5242880` | Tamaño antes de rotación; `config.py`. |
| `LOG_BACKUP_COUNT` | entero positivo / `5` | Cantidad de logs rotados retenidos; `config.py`. |
| `BACKUP_DB_DIR` | ruta / `backups` | Directorio de copias automáticas y de lotes; `main.py`, `scripts/backup_db.py`, generador. |
| `BACKUP_DB_RETENTION` | entero positivo / `7` | Copias normales retenidas por backup programado; `main.py`, `scripts/backup_db.py`. |
| `BACKUP_DB_INTERVAL_HOURS` | entero positivo / `24` | Intervalo del backup programado; `main.py`. |
| `ADMIN_CHAT_ID` | entero opcional / vacío | Registra `/estado` solo si hay ID y restringe su uso a ese chat; `bot.py`. |
| `DEMO_MODE` | booleano / `0` | Permite sembrar registros de demostración únicamente cuando la BD está vacía; `database.py` usa `config.DEMO_MODE`. |
| `VOTACIONES_DIAS_ATRAS` | entero positivo / `7` | Ventana de revisión/notificación de votaciones recientes; `main.py`. |
| `MAX_DETALLES_POR_CICLO` | entero positivo / `30` | Límite de detalles nominales procesados por ciclo; `main.py`. |
| `DETALLE_MAX_INTENTOS_RED` | entero positivo / `3` | Máximo de intentos de red para un detalle; se consume en la capa de persistencia/reintento. |
| `DETALLE_REINTENTO_SIN_DETALLE_HORAS` | entero positivo / `24` | Espera entre intentos de sesiones sin detalle; persistencia y selección de pendientes. |
| `DETALLE_VENTANA_SIN_DETALLE_DIAS` | entero positivo / `14` | Ventana de reintento para sesiones sin detalle. |
| `BOE_DIAS_MAX_REINTENTO` | entero positivo / `45` | Antigüedad límite de normas pendientes de enlace; `main.py`. |
| `BOE_VENTANA_DIAS_RDL` | entero positivo / `7` | Ventana de sumarios BOE para reales decretos-leyes; `scraper.py`. |
| `BOE_VENTANA_DIAS_LEYES` | entero positivo / `30` | Ventana BOE para leyes y categorías relacionadas; `scraper.py`. |
| `MAX_BOE_SUMARIOS_POR_CICLO` | entero positivo / `30` | Tope de sumarios consultados por ciclo; `main.py`. |
| `MAX_SEGUIMIENTOS` | entero positivo / `20` | Máximo de normas seguidas por chat; `bot.py`. |
| `ACCESO_CONGRESO` | texto enumerado / `auto` | Transporte `auto`, `requests` o `navegador`; lo valida `config.py`, lo usa `acceso_congreso.py`. |
| `NAV_COMANDO` | texto / `flatpak run com.brave.Browser` | Comando de inicio del navegador controlado; `acceso_congreso.py`. |
| `NAV_CDP_PORT` | entero positivo / `9222` | Puerto de Chrome DevTools Protocol; `acceso_congreso.py`. |
| `NAV_PERFIL` | ruta / perfil dedicado de Brave | Perfil persistente aislado; vacío usa la ruta de perfil derivada de Flatpak; `acceso_congreso.py`. |
| `NAV_RETARDO_MIN` | real positivo / `5` s | Retardo mínimo entre navegaciones; además se rechaza un mínimo menor que 4 s. |
| `NAV_RETARDO_MAX` | real positivo / `15` s | Retardo máximo aleatorio entre navegaciones; debe ser ≥ mínimo. |
| `NAV_LOTE_MIN` | entero positivo / `30` | Tamaño mínimo de lote de navegación. |
| `NAV_LOTE_MAX` | entero positivo / `50` | Tamaño máximo de lote. |
| `NAV_PAUSA_LOTE_MIN` | entero positivo / `180` s | Pausa mínima entre lotes. |
| `NAV_PAUSA_LOTE_MAX` | entero positivo / `480` s | Pausa máxima entre lotes. |
| `NAV_MAX_DIA` | entero positivo / `600` | Presupuesto diario de navegaciones; también se expone en estado. |
| `NAV_MAX_CICLO` | entero positivo / `20` | Presupuesto por ciclo. |
| `NAV_VENTANA_INICIO` | entero positivo / `8` | Inicio de ventana horaria local del navegador. |
| `NAV_VENTANA_FIN` | entero positivo / `22` | Fin de ventana horaria; el acceso controlado usa hora Europe/Madrid. |
| `NAV_IDLE_CIERRE_MIN` | entero positivo / `10` min | Inactividad antes de cerrar proceso propio de Brave. |
| `SONDEO_REQUESTS_HORAS` | entero positivo / `24` | Intervalo de sondeo de `robots.txt` para volver a requests. |
| `OLLAMA_URL` | URL texto / `http://127.0.0.1:11434` | Endpoint local; el código valida/restringe el acceso al generador. |
| `OLLAMA_MODEL` | texto / `gemma3:4b` | Modelo local predeterminado, provisional; lo leen generación, bot, worker y scripts. |
| `OLLAMA_NUM_CTX` | entero positivo / `2048` | Tamaño de contexto enviado/configurado por el cliente de título; el pipeline BOE legado también lo lee. |
| `OLLAMA_TEMPERATURE` | real de 0 a 2 / `0.1` | Aleatoriedad de generación; validación en configuración. |
| `OLLAMA_SEED` | entero / `42` | Semilla de generación para reproducibilidad aproximada. |
| `OLLAMA_TIMEOUT` | real positivo / `300` s | Timeout de generación local. |
| `OLLAMA_KEEP_ALIVE` | texto / `30m` | Duración de permanencia del modelo cargado. |
| `OLLAMA_THINK` | booleano / `0` | Envía modo think cuando el cliente/modelo lo admite; no todos los modelos soportan el parámetro. |
| `EXPLICACION_TERMINOS_ACUSACION` | lista separada por comas / `corrupción,trama corrupta,fraude,malversación,estafa,irregularidad` | Términos que disparan atribución/verificación de acusaciones en títulos. |
| `EXPLICACION_ACUSACION_RESPALDO` | lista separada por comas / `múltiples tramas corruptas` | Términos/patrones que fuerzan respaldo sin llamar al modelo. |
| `EXPLICACION_ACTIVO` | booleano / `1` | Activa worker, botones y generación automática; `main.py`, `bot.py`, `teclados.py`. |
| `EXPLICACION_COLA_MAX` | entero positivo / `500` | Capacidad de la cola de trabajo del worker. |
| `EXPLICACION_LOTE_ARRANQUE` | entero positivo / `30` | Máximo inicial de títulos recientes que se encolan al arrancar. |
| `EXPLICACION_MAX_POR_CHAT_HORA` | entero positivo / `10` | Cuota horaria de solicitudes por chat; `bot.py`. |
| `EXPLICACION_SOLICITUDES_MAX_POR_CHAT` | entero positivo / `3` | Solicitudes simultáneas pendientes por chat. |
| `EXPLICACION_SOLICITUD_CADUCIDAD_HORAS` | entero positivo / `48` | Caducidad de solicitudes persistentes; `explicacion_service.py`. |

`config.py` valida los valores positivos, booleanos y enumerados durante su carga; `OLLAMA_TEMPERATURE` debe quedar entre 0 y 2, `NAV_RETARDO_MIN` no puede ser menor de 4 y `NAV_RETARDO_MAX` no puede ser menor que el mínimo. `ADMIN_CHAT_ID` acepta solo entero. En `.env.example` el token está deliberadamente vacío, no tiene valor de producción.

### Inventario reproducible de configuración (AST)

Esta tabla de nombres, expresiones predeterminadas y lectores se extrajo ejecutando `python3 scripts/verificar_documentacion.py --emitir-inventarios`. El script lee `config.py` con AST, localiza usos directos/importados y `getattr(config, "NOMBRE")`; no carga el módulo ni cambia archivos. La tabla anterior añade el efecto explicado en lenguaje de operación.

| Nombre | Tipo inferido | Valor/expresión en código | Lectores por módulo (AST) |
|---|---|---|---|
| `ACCESO_CONGRESO` | texto/mixto | `os.getenv('ACCESO_CONGRESO', 'auto').strip().lower()` | `acceso_congreso.py, config.py` |
| `ADMIN_CHAT_ID` | opcional | `None` | `bot.py` |
| `BACKUP_DB_DIR` | Path | `Path(os.getenv('BACKUP_DB_DIR', 'backups'))` | `main.py, scripts/backup_db.py, scripts/generar_explicaciones.py` |
| `BACKUP_DB_INTERVAL_HOURS` | numérico | `int(_positive_number('BACKUP_DB_INTERVAL_HOURS', '24', int))` | `main.py` |
| `BACKUP_DB_RETENTION` | numérico | `int(_positive_number('BACKUP_DB_RETENTION', '7', int))` | `main.py, scripts/backup_db.py` |
| `BOE_DIAS_MAX_REINTENTO` | numérico | `int(_positive_number('BOE_DIAS_MAX_REINTENTO', '45', int))` | `main.py` |
| `BOE_VENTANA_DIAS_LEYES` | numérico | `int(_positive_number('BOE_VENTANA_DIAS_LEYES', '30', int))` | `scraper.py` |
| `BOE_VENTANA_DIAS_RDL` | numérico | `int(_positive_number('BOE_VENTANA_DIAS_RDL', '7', int))` | `scraper.py` |
| `DB_PATH` | Path | `Path(os.getenv('DB_PATH', 'transparencia.db'))` | `database.py, explicacion_service.py, main.py, scripts/auditoria.py, scripts/backup_db.py, scripts/generar_explicaciones.py, scripts/importar_padron.py, scripts/preview_pantallas.py, scripts/reconciliar_diputados.py, scripts/resolver_revision.py, scripts/verificar_integridad.py` |
| `DEMO_MODE` | booleano | `_boolean('DEMO_MODE', '0')` | `database.py` |
| `DETALLE_MAX_INTENTOS_RED` | numérico | `int(_positive_number('DETALLE_MAX_INTENTOS_RED', '3', int))` | `database.py` |
| `DETALLE_REINTENTO_SIN_DETALLE_HORAS` | numérico | `int(_positive_number('DETALLE_REINTENTO_SIN_DETALLE_HORAS', '24', int))` | `database.py` |
| `DETALLE_VENTANA_SIN_DETALLE_DIAS` | numérico | `int(_positive_number('DETALLE_VENTANA_SIN_DETALLE_DIAS', '14', int))` | `database.py` |
| `EXPLICACION_ACTIVO` | booleano | `_boolean('EXPLICACION_ACTIVO', '1')` | `bot.py, main.py, teclados.py` |
| `EXPLICACION_ACUSACION_RESPALDO` | texto/mixto | `tuple((term.strip() for term in os.getenv('EXPLICACION_ACUSACION_RESPALDO', 'múltiples tramas corruptas').split(',') if term.strip()))` | `explicacion_titulos.py` |
| `EXPLICACION_COLA_MAX` | numérico | `int(_positive_number('EXPLICACION_COLA_MAX', '500', int))` | `explicacion_service.py` |
| `EXPLICACION_LOTE_ARRANQUE` | numérico | `int(_positive_number('EXPLICACION_LOTE_ARRANQUE', '30', int))` | `explicacion_service.py` |
| `EXPLICACION_MAX_POR_CHAT_HORA` | numérico | `int(_positive_number('EXPLICACION_MAX_POR_CHAT_HORA', '10', int))` | `bot.py` |
| `EXPLICACION_SOLICITUDES_MAX_POR_CHAT` | numérico | `int(_positive_number('EXPLICACION_SOLICITUDES_MAX_POR_CHAT', '3', int))` | `bot.py` |
| `EXPLICACION_SOLICITUD_CADUCIDAD_HORAS` | numérico | `int(_positive_number('EXPLICACION_SOLICITUD_CADUCIDAD_HORAS', '48', int))` | `explicacion_service.py` |
| `EXPLICACION_TERMINOS_ACUSACION` | texto/mixto | `tuple((term.strip() for term in os.getenv('EXPLICACION_TERMINOS_ACUSACION', 'corrupción,trama corrupta,fraude,malversación,estafa,irregularidad').split(',') if term.strip()))` | `explicacion_titulos.py` |
| `LOG_BACKUP_COUNT` | numérico | `int(_positive_number('LOG_BACKUP_COUNT', '5', int))` | `config.py` |
| `LOG_FILE` | Path | `Path(os.getenv('LOG_FILE', 'logs/congreso.log'))` | `bot.py, config.py` |
| `LOG_LEVEL` | texto/mixto | `os.getenv('LOG_LEVEL', 'INFO').upper()` | `config.py` |
| `LOG_MAX_BYTES` | numérico | `int(_positive_number('LOG_MAX_BYTES', '5242880', int))` | `config.py` |
| `MAX_BOE_SUMARIOS_POR_CICLO` | numérico | `int(_positive_number('MAX_BOE_SUMARIOS_POR_CICLO', '30', int))` | `main.py` |
| `MAX_DETALLES_POR_CICLO` | numérico | `int(_positive_number('MAX_DETALLES_POR_CICLO', '30', int))` | `main.py` |
| `MAX_SEGUIMIENTOS` | numérico | `int(_positive_number('MAX_SEGUIMIENTOS', '20', int))` | `bot.py, database.py` |
| `NAV_CDP_PORT` | numérico | `int(_positive_number('NAV_CDP_PORT', '9222', int))` | `acceso_congreso.py` |
| `NAV_COMANDO` | texto/mixto | `os.getenv('NAV_COMANDO', 'flatpak run com.brave.Browser').strip()` | `acceso_congreso.py` |
| `NAV_IDLE_CIERRE_MIN` | numérico | `int(_positive_number('NAV_IDLE_CIERRE_MIN', '10', int))` | `acceso_congreso.py` |
| `NAV_LOTE_MAX` | numérico | `int(_positive_number('NAV_LOTE_MAX', '50', int))` | `acceso_congreso.py` |
| `NAV_LOTE_MIN` | numérico | `int(_positive_number('NAV_LOTE_MIN', '30', int))` | `acceso_congreso.py` |
| `NAV_MAX_CICLO` | numérico | `int(_positive_number('NAV_MAX_CICLO', '20', int))` | `acceso_congreso.py` |
| `NAV_MAX_DIA` | numérico | `int(_positive_number('NAV_MAX_DIA', '600', int))` | `acceso_congreso.py, bot.py` |
| `NAV_PAUSA_LOTE_MAX` | numérico | `int(_positive_number('NAV_PAUSA_LOTE_MAX', '480', int))` | `acceso_congreso.py` |
| `NAV_PAUSA_LOTE_MIN` | numérico | `int(_positive_number('NAV_PAUSA_LOTE_MIN', '180', int))` | `acceso_congreso.py` |
| `NAV_PERFIL` | texto/mixto | `_nav_perfil or str(Path.home() / '.var/app/com.brave.Browser/config/congreso-bot-profile')` | `acceso_congreso.py` |
| `NAV_RETARDO_MAX` | numérico | `float(_positive_number('NAV_RETARDO_MAX', '15', float))` | `acceso_congreso.py, config.py` |
| `NAV_RETARDO_MIN` | numérico | `float(_positive_number('NAV_RETARDO_MIN', '5', float))` | `acceso_congreso.py, config.py` |
| `NAV_VENTANA_FIN` | numérico | `int(_positive_number('NAV_VENTANA_FIN', '22', int))` | `acceso_congreso.py` |
| `NAV_VENTANA_INICIO` | numérico | `int(_positive_number('NAV_VENTANA_INICIO', '8', int))` | `acceso_congreso.py` |
| `OLLAMA_KEEP_ALIVE` | texto/mixto | `os.getenv('OLLAMA_KEEP_ALIVE', '30m').strip()` | `explicacion_titulos.py, resumenes_boe.py` |
| `OLLAMA_MODEL` | texto/mixto | `os.getenv('OLLAMA_MODEL', 'gemma3:4b').strip()` | `bot.py, explicacion_titulos.py, main.py, resumenes_boe.py, scripts/evaluar_explicaciones.py, scripts/generar_explicaciones.py, scripts/preview_pantallas.py` |
| `OLLAMA_NUM_CTX` | numérico | `int(_positive_number('OLLAMA_NUM_CTX', '2048', int))` | `explicacion_titulos.py, resumenes_boe.py` |
| `OLLAMA_SEED` | numérico | `int(os.getenv('OLLAMA_SEED', '42'))` | `explicacion_titulos.py, resumenes_boe.py` |
| `OLLAMA_TEMPERATURE` | numérico | `float(os.getenv('OLLAMA_TEMPERATURE', '0.1'))` | `config.py, explicacion_titulos.py, resumenes_boe.py` |
| `OLLAMA_THINK` | booleano | `_boolean('OLLAMA_THINK', '0')` | `explicacion_titulos.py, resumenes_boe.py` |
| `OLLAMA_TIMEOUT` | numérico | `float(_positive_number('OLLAMA_TIMEOUT', '300', float))` | `explicacion_titulos.py, resumenes_boe.py` |
| `OLLAMA_URL` | texto/mixto | `os.getenv('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')` | `bot.py, explicacion_titulos.py, main.py, resumenes_boe.py` |
| `REQUEST_TIMEOUT` | numérico | `_positive_number('REQUEST_TIMEOUT', '10', float)` | `acceso_congreso.py, scraper.py` |
| `RESUMEN_ACTIVO` | booleano | `False` | `sin lector activo detectado (constante legacy)` |
| `RESUMEN_COLA_MAX` | entero | `10` | `sin lector activo detectado (constante legacy)` |
| `RESUMEN_CONCURRENCIA` | entero | `1` | `sin lector activo detectado (constante legacy)` |
| `RESUMEN_MAX_LLAMADAS` | entero | `6` | `resumenes_boe.py` |
| `RESUMEN_MAX_POR_CHAT_HORA` | entero | `5` | `sin lector activo detectado (constante legacy)` |
| `RESUMEN_MAX_SEGUNDOS` | real | `300.0` | `resumenes_boe.py` |
| `RESUMEN_MAX_SEGUNDOS_PETICION` | real | `120.0` | `resumenes_boe.py` |
| `SONDEO_REQUESTS_HORAS` | numérico | `int(_positive_number('SONDEO_REQUESTS_HORAS', '24', int))` | `acceso_congreso.py` |
| `TELEGRAM_BOT_TOKEN` | texto/mixto | `definida indirectamente` | `config.py (entorno)` |
| `UPDATE_INTERVAL_HOURS` | numérico | `_positive_number('UPDATE_INTERVAL_HOURS', '6', int)` | `main.py` |
| `VOTACIONES_DIAS_ATRAS` | numérico | `int(_positive_number('VOTACIONES_DIAS_ATRAS', '7', int))` | `main.py` |

### Constantes `RESUMEN_*`: compatibilidad de código legado

Estas constantes se asignan literalmente dentro de `config.py`; no se leen desde `.env` y no son configuración operativa vigente. Se conservan porque `resumenes_boe.py` todavía contiene el pipeline legacy de texto BOE.

| Constante fija | Valor de código | Uso legado |
|---|---:|---|
| `RESUMEN_ACTIVO` | `False` | Bandera declarativa desactivada; el flujo habitual no la arranca desde `main.py`. |
| `RESUMEN_CONCURRENCIA` | `1` | Concurrencia contemplada por el módulo histórico. |
| `RESUMEN_COLA_MAX` | `10` | Capacidad del flujo histórico. |
| `RESUMEN_MAX_POR_CHAT_HORA` | `5` | Límite histórico por chat. |
| `RESUMEN_MAX_LLAMADAS` | `6` | Máximo de llamadas históricas al modelo. |
| `RESUMEN_MAX_SEGUNDOS` | `300.0` | Tope de tiempo histórico. |
| `RESUMEN_MAX_SEGUNDOS_PETICION` | `120.0` | Tope histórico de petición. |

No confundir con `EXPLICACION_*`, que configura la generación de títulos actual. El pipeline de texto BOE y sus pruebas permanecen en el repositorio y las tablas/cachés se conservan; no se borran por estar fuera del recorrido de usuario actual.

## Pantallas y navegación

```mermaid
flowchart TD
    Inicio[Inicio] --> Normas[Leyes y decretos]
    Inicio --> Votos[Votaciones]
    Inicio --> Buscar[Buscar]
    Inicio --> Avisos[Avisos y seguimientos]
    Inicio --> Ayuda[Ayuda / Fuentes / Glosario]
    Normas --> Filtros[Categoría y páginas]
    Filtros --> FichaNorma[Ficha de norma]
    FichaNorma --> VotosNorma[Votaciones relacionadas]
    FichaNorma --> ExpNorma[Explicación / solicitud]
    Votos --> Recientes[Recientes]
    Votos --> Calendario[Meses con datos]
    Calendario --> Dia[Día con votaciones]
    Recientes --> FichaVoto[Ficha de votación]
    Dia --> FichaVoto
    VotosNorma --> FichaVoto
    FichaVoto --> Grupos[Grupos y recuentos]
    Grupos --> ListaGrupo[Diputados por sentido]
    ListaGrupo --> FichaDiputado[Ficha de diputado]
    Buscar --> FichaNorma
    Buscar --> FichaVoto
    Buscar --> FichaDiputado
    FichaVoto --> ExpVoto[Explicación / solicitud]
    Avisos --> Seguimientos[Seguir o dejar de seguir]
```

La aplicación edita el mensaje actual en callbacks en vez de enviar un mensaje nuevo por cada paso, salvo avisos/notificaciones y mensajes que deban partirse. Se conservan comandos ocultos por compatibilidad. La lista visible de comandos está en `docs/ESTADO.md` (d) y la implementación efectiva en `bot.configurar_handlers`.

### Callback data: formas generadas desde AST

La tabla de abajo reproduce los patrones literales de `_CALLBACK_PATTERNS` en `callbacks.py`, extraídos por AST; la regeneración sale por stdout con el script mencionado. `callback_handler` decodifica el payload y despacha las acciones. La columna “Uso” identifica el destino de navegación por acción; las ramas concretas están en `bot.py:callback_handler`. Patrones entre paréntesis son regex, no texto literal que se envía en el botón.

| Acción AST | Patrón validado | Uso en pantalla |
|---|---|---|
| `home` | `m:home` | Inicio. |
| `search` | `m:search` | Búsqueda general. |
| `deputy_search` | `m:deputies` | Búsqueda de diputados. |
| `alerts` | `m:alerts` | Preferencias de avisos. |
| `glossary` | `m:glossary` | Glosario. |
| `law_menu` | `l:menu` | Menú de normas. |
| `law_list` | `l:list:(all|dec|ley|lo):(\d+)` | Categoría y página de normas. |
| `law_item` | `l:item:(\d+)` | Ficha de norma por ID interno. |
| `law_full_title` | `l:full:(\d+)` | Título completo. |
| `law_explanation` | `l:exp:(\d+)` | Mostrar explicación/respaldo guardado. |
| `law_request` | `l:req:(\d+)` | Solicitar generación de explicación. |
| `law_votes` | `l:votes:(\d+)` | Votaciones asociadas a norma. |
| `vote_menu` | `v:menu` | Menú de votaciones. |
| `vote_list` | `v:list:(\d+)` | Página de votaciones recientes. |
| `vote_item` | `v:item:(\d+)` | Ficha de votación. |
| `vote_full_title` | `v:full:(\d+)` | Título completo de votación. |
| `vote_meaning` | `v:meaning:(\d+)` | Significado del tipo/sentido. |
| `vote_explanation` | `v:exp:(\d+)` | Mostrar explicación/respaldo. |
| `vote_request` | `v:req:(\d+)` | Solicitud persistente de explicación. |
| `explanation_report` | `e:report:(l\|v):(\d+)` | Informe anónimo sobre explicación. |
| `explanation_wait` | `x:wait` | Aviso de que se notificará al terminar. |
| `vote_groups` | `v:grp:(\d+)` | Resumen por grupos. |
| `vote_date` | `v:date:(\d{8}):(\d+)` | Votaciones por día y página. |
| `vote_group` | `v:group:(\d+):(\d+)` | Grupo por índice en votación. |
| `vote_deputies` | `v:dip:(\d+):(\d+):(s\|n\|a\|x):(\d+)` | Diputados por grupo/sentido/página. |
| `deputy_item` | `d:item:(\d+)` | Ficha de diputado. |
| `deputy_votes` | `d:votes:(\d+):(\d+)` | Votos de diputado y página. |
| `deputy_filter` | `d:f:(\d+):(s\|n\|a\|x\|t):(\d+)` | Filtrar votos por sentido o total. |
| `deputy_vote` | `v:dv:(\d+):(\d+):(s\|n\|a\|x\|t):(\d+)` | Ficha de voto con contexto del diputado. |
| `deputy_vote_groups` | `v:dg:(\d+):(\d+):(s\|n\|a\|x\|t):(\d+)` | Grupos desde contexto de diputado. |
| `deputy_group` | `v:gb:(\d+):(\d+):(\d+):(s\|n\|a\|x):(\d+)` | Diputado/grupo con posición de retorno. |
| `group_deputies` | `v:dl:(\d+):(\d+):(\d+):(s\|n\|a\|x):(\d+)` | Lista paginada de diputados de grupo. |
| `group_deputy` | `d:g:(\d+):(\d+):(\d+):(s\|n\|a\|x):(\d+)` | Ficha de diputado desde lista de grupo. |
| `norma_vote` | `v:n:(\d+):(\d+)` | Votación desde ficha de norma; conserva IDs para retorno. |
| `norma_other_votes` | `v:no:(\d+):(\d+):(\d+)` | Otras votaciones de norma en contexto de diputado. |
| `date_months` | `d:months:(\d+)` | Página de meses disponibles. |
| `calendar` | `d:cal:(\d{6})` | Mes del calendario. |
| `calendar_day` | `d:day:(\d{8})` | Día del calendario. |
| `help` | `i:help` | Ayuda. |
| `help_detail` | `i:help:detail` | Detalle de ayuda. |
| `sources` | `i:sources` | Fuentes. |
| `sources_detail` | `i:sources:detail` | Detalle de fuentes. |
| `follow_add` | `f:add:(\d+)` | Añadir seguimiento. |
| `follow_remove` | `f:del:(\d+)` | Eliminar seguimiento. |
| `follow_list` | `f:list:(\d+)` | Página de seguimientos. |
| `follow_toggle` | `f:toggle` | Alternar avisos globales. |
| `follow_clear` | `f:clear` | Confirmar borrado de datos. |
| `follow_clear_confirm` | `f:clear:yes` | Borrar datos tras confirmación. |

`callbacks.codificar_callback` exige acción conocida, argumentos del número esperado, formato válido, fechas/calendario válidos y un máximo de 64 bytes UTF-8. `decodificar_callback` rechaza payloads inválidos y excesos; `bot.py` además admite los antiguos formatos `vg:<id>`, `dp:<id>` y `dg:<id>:<prefijo>` para compatibilidad. IDs internos viajan en callback para recuperar filas, pero las fichas visibles usan referencias públicas y no imprimen el ID. [código: `callbacks.py`, `bot.py:callback_handler`]

Los parámetros necesarios para volver por la navegación de diputado/grupo/norma se codifican en callbacks como `v:dv`, `v:dg`, `v:dl`, `d:g`, `v:n` y `v:no`; se evita una pila global que podría mezclar recorridos de distintos chats. **Motivo inferido:** incluir los datos mínimos en botones permite que callbacks sean autocontenidos ante mensajes editados. No todo el contexto es stateless: el origen de la explicación se guarda en `context.user_data` y vuelve a un padre lógico por defecto si no existe.

### Presentación y límites de Telegram

- Los textos externos se escapan para HTML con `html.escape`/helpers de presentación. Los enlaces son tipados y se desactiva la vista previa; el título completo se abre por botón en vez de depender de una etiqueta expandable no verificada.
- La pantalla Telegram se limita a 4096 caracteres y se divide respetando bloques HTML; `callback_data` tiene máximo 64 bytes UTF-8. Las listas habituales son de cinco elementos; páginas nominales también de cinco, salvo listas de grupo que muestran ocho.
- Emojis permitidos como iconos neutrales: 📜 🗳️ 📅 🔎 🔔 🔕 ℹ️ 📚 👥 🙋 📄 🔗 🏠 ◀ ▶. Prohibidos por regla permanente: círculos o marcas de color y ✅ ❌ 👍 👎. [doc: `docs/ESTADO.md` (a), (k)]
- Las horas se expresan en Europe/Madrid; las fechas se presentan en español. Los textos no sustituyen publicaciones oficiales ni muestran IDs internos.

## Correspondencia de prefijos manejados

El dispatcher registra regex de grupo `^m:`, `^l:`, `^(?:v:|vg:)`, `^(?:d:|dp:|dg:)`, `^i:`, `^f:`, `^e:` y `^x:`; luego el decodificador tipado comprueba la acción. `vg`, `dp` y `dg` son compatibilidad antigua, no patrones de `_CALLBACK_PATTERNS`. [código: `bot.py:configurar_handlers`, `callbacks.py:decodificar_callback`]
