# Arquitectura, principios y ciclo de trabajo

## Principios comprobables

| Principio | Aplicación observada | Motivo y origen |
|---|---|---|
| Neutralidad | Se presentan categorías, resultados y sentidos de voto con vocabulario factual; no se comparan diputados ni se asignan etiquetas de mérito. | Regla expresa en `docs/ESTADO.md` (a); se aplica en `categorias.py`, `decision.py` y `presentacion.py`. |
| Respeto a las fuentes | El acceso al Congreso verifica robots, incluye un User-Agent identificable, regula ritmo, almacena respuestas y registra bloqueos; no usa proxy, stealth ni resolución de CAPTCHA. | Regla expresa en `docs/ESTADO.md` (a), `README.md` y `docs/permiso_congreso.md`; el detalle se implementa en `acceso_congreso.py`. |
| Datos reales por defecto | `DEMO_MODE` vale 0; la migración elimina registros marcados como demo y solo si se activa el modo demo y no hay datos se insertan ejemplos marcados. | Código: `config.py:DEMO_MODE`, `database.py:migrar_db`. |
| No ocultar incertidumbre | Detalle nominal faltante o no validado se representa como no disponible/pendiente; las filas nominales se aceptan solo después de comprobar consistencia con totales. | Código: `scraper.py:validar_detalle_con_html`, `database.py:guardar_detalle_votacion`; doc: `docs/ESTADO.md` (f), (g). |
| Persistencia local | Los registros operativos viven en SQLite; cachés/estado de acceso y glosario viven en el árbol local de `data/`. | Código: `database.py`, `acceso_congreso.py`, `explicacion_titulos.py`. **Motivo inferido:** mantener disponibilidad y evitar descargar repetidamente recursos, coherente con la política de caché documentada. |
| Explicaciones acotadas | Ollama recibe un título, contexto determinista y definiciones aplicables; los controles mecánicos rechazan resultados que infringen reglas y se conserva un respaldo factual. No hay revisión humana antes de mostrar un resultado `ok`. | Código: `explicacion_titulos.py`, `explicacion_service.py`; decisión explícita en `docs/ESTADO.md` (xiii). La ausencia de revisión manual es un límite, no una garantía de fidelidad semántica. |
| Copias antes de cambios de esquema/lotes | Migración y generador por lotes crean y verifican copias SQLite; los lotes de explicaciones sincronizan el modelo mediante lock. | Código: `database.py:_backup_before_migration`, `scripts/generar_explicaciones.py:crear_copia_verificada`; doc: `docs/ESTADO.md` (w), (xi), (xiii). |
| Límites de Telegram | Texto externo se escapa como HTML, la salida se trocea y `callback_data` valida el máximo de 64 bytes. | Código: `presentacion.py`, `bot.py:dividir_mensaje`, `callbacks.py:codificar_callback`; reglas en `docs/ESTADO.md` (a). |

## Mapa de arquitectura

```mermaid
flowchart LR
    Congreso[Fuentes oficiales del Congreso] --> Acceso[acceso_congreso]
    BOE[Sumarios oficiales del BOE] --> Scraper[scraper]
    Acceso --> Scraper
    Scraper --> Dominio[referencias y categorias]
    Scraper --> DB[(SQLite / database)]
    Dominio --> DB
    DB --> Decision[decision]
    DB --> Bot[bot / Telegram]
    Presentacion[presentacion] --> Bot
    Teclados[teclados + callbacks] --> Bot
    Main[main / tareas programadas] --> Scraper
    Main --> DB
    Main --> Decision
    Main --> Bot
    DB --> Worker[explicacion_service]
    Worker --> Titulos[explicacion_titulos]
    Prompts[explicacion_prompts + glosario local] --> Titulos
    Titulos --> Ollama[Ollama local]
    Titulos --> DB
    Scripts[scripts CLI] --> Scraper
    Scripts --> DB
```

**Fuentes.** Congreso: índices/páginas HTML, JSON de iniciativas y votos, XML/PDF de detalle nominal y ZIP/Diario asociados a la sesión. BOE: sumarios por fecha en JSON. La capa de acceso al Congreso está separada del parser; las rutas BOE pasan por las funciones BOE de `scraper.py`. [código: `acceso_congreso.py`, `scraper.py`]

