# Estado del proyecto CongresoTransparente

## (a) Reglas permanentes
1. No reescribir desde cero; mantener los tests verdes y adaptarlos cuando cambie el diseño.
2. No inventar estructuras de fuentes ni datos: inspeccionar `sources/` y los datos reales.
3. Copia de seguridad con marca de tiempo antes de modificar `transparencia.db`. Las tablas `suscriptores` y `leyes` no pueden perderse. Migraciones idempotentes con `schema_version` en `meta`.
4. Neutralidad: solo hechos oficiales, sin etiquetas valorativas ("rebelde", "ausente" como juicio, comparaciones con la mayoría del grupo). Emojis solo como iconos de sección/botón y nunca los que sugieran acierto/error o bueno/malo (prohibidos: círculos o marcas de color, ✅ ❌ 👍 👎). Permitidos: 📜 🗳️ 📅 🔎 🔔 🔕 ℹ️ 📚 👥 🙋 📄 🔗 🏠 ◀ ▶.
5. Respeto a las fuentes: robots.txt, al menos 1 s entre peticiones al mismo dominio, User-Agent propio, caché de lo descargado.
6. Datos 100 % reales: sin registros de demostración salvo `DEMO_MODE=1`.
7. Los comandos actuales siguen funcionando como atajos.
8. Código completo, sin placeholders; logging (no print); tests; `callback_data` ≤ 64 bytes; todo texto externo escapado con `html.escape`; pantallas ≤ 4096 caracteres.
9. Al terminar cada tarea: actualizar `docs/ESTADO.md`, resumir en máx. 15 líneas y DETENERSE.

## (b) Arquitectura y archivos
- `scraper.py`: obtiene y analiza iniciativas, votaciones por fecha, detalles nominales JSON/PDF y diputados oficiales; respeta robots/rate limit y usa `data/cache/votaciones/`.
- `database.py`: SQLite, migración, consultas y persistencia de iniciativas, votaciones, grupos y votos nominales.
- `referencias.py`: extracción de la primera referencia normativa del título y candidatos normalizados de búsqueda.
- `categorias.py`: mapeo de tipos de votación/categorías, etiquetas de resultado y explicaciones neutras.
- `presentacion.py`: pantallas HTML puras, fechas en español, recorte de títulos, estados vacíos y errores.
- `teclados.py`: construcción de teclados InlineKeyboard y enlaces tipados a fuentes.
- `callbacks.py`: codificación/decodificación validada de `callback_data` estable.
- `bot.py`: comandos y callbacks Telegram conectados a presentación y teclados; división de mensajes largos y gestión de seguimientos.
- `main.py`: aplicación Telegram y actualización periódica; `decision.py`: detección/formato de novedades.
- `config.py`: configuración desde entorno y `.env`; `sources/`: muestras oficiales locales; `tests/fixtures/`: fixtures de pruebas.
- `scripts/auditoria.py`: informe básico de integridad; `scripts/backfill_votaciones.py`: carga histórica; `scripts/enlazar_boe.py`: backfill de enlaces BOE. Los scripts de backfill modifican la base indicada.

## (c) Esquema de la BD vigente
Base `transparencia.db`; migrada a `meta.schema_version=6` (backup fechado y verificado antes de migrar).
- `leyes` (194), clave `expediente`, con `referencia`, `categoria`, `boe_url`, `boe_id`, `boe_fecha` y `boe_detectado_en`; `suscriptores` (1), ambas preservadas.
- `seguimientos` y `avisos_enviados`: vacías tras la migración; restricciones únicas por `(chat_id, norma_id)` y `(chat_id, evento_clave)`.
- `votaciones` (15), clave única `(legislatura, sesion, numero_votacion)`.
- `votaciones` añade `referencia` y `tipo_votacion`; índices `idx_leyes_referencia` e `idx_votaciones_referencia`.
- Rango guardado: 2025-09-10–2026-10-02; `detalle_estado`: 13 `ok`, 2 `sin_detalle`, 0 errores.
- Enlaces separados: `detalle_pdf_url`, `xml_url`, `json_url`, `diario_url`, `zip_url`.
- Etiquetas: “Detalle de la votación (PDF)”, “Datos XML”, “Datos JSON”, “Diario de Sesiones”, “Datos de la sesión (ZIP)”.
- `votos_grupo`, `diputados` y `votos_diputado` se mantienen; las consultas nominales solo devuelven filas de votaciones `ok`.
- Sesión 203: 2 votaciones `sin_detalle`, 0 filas nominales; ZIP contiene solo totales en PNG.
- `PRAGMA integrity_check=ok`; no hay registros demo en `leyes` ni `votaciones`.

