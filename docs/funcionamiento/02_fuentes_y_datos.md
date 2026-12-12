# Fuentes oficiales y modelo de datos

## Fuentes y formatos

| Fuente | Formato consumido | Uso | Acceso y límites |
|---|---|---|---|
| Iniciativas del Congreso | HTML de índice y JSON enlazado | Iniciativas aprobadas y metadatos de norma. El expediente se toma del enlace JSON con hash cuando la fuente no publica expediente parlamentario; `NUMERO_LEY` y `NUMERO_BOLETIN` son campos distintos. | `scraper.obtener_iniciativas_aprobadas`, con URLs de Congreso delegadas a `acceso_congreso`. El JSON actual no autoriza a interpretar números de boletín como expediente. |
| Votaciones del Congreso | HTML | Fecha, sesión, número público, título/orden del día, recuentos, resultado y enlaces asociados. | `scraper.obtener_votaciones`, `obtener_votaciones_fecha`, `parsear_votaciones_html`. |
| Detalle nominal | JSON, XML y PDF individual | Voto por diputado/grupo, sentido y marca telemática cuando está respaldada. | Orden de preferencia JSON → XML → PDF nominal; el detalle debe concordar con recuentos HTML antes de persistir. Un HTTP 403/Akamai no se sortea. |
| Sesión del Congreso | ZIP y Diario de Sesiones enlazados | Se conservan enlaces de sesión; el ZIP no se interpreta como detalle nominal si no hay prueba de que incluya nombres. | `sesiones.zip_url`/`diario_url`; no se reconstruyen votos a partir de ZIP con agregados o imágenes. |
| Diputados | JSON oficial y enlaces HTML asociados | Padrón y datos descriptivos disponibles para reconciliar votos. | `scraper.obtener_diputados_oficiales`; la importación de ficheros locales tiene scripts explícitos y no equivale a una descarga automática de datos no disponibles. |
| BOE | Sumario oficial JSON por fecha | Relacionar norma ya guardada con publicación BOE inequívoca. | `scraper.buscar_datos_publicacion_boe`; consulta Sección I por fecha y ventana, matcher estricto de referencia, disposición directa y fecha. Caché local por fecha. |
| Texto completo del BOE (legado) | HTML `txt.php` permitido por robots según el estudio local | Extracción local de metadatos/preámbulo/índice para el pipeline de resúmenes BOE que no está conectado al flujo habitual. | `boe_textos.BOEClient`; `xml.php` se descartó en el análisis documentado porque robots lo prohibía para el User-Agent propio. La API de legislación consolidada no cubría todos los documentos; se documentó un 404 real para dos ejemplos. |

El proyecto no elige fuentes informales para sustituir datos oficiales. El cruce BOE evita vincular una referencia solo porque aparece citada: exige título de disposición directa, fecha y candidato único. Los enlaces son informativos; para efectos jurídicos prevalece el texto oficial publicado. [código: `scraper.py:_disposition_info`, `buscar_datos_publicacion_boe`; doc: `docs/ESTADO.md` (j)]

## Transporte, bloqueos y caché

- `acceso_congreso.py:GestorAcceso` comprueba robots y usa una caché local cuyo nombre se deriva del SHA-256 de URL y tipo de contenido. Las respuestas cacheadas se sirven antes de otro transporte cuando la política permite caché.
- `TransporteRequests` configura User-Agent propio y mínimo de 4 segundos entre solicitudes. En modo `auto`, un bloqueo de `requests` puede activar una navegación controlada con Brave/CDP; cuando el navegador está seleccionado, se usa un sondeo periódico de `robots.txt` antes de volver a requests.
- `TransporteNavegador` reutiliza el perfil/instancia autorizados, tiene límites por ciclo/día y ventana horaria. El código no cambia identidad ni usa proxy, stealth o evasión. `scripts/sondear_acceso.py` limita sus pruebas; consulta el procedimiento y argumentos en [operación](07_operacion_decisiones_y_glosario.md) y [scripts](06_ia_local_legado_y_pruebas.md).
- Los bloqueos HTTP 403/429, páginas Akamai o referencias de bloqueo se conservan en estado/meta. `main.actualizar_datos` corta el ciclo bloqueado antes de persistir datos nuevos o enviar avisos y aplica backoff de 1, 3, 6 y 24 horas para 403 consecutivos.
- Para BOE, el sumario se cachea en `data/cache/boe/`; para extractos de texto del pipeline histórico se conservan `data/cache/boe_textos/` y subdirectorios. `data/cache/votaciones/` contiene recursos locales usados por detalles/backfill. Las cifras de archivos son una fotografía local de esta sesión, no garantías de instalación.