**Acceso y scraping.** `acceso_congreso.py` concentra transporte, comprobación de robots, Brave/CDP, limitación, bloqueos y caché de congreso.es. `scraper.py` conoce la estructura de páginas y formatos oficiales y convierte respuestas en registros de dominio. El BOE conserva un matcher estricto de disposición y fecha y un pipeline de extracción de texto legacy separado. [código: `acceso_congreso.py`, `scraper.py`, `boe_textos.py`, `resumenes_boe.py`]

**Dominio y persistencia.** `referencias.py` extrae/normaliza referencias legales; `categorias.py` asigna tipos/etiquetas neutrales; `database.py` contiene esquema, migración, consultas y escrituras. La clave pública de voto es `(legislatura, sesión, número)`; el `id` SQLite es técnico. [código: `referencias.py`, `categorias.py`, `database.py`; doc: `docs/ESTADO.md` (f)]

**Presentación y bot.** `presentacion.py` forma pantallas HTML; `teclados.py` construye botones; `callbacks.py` valida sus payloads; `bot.py` conecta comandos y acciones de Telegram. `decision.py` compone novedades para notificaciones; `main.py` coordina el ciclo. [código: módulos citados]

**IA local y scripts.** `explicacion_service.py` serializa y encola trabajo; `explicacion_titulos.py` normaliza, genera y verifica; `explicacion_prompts.py` guarda instrucciones/versiones; el modelo se consume por HTTP local a Ollama. `scripts/` ofrece operaciones de backfill, auditoría, copias, importación y lotes. Consulta [la referencia núcleo](04_modulos_nucleo_datos.md), [la referencia de Telegram](05_modulos_nucleo_telegram.md), [IA/legado/tests](06_ia_local_legado_y_pruebas.md), [operación y decisiones](07_operacion_decisiones_y_glosario.md) y el [índice AST](08_inventario_ast.md).

## Arranque y día normal

1. `main.main()` crea la aplicación Telegram; `crear_aplicacion()` registra handlers y tareas repetidas. La actualización y el backup no se ejecutan inmediatamente: su primer disparo se programa tras el intervalo configurado. [código: `main.py:crear_aplicacion`]
2. `post_init` llama `database.init_db()` —que ejecuta migraciones— y, si `EXPLICACION_ACTIVO=1`, inicia `ExplicacionWorker`. El worker intenta precalentar Ollama, recupera solicitudes pendientes y encola títulos recientes. [código: `main.py:_post_init`, `explicacion_service.py:ExplicacionWorker.run`]
3. En una actualización ordinaria, `_scheduled_update` llama `actualizar_datos`: consulta novedades, comprueba bloqueos, compara con la línea base, guarda datos y solicita explicaciones recientes; después intenta enlazar publicaciones BOE y enviar eventos que correspondan. También refresca padrón/detalles recientes. [código: `main.py:actualizar_datos`]
4. `_process_recent_votes` cubre los últimos `VOTACIONES_DIAS_ATRAS` días y procesa como máximo `MAX_DETALLES_POR_CICLO` detalles; el parser busca JSON, XML y PDF, valida los recuentos contra HTML y persiste únicamente los aceptados. [código: `main.py:_process_recent_votes`, `scraper.py:obtener_detalle_votacion`]
5. Se usa una línea base: la primera instantánea completa guarda datos sin notificaciones históricas; los ciclos posteriores generan avisos para novedades. La reserva de `evento_clave` impide duplicados por destinatario. [código: `main.py:actualizar_datos`, `_notify_events`; `database.py:reservar_aviso`]
6. La tarea de backup automática llama `backup_database` al intervalo configurado y aplica retención. Las tareas de migración y el generador de explicaciones tienen además copias verificadas propias. [código: `main.py:_scheduled_backup`, `scripts/backup_db.py`, `scripts/generar_explicaciones.py`]
7. El worker procesa solicitudes y lote de cobertura con concurrencia uno; la explicación se registra por título/modelo/prompt/glosario y estado. Un rechazo mantiene el texto básico y diagnóstico; un bloqueo transitorio de Ollama se reintenta con backoff. [código: `explicacion_service.py`, `database.py:guardar_explicacion_titulo`]