## (d) Comandos del bot
Visibles en el menú de BotFather: `/start`, `/leyes`, `/votaciones`, `/buscar`, `/avisos`, `/seguir`, `/ayuda`, `/glosario`. Buscar, glosario y avisos están disponibles.

Texto exacto para pegar en `/setcommands` de BotFather:
```
start - Iniciar el bot
leyes - Consultar leyes y decretos
votaciones - Consultar votaciones
buscar - Buscar normas, votaciones y diputados
avisos - Gestionar avisos
seguir - Seguir una norma
ayuda - Cómo funciona el bot
glosario - Consultar el glosario
```

Ocultos del menú, pero operativos por compatibilidad: `/ultimas_leyes`, `/ultimas_votaciones`, `/votacion <sesion>/<numero>`, `/ley <texto>`, `/diputado <nombre>`, `/historial <dd/mm/aaaa o aaaa-mm-dd>`, `/suscribirse`, `/cancelar`, `/como_funciona`, `/fuentes`.
`/votacion 203/2` busca por sesión y número públicos; se conserva la entrada numérica antigua por compatibilidad, pero nunca se muestra el ID interno. `/ley` y `/diputado` reutilizan las consultas normalizadas del botón Buscar.

## (e) Cómo ejecutar tests / backfill / auditoría
- Tests: `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q`. La variable evita el plugin ROS del entorno, que falla al importar `yaml`.
- Backfill: `DB_PATH=transparencia.db .venv/bin/python scripts/backfill_votaciones.py --desde AAAA-MM-DD --hasta AAAA-MM-DD --legislatura XV --max-detalles 30`. Es reanudable, no envía avisos y exige copia fechada previa.
- Ejecutado 2026-12-09 desde 2026-10-02 hasta 2026-12-09: 69 días consultados, 1 día con votaciones, 2 upserts (0 nuevas), 0 detalles nominales nuevos, 2 sin detalle, 0 errores. No aparecieron votaciones posteriores al 2026-10-02.
- Auditoría: `.venv/bin/python scripts/auditoria.py`; consume `obtener_cobertura()`. Última ejecución: 194 leyes, 15 votaciones, 13 con detalle, 2 sin detalle, 0 errores; integridad y duplicados correctos.
- Backup previo a la migración BOE: `transparencia.db.20261210T083427Z.bak` (933.888 bytes, `integrity_check=ok`); `leyes` (194) y `suscriptores` (1) comprobadas.

## (f) Decisiones tomadas
- Clave de votación oficial compuesta: legislatura, sesión y número; el `id` de SQLite es una clave técnica distinta.
- El expediente de iniciativas del JSON actual se guarda como `json:<sha256>`; `NUMERO_LEY` y `NUMERO_BOLETIN` son campos separados, no expediente parlamentario.
- La auditoría inicial no modificó código del bot ni `transparencia.db`; detalles y resultados en `docs/auditoria_inicial.md`.
- Migración idempotente versión 4 rellena referencias, categorías y tipos de votación; la copia verificada previa es `transparencia.db.20261210T081913Z.bak`.
- Migración idempotente versión 5 añade los metadatos de publicación BOE; los upserts preservan todo enlace BOE ya guardado.
- Cruce de normas y votaciones por referencia normalizada, con expediente exacto como alternativa. Para referencias duplicadas, `norma_de_votacion` prioriza el título cuyo sujeto es la norma sobre resoluciones que la citan.
- Migración idempotente versión 3 clasifica enlaces por ruta y limpia nominales que no superen validación; sesiones sin XML/JSON/PDF nominal no se reconstruyen desde ZIP si no hay prueba de que incluya nombres.
- Orden de consulta de detalle: JSON → XML → PDF nominal. Los recuentos nominales deben concordar por grupo y sentido, con totales del documento y HTML, antes de persistir.
- `presentes` se valida contra Sí/No/abstenciones; `no_votan` solo se toma del HTML cuando aparece. Si la fuente no lo publica, el bot indica “No disponible” y una actualización no borra un valor previo.
- Reintentos: `error_red` limitado por `DETALLE_MAX_INTENTOS_RED`; `sin_detalle` cada `DETALLE_REINTENTO_SIN_DETALLE_HORAS` dentro de `DETALLE_VENTANA_SIN_DETALLE_DIAS`.
- El refresco periódico revisa `VOTACIONES_DIAS_ATRAS` (7) y procesa como máximo `MAX_DETALLES_POR_CICLO` (30).
- En fallos de red se conserva cualquier fila nominal previamente guardada; queda oculta mientras el estado no sea `ok`.