**Discrepancia de robots/ritmo:** `docs/ESTADO.md` (a) fija un mínimo general de 1 s; el transporte actual de Congreso impone mínimo de 4 s y el README también lo afirma. Los tiempos concretos no se extrapolan de una regla a la otra. Se conserva la discrepancia en [operación y decisiones](07_operacion_decisiones_y_glosario.md).

## Esquema entidad-relación vigente

El diagrama contiene únicamente claves y relaciones. No pretende mostrar todos los campos; el diccionario textual de abajo los enumera íntegramente. [BD: `transparencia.db`, inspeccionada con `mode=ro`]

```mermaid
erDiagram
    SESIONES {
        INTEGER id PK
        TEXT legislatura UK
        INTEGER numero UK
    }
    VOTACIONES {
        INTEGER id PK
        TEXT legislatura UK
        INTEGER sesion UK
        INTEGER numero_votacion UK
        INTEGER sesion_id FK
    }
    LEYES {
        INTEGER id PK
        TEXT expediente UK
    }
    DIPUTADOS {
        INTEGER id PK
        TEXT legislatura UK
        TEXT nombre_normalizado UK
    }
    GRUPOS {
        INTEGER id PK
        TEXT legislatura UK
        TEXT sigla UK
    }
    VOTOS_DIPUTADO {
        INTEGER votacion_id PK, FK
        INTEGER diputado_id PK, FK
        INTEGER grupo_id FK
    }
    VOTOS_GRUPO {
        INTEGER votacion_id PK, FK
        INTEGER grupo_id PK, FK
    }
    VOTACION_NORMA {
        INTEGER votacion_id PK, FK
        INTEGER norma_id PK, FK
    }
    GRUPOS_ALIAS {
        INTEGER id PK
        INTEGER grupo_id FK
    }
    DIPUTADOS_ALIAS {
        TEXT alias_normalizado PK
        INTEGER diputado_id FK
    }
    SEGUIMIENTOS {
        INTEGER chat_id UK
        INTEGER norma_id UK
    }
    AVISOS_ENVIADOS {
        INTEGER chat_id UK
        TEXT evento_clave UK
    }
    RESUMENES_BOE {
        INTEGER id PK
        INTEGER norma_id FK
    }
    RESUMENES_AVISOS_ERROR {
        INTEGER id PK
        INTEGER resumen_id FK
    }
    EXPLICACIONES_TITULO {
        INTEGER id PK
        TEXT texto_hash UK
        TEXT modelo UK
        TEXT prompt_version UK
        TEXT glosario_version UK
    }
    EXPLICACIONES_AVISOS_ERROR {
        INTEGER id PK
        INTEGER explicacion_id FK
    }
    EXPLICACIONES_SOLICITUDES {
        INTEGER id PK
        INTEGER chat_id UK
        TEXT texto_hash UK
    }
    META {
        TEXT clave PK
    }
    SUSCRIPTORES {
        INTEGER chat_id PK
    }
    BOE_TEXTOS {
        TEXT boe_id PK
    }

    SESIONES ||--o{ VOTACIONES : contiene
    VOTACIONES ||--o{ VOTOS_DIPUTADO : registra
    DIPUTADOS ||--o{ VOTOS_DIPUTADO : emite
    GRUPOS o|--o{ VOTOS_DIPUTADO : asigna
    VOTACIONES ||--o{ VOTOS_GRUPO : resume
    GRUPOS ||--o{ VOTOS_GRUPO : agrupa
    VOTACIONES ||--o{ VOTACION_NORMA : relaciona
    LEYES ||--o{ VOTACION_NORMA : corresponde
    GRUPOS ||--o{ GRUPOS_ALIAS : reconoce
    DIPUTADOS ||--o{ DIPUTADOS_ALIAS : reconoce
    LEYES ||--o{ RESUMENES_BOE : resume
    RESUMENES_BOE ||--o{ RESUMENES_AVISOS_ERROR : recibe
    EXPLICACIONES_TITULO ||--o{ EXPLICACIONES_AVISOS_ERROR : recibe
```