```mermaid
sequenceDiagram
    participant TG as Telegram / JobQueue
    participant Main as main.actualizar_datos
    participant Scr as scraper
    participant DB as database / SQLite
    participant Dec as decision
    participant Bot as bot / Telegram
    participant Worker as ExplicacionWorker
    participant IA as Ollama local
    TG->>Main: _scheduled_update
    Main->>Scr: obtener_noticias_o_leyes
    Scr-->>Main: normas y votaciones
    Main->>DB: comparar línea base y guardar registros
    Main->>Scr: detalles pendientes, orden JSON / XML / PDF
    Scr->>Scr: validar_detalle_con_html
    Scr->>DB: guardar_detalle_votacion si valida
    Main->>DB: guardar enlaces BOE detectados
    Main->>Dec: crear_evento_votacion / crear_evento_boe
    Main->>Bot: _notify_events
    Bot->>DB: destinatarios y reservar_aviso
    Bot-->>TG: mensaje factual y teclado
    Main->>Worker: enqueue_after_update
    Worker->>IA: generar explicación local (si procede)
    IA-->>Worker: salida estructurada
    Worker->>DB: verificar resultado y guardar estado
```

## Recorridos principales (índice de secuencias)

Los seis recorridos solicitados se describen a continuación y en sus secuencias Mermaid; los contratos y casos límite se desarrollan en las fichas de módulos enlazadas desde `FUNCIONAMIENTO.md`.

1. **Votación nueva → aviso:** `actualizar_datos` → `scraper.obtener_noticias_o_leyes` → `_new_votes`/`_save_records` → `database.guardar_votacion` → `_process_recent_votes` → `scraper.obtener_detalle_votacion` → `validar_detalle_con_html` → `_notify_subscribers` → `decision.crear_evento_votacion` → `_notify_events` → `database.reservar_aviso` → `Bot.send_message`. La clave evento y la línea base determinan si se avisa.
2. **Leyes y decretos → ficha:** `/leyes` o `l:menu` → `l:list:<categoria>:<pagina>` → `database.obtener_normas_categoria` → `presentacion.lista_normas` → `l:item:<id>` → `database.obtener_norma_por_id` / `votaciones_de_norma` → `presentacion.ficha_norma`.
3. **Solicitud de explicación:** `l:req:<id>`/`v:req:<id>` → `callback_handler` → `_request_explanation_callback` → registro/caché/cuota → `database.crear_solicitud_explicacion` → `ExplicacionWorker.enqueue` → `_generate` → `verificar_explicacion` → guardar/notificar; solicitud temporal eliminada tras entrega.
4. **Lote:** `scripts/generar_explicaciones.py:main` → `ejecutar` → `crear_copia_verificada` → lista de títulos únicos → lock → `OllamaTituloClient`/`_generate` → verificador → persistencia.
5. **Acceso Congreso:** parser → `acceso_congreso.obtener` → robots/caché → `TransporteRequests` o respaldo permitido a `TransporteNavegador` CDP → resultado; el 403/429 registra estado y el ciclo no guarda una actualización incompleta ni notifica.
6. **Migración:** `database.init_db` → `migrar_db` → checkpoint y `_backup_before_migration` → `Connection.backup` → integridad y sumas lógicas → pasos de esquema → `schema_version`.

### Secuencias de navegación, generación, acceso y migración

La secuencia anterior cubre el descubrimiento y aviso de una votación. Estos diagramas complementan los otros cinco recorridos:

**2. Menú “Leyes y decretos” hasta ficha**

```mermaid
sequenceDiagram
    actor U as Usuario
    participant B as bot.callback_handler
    participant D as database
    participant P as presentacion
    participant K as teclados
    U->>B: /leyes o callback l:menu
    B->>P: menu_normas
    B->>K: menu_normas
    U->>B: l:list:categoria:pagina
    B->>D: obtener_normas_categoria
    D-->>B: filas de normas
    B->>P: lista_normas
    B->>K: lista_normas
    U->>B: l:item:id
    B->>D: obtener_norma_por_id + votaciones_de_norma
    D-->>B: norma y votaciones relacionadas
    B->>P: ficha_norma
    B->>K: ficha_norma
    B-->>U: edita el mensaje con ficha HTML
```

**3. Solicitud de explicación desde una ficha**