## (g) Problemas conocidos
- El backfill consultó hasta 2026-12-09 y no encontró sesiones posteriores al 203 (2026-10-02); cobertura futura depende de la fuente oficial.
- No se obtiene detalle nominal de la sesión 203; la fuente observada solo ofrece Diario de Sesiones y ZIP con dos PNG de totales. No mostrar nombres.
- Los registros de resoluciones y correcciones que citan una ley no se consideran disposiciones originales; quedan sin enlace si el título no identifica de forma directa una disposición.
- El detalle JSON de la sesión 203 no está publicado; volverá a intentarse durante la ventana configurable de 14 días.

## (h) Pendiente para la siguiente tarea
- Verificar en un chat de prueba que Telegram acepta todas las pantallas HTML, enlaces y botones generados.
- Revisar periódicamente sesiones recientes para recoger publicaciones tardías de detalle nominal.

## (i) Tarea 3 — referencias y cruce
- Tipos de fuente reales: `Reales decretos` (157) → Decreto-ley; `Leyes` (22) → Ley; `Leyes organicas` (15) → Ley orgánica. Sin referencia: 0/194 normas y 11/15 votaciones; las 11 restantes son votaciones sin número normativo en el título.
- Muestra de 10 sin referencia: #5 (PNL, punto 5), #6–9 (PNL, puntos 1–4), #10 (PNL sobre Agenda 2030), #11 (moción de VOX sobre Hacienda), #12 (moción del PP sobre tramas en el Gobierno), #13 (enmienda al proyecto de ley orgánica de protección de menores) y #14 (enmiendas al proyecto sobre jornada laboral). El ID 15 es una declaración sobre la Cuenta General, por el mismo motivo.
- Normas con votaciones enlazadas: Decreto-ley 6, Ley 0, Ley orgánica 0. Son 6 registros normativos vinculados a 4 votaciones por RDL 20, 26 y 27/2026.
- Votaciones sin norma enlazada: 11/15. Ambigüedad: 3 referencias duplicadas y 4 votaciones con más de una fila candidata (RDL 20/2026: 2 votaciones; RDL 26/2026 y RDL 27/2026: 1 cada una); son duplicados de la norma y su resolución de convalidación.
- Funciones nuevas: `referencias.extraer_referencia`, `referencias.normalizar_busqueda`, `categorias.tipo_votacion`, `categorias.categoria_norma`, `categorias.etiqueta_resultado`, `categorias.explicacion_tipo`; `database.votaciones_de_norma`, `database.norma_de_votacion`, `database.buscar_normas`, `database.buscar_votaciones`.

## (j) Tarea 4 — enlaces BOE
- El matcher anterior acertó 0/4 (0 %) en los cuatro reales RDL 42–45/2026 del sumario BOE real del 2026-11-25; no se observaron falsos positivos en esa muestra. Fallaba por excluir RDL y por perder la Sección I al recorrer departamentos; además no exigía fecha exacta de disposición.
- En el mismo fixture real, el matcher nuevo recupera 4/4 referencias RDL y rechaza una referencia inexistente y una fecha distinta; 0 falsos positivos en esas pruebas.
- El matcher nuevo exige referencia extraída con `referencias.py`, título de disposición directa y fecha del título coincidente con la fecha de la norma; busca solo Sección I por fecha ascendente y toma el primer sumario con un único candidato. Más de un candidato en el mismo sumario, un fallo de red o un tope antes del hallazgo no generan enlace.
- Ventanas configurables: RDL 7 días; leyes, orgánicas y legislativas 30 días. Sumarios reales confirmaron publicaciones a +1 día: RDL 42–45/2026, LO 4/2026 y RDL 30/2026.
- Caché en `data/cache/boe/`, excluida de Git; 1 s mínimo entre peticiones al dominio, 30 sumarios no cacheados como máximo por ciclo, y reintentos periódicos hasta 45 días desde la norma.
- Backfill ejecutado con `--desde 2023-12-19` y copia previa verificada: 110 enlaces de 194 registros. Cobertura: Decreto-ley 76/157; Ley 21/22; Ley orgánica 13/15.
- Los 84 registros restantes son 81 resoluciones de convalidación/derogación (69 referencias RDL únicas) y 3 correcciones de errores (una Ley y dos leyes orgánicas); no son disposiciones originales. No quedó ninguna disposición original elegible sin enlace.
- Los 110 enlaces se verificaron contra el sumario cacheado: exactamente un candidato de Sección I con referencia, fecha e identificador coincidentes; 0 ambiguos y 0 falsos positivos detectados. Retardo real: RDL 0–2 días, Ley 1–2, Ley orgánica 1–3.
- Backups previos: `transparencia.db.20261210T083427Z.bak` (estado original, 933.888 bytes) y `transparencia.db.20261210T084218Z.bak` (estado migrado previo a reanudar, 946.176 bytes); ambos verificados con integridad y conteos de `leyes`/`suscriptores`.
- Los enlaces BOE son informativos; para efectos jurídicos prevalece la publicación oficial.