`UK` indica columnas sujetas a una restricción `UNIQUE` (la combinación de todas las columnas marcadas en una entidad). En `SEGUIMIENTOS` y `AVISOS_ENVIADOS`, la restricción real es compuesta, respectivamente `(chat_id,norma_id)` y `(chat_id,evento_clave)`. Las solicitudes son únicas por `(chat_id,texto_hash)`; las explicaciones por `(texto_hash,modelo,prompt_version,glosario_version)`. `meta` guarda pares clave/valor y `boe_textos` conserva metadatos de caché, sin FK. Las tablas `suscriptores` tampoco tienen FK; su `chat_id` es su PK.

## Diccionario de datos (columnas reales)

Abreviaturas: `I` entero, `T` texto, `R` real; `PK` clave primaria, `FK` clave foránea, `U` restricción única, `NN` no nulo, `NULL` nullable. En SQLite un `INTEGER PRIMARY KEY` puede aceptar NULL en la definición aunque SQLite asigne un identificador al insertar; los demás nullable se interpretan como dato ausente/no publicado o no aplicable. La nulabilidad procede de `PRAGMA table_info`; significados y procedencia se infieren del parser, persistencia y nombres de campos.

### Tablas operativas y de dominio

| Tabla / filas actuales | Campo (tipo/restricción) | Significado, procedencia y tratamiento de NULL |
|---|---|---|
| `leyes` / 194 | `id (I,PK)` | Identificador interno; asignado por SQLite, no mostrado al usuario. |
| | `expediente (T,NN,U)` | Clave de iniciativa almacenada; fuente del Congreso o fallback `json:<sha256>` para JSON sin expediente parlamentario. |
| | `titulo (T,NULL)` | Título de iniciativa oficial; NULL si la fuente no lo aportó. |
| | `fecha (T,NULL)` | Fecha asociada a la iniciativa; puede faltar en el registro fuente. |
| | `estado (T,NULL)` | Estado/tipo recibido y normalizado desde iniciativa; puede faltar. |
| | `resultado (T,NULL)` | Resultado publicado si se recibe; no se deduce cuando no está. |
| | `fuente_url (T,NULL)` | URL de origen oficial si se recibió. |
| | `boe_url (T,NULL)` | URL oficial BOE validada/enlazada; NULL significa que no hay enlace guardado. |
| | `es_demo (I,NULL,DEFAULT 0)` | Marca registros de demostración; el flujo habitual usa 0. |
| | `actualizado_en (T,NULL)` | Marca temporal de actualización/guardado; puede ser desconocida en registros heredados. |
| | `numero_ley (T,NULL)` | Campo de número de ley recibido, distinto del expediente. |
| | `numero_boletin (T,NULL)` | Número de boletín cuando la fuente lo publica; no es expediente. |
| | `fecha_boletin (T,NULL)` | Fecha del boletín según fuente. |
| | `referencia (T,NULL)` | Referencia normativa extraída del título; NULL si no se identifica de forma estricta. |
| | `categoria (T,NULL)` | Categoría asignada a partir de tipo/estado; puede faltar si no clasificable. |
| | `boe_id (T,NULL)` | Identificador de publicación BOE, si el matcher encuentra candidato único. |
| | `boe_fecha (T,NULL)` | Fecha de publicación BOE del candidato validado. |
| | `boe_detectado_en (T,NULL)` | Momento en que se detectó/guardó el enlace. |
| `votaciones` / 15 | `id (I,PK)` | Identificador interno técnico. |
| | `legislatura (T,NN)` | Legislatura oficial; parte de la clave pública. |
| | `sesion (I,NN)` | Número público de sesión; no es el `id` interno. |
| | `numero_votacion (I,NN)` | Número de votación dentro de sesión; completa la clave pública. |
| | `sesion_id (I,NN,FK)` | Referencia interna a `sesiones.id`. |
| | `fecha (T,NULL)` | Fecha publicada en página/votación; NULL si ausente. |
| | `expediente (T,NULL)` | Expediente relacionado cuando lo publica la fuente; no siempre existe para una votación. |
| | `titulo (T,NULL)` | Texto de votación/orden del día de la fuente; puede mezclar encabezado e iniciativa. |
| | `si`, `no`, `abstenciones`, `no_votan`, `presentes (I,NULL)` | Recuentos publicados. NULL significa que el dato no está disponible en fuente; `no_votan` no se inventa. |
| | `resultado (T,NULL)` | Etiqueta derivada de recuentos/fuente; ausencia conservada si no se calcula. |
| | `referencia (T,NULL)` | Referencia normativa extraída del título si existe. |
| | `tipo_votacion (T,NULL)` | Clasificación del título (p. ej. convalidación, moción, PNL); puede ser desconocida. |
| | `pdf_url`, `detalle_pdf_url`, `diario_url`, `xml_url`, `json_url`, `zip_url (T,NULL)` | Enlaces tipados independientes. NULL significa que esa ruta/formato no fue publicado/encontrado. |
| | `detalle_estado (T,NN,DEFAULT 'pendiente')` | Estado de obtención/validación del detalle (`pendiente`, `ok`, `sin_detalle`, `error_red`, `error_validacion`, etc.; los estados los asigna el flujo). |
| | `detalle_intentos (I,NN,DEFAULT 0)` | Número de intentos registrados; restringe reintentos según estado/configuración. |
| | `detalle_error (T,NULL)` | Diagnóstico de último fallo; NULL si no hay error guardado. |
| | `detalle_ultimo_intento (T,NULL)` | Marca temporal de intento; NULL si aún no se intentó. |
| | `detalle_fuente (T,NULL)` | Formato validado del detalle (JSON/XML/PDF); NULL sin detalle aceptado. |
| | `detalle_hash (T,NULL)` | Hash del detalle validado; NULL sin contenido persistido. |
| | `detalle_extraido_en (T,NULL)` | Momento de extracción aceptada. |
| | `modalidad (T,NULL,CHECK)` | Modalidad del registro, limitada a `electronica` o `llamamiento`; NULL si no está determinada. |
| | `es_demo (I,NN,DEFAULT 0)` | Marca de demo; los datos reales usan 0. |
| | `actualizado_en (T,NULL)` | Última actualización guardada, NULL si se desconoce. |
| | `titulo_iniciativa (T,NULL)` | Título separado de la iniciativa para explicar la votación; puede estar ausente cuando no se recuperó de JSON/HTML. |
| `sesiones` / 3 | `id (I,PK)` | Identificador interno. |
| | `legislatura (T,NN)` | Legislatura oficial; junto a `numero` forma la clave única. |
| | `numero (I,NN,U)` | Número oficial de sesión. |
| | `fecha (T,NULL)` | Fecha de sesión si está disponible. |
| | `zip_url`, `diario_url (T,NULL)` | Enlaces oficiales a paquete de sesión y Diario; NULL si no publicados. |
| `diputados` / 413 | `id (I,PK)` | Identificador interno del perfil. |
| | `legislatura (T,NN)` | Legislatura del perfil; integra la unicidad del nombre normalizado. |
| | `nombre (T,NN)` | Nombre tal como se conoce por padrón o registro de voto. |
| | `nombre_normalizado (T,NN,U)` | Clave normalizada para reconciliación; junto a legislatura es única. |
| | `circunscripcion`, `formacion_electoral (T,NULL)` | Datos del padrón; NULL cuando la fuente/registro de voto no los aporta. |
| | `fecha_alta`, `fecha_condicion_plena`, `fecha_alta_grupo`, `fecha_baja`, `fecha_baja_grupo (T,NULL)` | Fechas de estado/condición/grupo que publica el padrón; no se infieren si no constan. |
| | `estado`, `grupo`, `biografia (T,NULL)` | Datos descriptivos de padrón; NULL en perfiles derivados solo de una fila de voto. |
| | `origen (T,NN,CHECK,DEFAULT 'opendata')` | Procedencia del perfil: `opendata` o `votacion`. |
| | `revision (T,NULL,CHECK)` | Marca `por_revisar` para coincidencia pendiente; NULL significa sin marca pendiente. |
| `grupos` / 9 | `id (I,PK)` | Identificador interno de grupo. |
| | `legislatura`, `sigla (T,NN,U)` | Legislatura y sigla oficial/normalizada; la combinación es única. |
| | `nombre_oficial (T,NULL)` | Nombre oficial observado o mapeado desde fuente; NULL si no se dispone. |
| `grupos_alias` / 12 | `id (I,PK)` | Identificador interno del alias. |
| | `grupo_id (I,NN,FK)` | Grupo al que apunta. |
| | `alias (T,NN,U)` | Texto alternativo de grupo; único por grupo. |
| `diputados_alias` / 0 | `alias_normalizado (T,PK)` | Alias normalizado para resolver nombre ambiguo. |
| | `diputado_id (I,NN,FK)` | Perfil destino. |
| | `origen (T,NN)` | Procedencia/verificación que justificó el alias. |
| | `verificado (I,NN,CHECK,DEFAULT 0)` | Indicador binario de verificación. |
| | `creado_en (T,NN)` | Momento de registro. |
| `votos_grupo` / 117 | `votacion_id (I,PK,FK)` | Votación resumida. |
| | `grupo_id (I,PK,FK)` | Grupo al que corresponden los recuentos. |
| | `si`, `no`, `abstenciones`, `no_votan`, `total (I,NN,DEFAULT 0)` | Recuentos por sentido y total; 0 es valor explícito, no dato ausente. |
| `votos_diputado` / 4.550 | `votacion_id (I,PK,FK)` | Votación del registro nominal. |
| | `diputado_id (I,PK,FK)` | Perfil asociado; NOT NULL en el esquema vigente. |
| | `grupo_id (I,NULL,FK)` | Grupo del voto; NULL si no reconciliable. |
| | `grupo_origen (T,NN,CHECK)` | Grupo según la fuente o padrón: `fuente`/`padron`. |
| | `sentido (T,NN,CHECK)` | `si`, `no`, `abstencion`, `no_vota`. |
| | `telematico (I,NN,DEFAULT 0)` | Marca binaria de voto telemático solo si la fuente lo respalda. |
| | `telematico_origen (T,NULL,CHECK)` | Evidencia (`pdf` o `asiento_-1`); NULL cuando no se calificó telemático. |
| | `asiento_fuente (T,NULL)` | Asiento/valor literal recibido; NULL si no se expone. |
| | `diputado_nombre (T,NULL)` | Nombre original de fuente conservado para trazabilidad. |
| `votacion_norma` / 4 | `votacion_id (I,PK,FK)` | Votación asociada. |
| | `norma_id (I,PK,FK)` | Norma relacionada. |
| | `rol (T,NN,CHECK)` | `convalidacion`, `tramitacion_proyecto_ley` u `otra`; clasificación de relación, no resultado. |