```mermaid
sequenceDiagram
    actor U as Usuario
    participant Bot as bot.callback_handler
    participant DB as database
    participant W as ExplicacionWorker
    participant G as explicacion_titulos
    participant O as Ollama local
    U->>Bot: l:req:id o v:req:id
    Bot->>DB: obtener registro, caché y solicitud previa
    Bot->>DB: crear_solicitud_explicacion(chat, hash, origen)
    Bot->>W: enqueue(item, requested=True)
    W->>G: _generate con lock compartido
    G->>O: generar con título y contexto permitido
    O-->>G: salida estructurada
    G->>G: verificar_explicacion y decidir ok/rechazado
    G->>DB: guardar resultado versionado
    W->>DB: listar solicitudes del hash
    W-->>U: notifica resultado o respaldo
    W->>DB: borrar solicitud tras entrega
```

**4. Generación de explicaciones por lotes**

```mermaid
sequenceDiagram
    actor Op as Operador local
    participant CLI as scripts/generar_explicaciones.py
    participant DB as SQLite
    participant Lock as generation_lock
    participant Gen as explicacion_service._generate
    participant O as Ollama local
    Op->>CLI: --limite / --incluir / --solo-pendientes
    CLI->>DB: wal_checkpoint(TRUNCATE), leer y copiar con Connection.backup
    CLI->>DB: verificar integridad, claves y sumas lógicas
    CLI->>Gen: explicacion_service.listar_titulos_unicos
    CLI->>Lock: adquirir lock exclusivo
    CLI->>O: prewarm
    loop título por título
        CLI->>Gen: generar y verificar
        Gen->>O: llamada local (si no es respaldo directo)
        O-->>Gen: salida
        Gen->>DB: persistir estado y controles
    end
    CLI-->>Op: recuento ok/rechazado/error/respaldo
```

**5. Acceso Congreso, bloqueo y backoff**

```mermaid
sequenceDiagram
    participant S as scraper
    participant A as acceso_congreso.GestorAcceso
    participant R as robots.txt
    participant Q as TransporteRequests
    participant N as TransporteNavegador CDP
    participant M as main
    S->>A: obtener(url, tipo)
    A->>R: consultar/usar regla robots cacheada
    alt robots permite y caché disponible
        A-->>S: respuesta cacheada
    else robots permite y requiere petición
        A->>Q: petición con User-Agent y ritmo mínimo
        alt respuesta correcta
            Q-->>A: contenido oficial
            A->>A: cachear por hash
            A-->>S: contenido
        else 403/429 o marca Akamai en modo auto
            A->>N: fallback autorizado, con presupuesto y ventana
            N-->>A: resultado del navegador o bloqueo
            A-->>S: resultado tipado
        end
    else robots no permite
        A-->>S: rechazo de acceso
    end
    S-->>M: estado de acceso y registros disponibles
    M->>M: 403 consecutivos: backoff 1h, 3h, 6h, 24h
    M-->>M: ciclo bloqueado: no guarda novedades ni envía avisos
```

**6. Migración con copia verificada**

```mermaid
sequenceDiagram
    participant Main as main._post_init
    participant Init as database.init_db / migrar_db
    participant DB as SQLite origen
    participant Bak as archivo .bak
    Main->>Init: iniciar aplicación
    Init->>DB: leer versión y estructura
    Init->>DB: wal_checkpoint(TRUNCATE)
    Init->>DB: calcular sumas lógicas por tabla
    Init->>Bak: Connection.backup
    Bak->>Bak: integrity_check + sumas lógicas
    Bak-->>Init: copia verificada o error que detiene migración
    Init->>DB: aplicar migraciones idempotentes
    Init->>DB: actualizar meta.schema_version
    Init-->>Main: BD lista
```

## Incertidumbres y discrepancias de arquitectura

- **Discrepancia de ritmo:** la regla permanente de `docs/ESTADO.md` (a) menciona al menos 1 s por dominio; `TransporteRequests` actual aplica un mínimo de 4 s a peticiones del Congreso. El README también describe el mínimo de 4 s. Se documenta el comportamiento de código, no se modifica la regla fuente.
- **Discrepancia de estado:** `docs/ESTADO.md` (b) atribuye manejo de robots y caché al scraper; el código actual delega acceso del Congreso a `acceso_congreso.py`.
- La interfaz de navegación guarda algunos parámetros directamente en `callback_data` (votación, diputado, grupo, sentido, página). El retorno de la explicación no es enteramente stateless: `bot.py` guarda el origen en `context.user_data["explanation_origins"]` y usa un retorno por defecto si no existe. Se detallará en la página de navegación; por tanto, la descripción histórica de que todo contexto está codificado no cubre todos los casos actuales. [código: `bot.py:_store_explanation_origin`, `_report_origin`; `teclados.py`]