## (k) Tarea 5 — presentación y teclados
- Módulos añadidos: `presentacion.py`, `teclados.py`, `callbacks.py`; `bot.py` conecta inicio, listas, fichas, calendario, diputado, fuentes, ayuda, suscripción y errores. `/votacion` acepta `sesion/numero` (por ejemplo `203/2`) y mantiene la entrada numérica antigua sin mostrar el ID interno; `/ley` acepta referencias (por ejemplo `42/2026`) y expedientes exactos.
- Esquema de callbacks: `m:home`; `l:list:<categoria>:<pagina>`, `l:item:<id>`, `l:full:<id>`, `l:votes:<id>`; `v:list:<pagina>`, `v:item:<id>`, `v:full:<id>`, `v:grp:<id>`, `v:group:<id>:<indice>`, `v:dip:<id>:<indice>:<sentido>:<pagina>`, `v:date:<AAAAMMDD>:<pagina>`; `d:item:<id>`, `d:cal:<AAAAMM>`, `d:day:<AAAAMMDD>`; `f:add:<id>` y `f:del:<id>`. Los sentidos son `s` (Sí), `n` (No), `a` (Abstención) y `x` (No vota). El decodificador rechaza formatos inválidos y todos los botones validan el máximo Telegram de 64 bytes.
- Decisiones de formato: HTML escapado, vista previa desactivada, títulos completos mediante botón y no mediante `<blockquote expandable>` porque no se ha verificado su aceptación en Telegram; listas de cinco elementos; fechas `d mmm AAAA`; horas Europe/Madrid; pie de fuente discreto; ninguna ficha muestra IDs internos.
- Las tablas de grupos usan siglas cortas, orden descendente por diputados y nombre en empates; el nombre oficial del grupo se recupera del padrón cuando hay coincidencia. El detalle nominal se muestra por sentido en páginas de cinco nombres. Si `detalle_estado != 'ok'`, la ficha dice una vez «Detalle por grupos aún no disponible» y omite el botón de grupos.
- `scripts/preview_pantallas.py` imprime pantallas con datos guardados y no inicializa ni modifica la BD. Golden files y tests de presentación están en `tests/golden/` y `tests/test_presentacion.py`.
- Verificación local: `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q` — 102 tests passed. No se modificó `transparencia.db`.

## (l) Tarea 6 — navegación por botones
- Mapa: Inicio → Leyes y decretos (filtros y lista paginada) → ficha → votaciones enlazadas; Inicio → Votaciones (Recientes o Por fecha) → lista paginada → ficha → grupos → grupo → sentido/páginas de diputados. Calendario: meses con votaciones reales → días con datos → lista. Cómo funciona y Fuentes muestran resumen y acceso a más detalle.
- `bot.py` registra comandos nuevos y handlers por prefijo de callback. Las pantallas se editan en el mensaje actual; cada callback se confirma y las pantallas vacías o callbacks caducados ofrecen navegación amable. `/historial` acepta `dd/mm/aaaa` y `aaaa-mm-dd`.
- `database.py` ofrece filtros de normas por categoría y meses de calendario con registros no demo; la presentación de votaciones incluye cobertura y la pantalla de decretos-ley explica su convalidación.
- `scripts/preview_pantallas.py` recorre las pantallas y botones disponibles sin modificar la base. Golden files actualizados; tests: 108 pasaron. `transparencia.db` no se modificó.