### Tablas de suscripción, avisos y explicaciones

| Tabla / filas actuales | Campo (tipo/restricción) | Significado, procedencia y tratamiento de NULL |
|---|---|---|
| `suscriptores` / 1 | `chat_id (I,PK)` | Identificador de chat de Telegram suscrito globalmente. |
| | `creado_en (T,NULL)` | Fecha de suscripción; NULL si procede de un registro antiguo sin fecha. |
| `seguimientos` / 2 | `chat_id (I,NN,U)` | Chat que sigue la norma; parte de la unicidad compuesta. |
| | `norma_id (I,NN,U)` | Norma seguida; la pareja `(chat_id,norma_id)` no se duplica. No hay FK en el DDL actual. |
| | `creado_en (T,NN)` | Fecha de creación del seguimiento. |
| `avisos_enviados` / 0 | `chat_id (I,NN,U)` | Destinatario; parte de la clave anti-duplicado. |
| | `evento_clave (T,NN,U)` | Evento cuya entrega se reserva; único por chat. |
| | `enviado_en (T,NN)` | Momento de reserva/registro del evento. |
| `explicaciones_solicitudes` / 0 | `id (I,PK)` | Identificador de solicitud pendiente. |
| | `chat_id (I,NN,U)` | Chat al que hay que avisar; se permite ID negativo válido de grupo. |
| | `texto_hash (T,NN,U)` | Hash del título que identifica generación compartida; no guarda el título en esta tabla. |
| | `origen (T,NN)` | Tipo/identificador de pantalla desde donde se solicitó. |
| | `creado_en (T,NN)` | Fecha de solicitud usada para cola/caducidad. |
| | `estado (T,NN,CHECK,DEFAULT 'pendiente')` | `pendiente` o `procesando`; al reiniciar se restablece `procesando` a `pendiente`. |
| `explicaciones_titulo` / 404 | `id (I,PK)` | Identificador interno del resultado. |
| | `texto_hash (T,NN,U)` | Hash de título normalizado; participa en identidad/versionado. |
| | `titulo_normalizado (T,NN)` | Título efectivo enviado al generador/verificador. |
| | `contexto (T,NN)` | Contexto determinista (tipo de norma/votación y punto si aplica), no texto adicional de usuario. |
| | `modelo (T,NN,U)` | Nombre de modelo Ollama; participa en clave única. |
| | `prompt_version (T,NN,U)` | Identificador de prompt; separa generaciones hechas con instrucciones distintas. |
| | `glosario_version (T,NN,U)` | Versión del glosario local usada; separa definiciones/versiones. |
| | `contenido (T,NN,DEFAULT '')` | Explicación si `estado='ok'`; vacío en rechazo/error o respaldo directo que no genera fila. |
| | `estado (T,NN,CHECK)` | `ok`, `rechazado` o `error`. Solo `ok` se presenta como explicación generada. |
| | `motivo_rechazo (T,NULL)` | Diagnóstico principal; NULL si no se rechazó o no hay motivo. |
| | `comprobaciones_fallidas (T,NN,DEFAULT '[]')` | JSON de controles fallidos con diagnósticos; lista vacía si no falló. |
| | `generado_en (T,NN)` | Momento de generación o evaluación. |
| | `duracion_s (R,NN,CHECK >= 0)` | Duración medida; nunca negativa. |
| `explicaciones_avisos_error` / 0 | `id (I,PK)` | Identificador de informe anónimo de error. |
| | `explicacion_id (I,NN,FK ON DELETE CASCADE)` | Explicación reportada; se elimina el informe si se borra esa explicación. |
| | `creado_en (T,NN)` | Momento del informe; no incluye contenido libre del usuario. |

### Tablas de almacenamiento histórico/legado y metadatos

| Tabla / filas actuales | Campo (tipo/restricción) | Significado, procedencia y tratamiento de NULL |
|---|---|---|
| `boe_textos` / 0 | `boe_id (T,PK)` | Identificador oficial de documento BOE cacheado. |
| | `url`, `hash`, `descargado_en`, `ruta_cache (T,NN)` | URL validada, SHA-256, momento y ruta local del HTML. |
| | `tamano (I,NN,CHECK >= 0)` | Bytes del recurso cacheado. |
| | `tiene_preambulo (I,NN,CHECK 0/1)` | Indicador de preámbulo identificado. |
| | `n_articulos (I,NN,CHECK >= 0)` | Recuento de encabezados de artículo extraídos. |
| `resumenes_boe` / 0 | `id (I,PK)` | Identificador del resumen generado. |
| | `norma_id (I,NN,FK ON DELETE CASCADE)` | Norma vinculada. |
| | `boe_id`, `texto_hash`, `modelo`, `prompt_version (T,NN)` | Fuente/versión que permite saber qué HTML, modelo y prompt se usaron. |
| | `base (T,NN,CHECK)` | `completo`, `preambulo_indice` o `por_bloques`; estrategia de contexto. |
| | `contenido_json (T,NN)` | Salida estructurada de la generación histórica. |
| | `estado (T,NN,CHECK)` | `ok`, `rechazado` o `error`. |
| | `motivo_rechazo (T,NULL)` | Diagnóstico cuando se rechaza o falla. |
| | `generado_en (T,NN)` | Fecha/hora de generación. |
| | `duracion_s (R,NN,CHECK >= 0)` | Duración medida. |
| | `num_ctx (I,NN,CHECK > 0)` | Contexto configurado del modelo. |
| | `prompt_eval_count`, `eval_count (I,NN,CHECK >= 0)` | Conteos de tokens de entrada/salida reportados por Ollama. |
| | `prompt_eval_duration_s`, `eval_duration_s (R,NN,CHECK >= 0)` | Duración de evaluación de entrada/salida. |
| | `prompt_eval_tps`, `eval_tps (R,NN,CHECK >= 0)` | Velocidad calculada de entrada/salida. |
| | `comprobaciones_json (T,NN,DEFAULT '[]')` | Diagnósticos/resultados mecánicos serializados. |
| `resumenes_avisos_error` / 0 | `id (I,PK)` | Identificador del informe histórico. |
| | `resumen_id (I,NN,FK ON DELETE CASCADE)` | Resumen al que corresponde. |
| | `creado_en (T,NN)` | Fecha del informe. |
| `meta` / 3 | `clave (T,PK)` | Nombre del metadato, por ejemplo `schema_version`. |
| | `valor (T,NULL)` | Valor asociado; NULL si el metadato se creó sin valor. |