## (m) Tarea 7 — búsqueda, fichas y ayudas
- Buscar se inicia con el botón 🔎 o `/buscar`, recibe texto libre y ofrece botones por categoría (hasta cinco normas, votaciones y diputados). Las referencias se normalizan antes de consultar; el texto ignora mayúsculas, tildes y espacios repetidos. `/ley`, `/votacion` y `/diputado` reutilizan las mismas consultas; el identificador público de votación es sesión/número.
- Se añadió el acceso 🙋 Diputados. La ficha usa exclusivamente campos de `diputados` y hasta diez votos nominales con detalle `ok`, en páginas de cinco. Incluye la cobertura nominal y no realiza comparaciones ni cálculos valorativos.
- `/glosario` y el botón desde Ayuda/Fuentes muestran definiciones neutrales. La ficha de votación ofrece «¿Qué significa?» con la explicación de su tipo y los sentidos Sí, No, Abstención y No vota.
- Inicio, Ayuda, Cómo funciona y Fuentes tienen textos breves; Cómo funciona resume el trámite ordinario, distingue el procedimiento de los decretos-ley y aclara que es simplificado.
- Se añadieron tests de variantes de referencia, normalización, búsquedas vacías/únicas/múltiples, fichas, paginación, callbacks simulados y nuevos golden files. Suite completa: 131 tests pasaron. No se modificó `transparencia.db`.

## (n) Tarea 8 — seguimientos y avisos
- Migración idempotente `schema_version=6`: crea `seguimientos` y `avisos_enviados`, conserva `suscriptores` y genera automáticamente una copia SQLite fechada antes de migrar una base existente.
- Migración aplicada a `transparencia.db`: backup `transparencia.db.20261210T094928Z.bak` (950.272 bytes, versión 5 e `integrity_check=ok`); BD actual en versión 6, `integrity_check=ok`, con 194 leyes, 15 votaciones, 1 suscriptor global, 0 seguimientos y 0 avisos enviados.
- La ficha de norma permite seguir/dejar de seguir; `/seguir <referencia>` admite selección si hay varias coincidencias y el límite configurable `MAX_SEGUIMIENTOS` es 20 por defecto.
- `/avisos` y el botón 🔔 permiten activar/desactivar la suscripción global, paginar cinco seguimientos por pantalla y borrar datos con confirmación; la eliminación incluye suscripciones, seguimientos e historial de avisos.
- Los eventos posteriores a la línea base usan claves `votacion:<id>` y `boe:<norma_id>`. Solo se emiten para registros nuevos; las votaciones respetan `VOTACIONES_DIAS_ATRAS` y las votaciones sin referencia solo llegan a suscriptores globales.
- `avisos_enviados` evita duplicados entre seguimiento y suscripción global. Los envíos se espacian 40 ms, son testeables con cliente inyectado; `Forbidden` elimina los datos del chat y los fallos quedan registrados sin interrumpir otros envíos.
- Suite completa: 138 tests pasaron; `compileall` y `git diff --check` correctos.

## (o) Tarea 9 — operación y revisión final
- Añadido `/estado`, disponible solo si `ADMIN_CHAT_ID` está definido y coincide con el chat efectivo; muestra cifras operativas y las últimas líneas de error sin identificadores ni token.
- Logging rotativo configurable con redacción del token y de URLs `api.telegram.org/bot...`; el handler global responde con un mensaje amable.
- Arranque seguro: inicializa la BD sin cargar diputados ni repetir la actualización histórica; el refresco y la copia diaria comienzan según sus intervalos.
- Añadido `scripts/backup_db.py` y copia automática diaria configurable con retención, sin eliminar leyes ni suscriptores.
- README ampliado con instalación, variables, pantallas, comandos, fuentes, licencias, límites, pruebas, backfill, auditoría, BotFather y perfil.
- `.env.example` incluye todas las variables operativas y `.gitignore` excluye secretos, base, datos, logs, IDE y copias.
- Revisión Git: no hay `.env`, `transparencia.db`, `data/` ni copias versionados; no se encontró el token en archivos rastreados ni en el historial.
- Suite final: 141 tests pasaron. Auditoría: 194 leyes, 15 votaciones, 13 con detalle, 2 sin detalle, 0 errores, 110 enlaces BOE y `integrity_check=ok` por la lectura existente.