Las 404 explicaciones de título corresponden a **dos versiones**, no a 404 títulos únicos: 202 filas `explicacion-titulos-5`/`glosario-titulos-1` (181 `ok`, 21 `rechazado`) y 202 `explicacion-titulos-7`/`glosario-titulos-2` (163 `ok`, 39 `rechazado`). Los rechazos conservan una fila para registrar controles y respaldo. La versión vigente se determina por la combinación de hash, modelo, `PROMPT_VERSION` y versión leída del JSON de glosario; al cambiar alguno se puede almacenar un resultado separado. [BD; código: `database.py:obtener_explicacion_titulo`, `guardar_explicacion_titulo`; `explicacion_prompts.py`]

## Quién escribe y lee las tablas

Todos los accesos de la aplicación usan funciones de `database.py`; los siguientes son los puntos principales del recorrido y no impiden que otras consultas de lectura usen la misma tabla.

| Tabla | Escrituras principales | Lecturas principales |
|---|---|---|
| `leyes` | `_guardar_ley`, `guardar_enlace_boe`, `migrar_db` | consultas de normas, búsquedas, cruce de votaciones y avisos |
| `votaciones` | `_guardar_votacion`, `actualizar_estado_detalle`, `guardar_detalle_votacion`, backfills/migración | ficha, calendario, búsquedas, relación con normas/diputados |
| `sesiones` | `_migrar_v7`, `_guardar_votacion` | carga y relaciones de votaciones por sesión |
| `diputados` | `cargar_diputados`, `resolver_diputado`, reconciliación de detalle/migración | búsqueda/ficha, votos y conciliación |
| `grupos`, `grupos_alias` | `guardar_detalle_votacion`, `_migrar_v7` | agrupación, resolución de sigla y presentación |
| `votos_grupo`, `votos_diputado` | `guardar_detalle_votacion`, `eliminar_detalle_votacion`, migración | vistas de grupo/diputado, cobertura y validaciones |
| `votacion_norma` | `_rellenar_votacion_norma_alta_confianza` | ficha de norma/votación y navegación relacionada |
| `diputados_alias` | `_ensure_diputados_alias`, `scripts/resolver_revision.py` | `resolver_diputado` |
| `suscriptores`, `seguimientos` | funciones de alta/baja/alternar y borrado de datos | pantalla de avisos y selección de destinatarios |
| `avisos_enviados` | `reservar_aviso`, `cancelar_aviso_reservado` | control de duplicados y limpieza de datos |
| `meta` | `set_meta`, migraciones y actualización de estado | ciclo de actualización, versión, bloqueo y diagnóstico |
| `explicaciones_solicitudes` | API de solicitudes/estados/caducidad en `database.py` | worker al recuperar/encolar/notificar |
| `explicaciones_titulo`, `explicaciones_avisos_error` | `guardar_explicacion_titulo`, `registrar_error_explicacion` | worker, ficha y estadísticas del estado |
| `boe_textos`, `resumenes_boe`, `resumenes_avisos_error` | API de persistencia legada, si se ejecuta pipeline BOE | pipeline/scripts/tests BOE; tablas vacías en la BD actual |

**Candidatos de campos con uso limitado:** un barrido de referencias fuera de `database.py` no encontró algunos nombres, entre ellos `modalidad` y `votaciones.detalle_fuente/hash/extraido_en`. La capa de persistencia sí los rellena o consume para revalidar y controlar reintentos; por ello no se clasifican como código muerto sin revisar las consultas y requisitos de la fuente.

## Migraciones y política de copias

`meta.schema_version` vigente vale `10`. La implementación vigente construye/normaliza el esquema base hasta v6 en `migrar_db`; no contiene funciones históricas separadas para cada versión 1–5. El historial y motivos previos que sí constan están documentados en `docs/ESTADO.md`.

| Versión | Cambio documentado/verificable |
|---|---|
| 1–2 | No hay migradores históricos separados ni descripción suficiente para atribuir cambios concretos. **Duda abierta:** no reconstruirlos por suposición. |
| 3 | Clasificación de enlaces por tipo y limpieza de filas nominales que no superaban validación; descrito en `docs/ESTADO.md` (f). |
| 4 | Relleno de referencia, categoría y tipo de votación. |
| 5 | Metadatos de publicación BOE; upsert preserva enlaces existentes. |
| 6 | Seguimientos/avisos, y base normalizada de entidades que el código crea si faltan tablas/columnas. |
| 7 | Normaliza sesiones, grupos/alias, perfiles de diputado y votos nominales con claves foráneas/compuestas; rehace tablas v6 y reconcilia registros. |
| 8 | Añade `boe_textos`, `resumenes_boe`, `resumenes_avisos_error` para pipeline histórico del texto BOE. |
| 9 | Añade `titulo_iniciativa`, explicaciones de títulos e informes de error; rellena títulos desde recursos locales/HTML guardado. |
| 10 | Añade solicitudes persistentes de explicación por chat, hash y origen; recupera `procesando` como `pendiente` tras reinicio. |

Para una base existente, `_backup_before_migration` ejecuta `PRAGMA wal_checkpoint(TRUNCATE)`, compara recuentos y sumas lógicas por tabla, crea la copia con `sqlite3.Connection.backup` y comprueba `integrity_check` y sumas tras copiar antes de migrar. El checksum lógico serializa filas, las ordena y calcula SHA-256 por tabla. Un hash del archivo principal no es suficiente en WAL porque los cambios confirmados pueden estar repartidos entre archivo principal y WAL; no describe por sí solo el estado lógico visible por una conexión. [código: `database.py:_backup_before_migration`, `_logical_database_sums`; doc: `docs/ESTADO.md` (w)]

La copia automática de `scripts/backup_db.py` usa SQLite Backup API y retención, pero no es el mismo protocolo de verificación lógica reforzada que el previo a migraciones y lotes. Consulta criterios de restauración y selección en [la guía de operación y copias](07_operacion_decisiones_y_glosario.md).
