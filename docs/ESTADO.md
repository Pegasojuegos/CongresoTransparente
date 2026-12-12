# Estado del proyecto CongresoTransparente

> Documentación técnica exhaustiva: [FUNCIONAMIENTO.md](FUNCIONAMIENTO.md). La referencia desarrolla arquitectura, datos, flujos, módulos, operación, decisiones, discrepancias y dudas; este archivo conserva el registro cronológico de estado.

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
Base `transparencia.db`; migrada a `meta.schema_version=9` (backup fechado y verificado antes de migrar).
- `leyes` (194), clave `expediente`, con metadatos BOE; `suscriptores` (1), ambas preservadas.
- `seguimientos` (2) y `avisos_enviados` (0); restricciones únicas por `(chat_id, norma_id)` y `(chat_id, evento_clave)`.
- `votaciones` (15), clave única `(legislatura, sesion, numero_votacion)`; `diputados` (413), `votos_diputado` (4.550), `votos_grupo` (117), `grupos` (9), `grupos_alias` (12), `sesiones` (3), `votacion_norma` (4).
- `votaciones` añade `referencia`, `tipo_votacion` y `titulo_iniciativa`; índices `idx_leyes_referencia` e `idx_votaciones_referencia`.
- Rango guardado: 2025-09-10–2026-10-02; `detalle_estado`: 13 `ok`, 2 `sin_detalle`, 0 errores.
- Enlaces separados: `detalle_pdf_url`, `xml_url`, `json_url`, `diario_url`, `zip_url`.
- Etiquetas: “Detalle de la votación (PDF)”, “Datos XML”, “Datos JSON”, “Diario de Sesiones”, “Datos de la sesión (ZIP)”.
- Migración v8: `boe_textos` (0), `resumenes_boe` (0), `resumenes_avisos_error` (0); son almacenamiento legado de la tarea 15.
- Migración v9: `explicaciones_titulo` (0) y `explicaciones_avisos_error` (0); `titulo_iniciativa` rellenado en 15/15 votaciones mediante caché JSON local o el título HTML almacenado. Las votaciones 130/1 y 130/5 quedan excluidas de generación automática.
- Sesión 203: 2 votaciones `sin_detalle`, 0 filas nominales; ZIP contiene solo totales en PNG.
- `PRAGMA integrity_check=ok`, `foreign_key_check` vacío; no hay registros demo en `leyes` ni `votaciones`.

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
- La sesión 203 no ofrece JSON/XML/PDF individual en los datos guardados; el Diario de Sesiones enlazado sí contiene listas nominales por sentido en las páginas impresas 56–70. El bot no las extrae y el ZIP de la sesión contiene dos PNG agregados; no mostrar nombres desde el ZIP.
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

## (p) Tarea 10 — auditoría nominal y modelo relacional
- Informe: `docs/auditoria_nominal.md`. CSV diario de cobertura: `data/exploracion/calendario_XV.csv`; tiene 1.212 fechas desde 2023-08-17 hasta 2026-12-10 y deja vacíos los días no verificados. El inicio de la legislatura no queda confirmado como primera fecha de votación.
- No se modificaron código del bot ni `transparencia.db`. SHA-256 antes y después: `252f8776f3f848aa0f27643fae975a1581428b5209de033481cf7b49212d78a0`.
- En las 13 votaciones `ok` hay 350 filas por voto y no hay descuadres entre sentidos nominales, `votos_grupo` y totales guardados. Hay 4.550 filas nominales; 1.781 (39,14 %) tienen `diputado_id`, 2.769 (60,86 %) no.
- 219 de los 220 nombres no enlazados tienen coincidencia normalizada en `diputados` con estado baja (2.758 filas): probable falta de reconciliación retroactiva tras cargar el dataset de bajas. Un caso, “Cuesta Rodríguez, María del Socorro” (11 filas), queda pendiente de resolver frente a la variante corta.
- El JSON/PDF local de sesión 195/1 coincide en nombres y sentidos (350), pero difiere en 15 marcas telemáticas: JSON usa `asiento=-1`, que el parser actual convierte en falso. Los grupos también difieren en representación (siglas y nombres oficiales).
- El Diario local de sesión 203 contiene voto nominal en listas por sentido (páginas impresas 56–70); se corrige así la descripción previa de que solo se conoce resultado agregado. No se ha implementado extracción del Diario.
- La página del 02/10/2026, el XML/PDF individual consultados, el calendario mensual y los ZIP de sesiones 130/195 respondieron HTTP 403; no se continuó consultando. No se confirma el inventario XML, ZIP 130/195, primera fecha de votación XV ni agenda oficial tras 02/10/2026. El backfill anterior sí registró 69 días hasta 09/12/2026 y un solo día con votos.
- La muestra disponible no alcanza 20 JSON/PDF de fechas distintas: 13 JSON de dos fechas y un PDF nominal. Estimación condicionada: 32,8 KB/JSON, 105,5 KB/PDF (un ejemplar), 350 filas/votación y ~20,5 KB de filas+índice por votación en SQLite.
- La propuesta de migración v7, perfiles provisionales, regla de telemático y Diario de Sesiones estaba pendiente al redactar esta auditoría; después se aplicó la migración v7 y se documentó en la sección (q).

## (q) Tarea 11 — padrón XV, esquema v7 y reconciliación
- 2026-12-10: el sumario BOE del 06/10/2026 y BOE-A-2026-20742 confirman el Real Decreto 806/2026, elecciones 29/11/2026 y reunión constitutiva de las Cámaras el 23/12/2026; no se verificaron votaciones posteriores al 02/10/2026.
- Paso 0 bloqueado por 403: `robots.txt` e índice de diputados devolvieron HTTP 403 sin reintentos. Instantánea local prioritaria: `data/snapshots/diputados_XV_20261210/diputados_activos.json`, copia exacta de `sources/diputados.json` (137 registros), SHA-256 documentado; el conjunto vivo de bajas no quedó disponible.
- `sources/diputados.json` contiene 137 registros activos, nueve claves observadas y no tiene bajas ni identificador oficial; cada clave real y la ausencia de fecha baja quedan documentadas. La definición de `cargar_diputados()` coincide con los 137 activos locales; no se usa "baja" como etiqueta de pantalla.
- La base tiene 137 perfiles activos y 275 perfiles con fecha de baja real; 213 tienen fecha coincidente con el cierre/documento de disolución según el campo observado. Las personas que votaron hasta el 02/10/2026 no se retiran automáticamente por estado histórico.
- Esquema v7 aplicado con copia `transparencia.db.20261210T112329Z.v6-before-v7.bak`: `sesiones`, `grupos`, `grupos_alias`, `votacion_norma`, sesión por legislatura/número y claves nominales por grupo/diputado. Conserva 194 leyes, 1 suscriptor y 15 votaciones.
- Migración real: 4.550 votos enlazados, 219 coincidencias únicas reenlazadas retroactivamente, 2.769 nulos eliminados; Cuesta Rodríguez, María del Socorro quedó provisional con revisión humana en `docs/diputados_por_revisar.md`.
- Telemático validado con 15 casos reales 195/1 en JSON/PDF de caché mediante `asiento=-1` y marca PDF; `telematico_origen` conserva la procedencia.
- Verificación v7: `foreign_key_check` vacío, `integrity_check=ok`, 4550 votos con diputado y grupo, 15 votaciones y 3 sesiones, sin votos huérfanos; consulte `scripts/verificar_integridad.py`.
- Resultado final: suite 141/141 verde, incluida migración e idempotencia; el SHA-256 final de `transparencia.db` es `55613f17d6b975f246c7f8005f360367f3f04cef769474bdb40ae7c1d1c0d178`.

## (r) Tarea 11b — cierre y comprobación
- Esquema v7 completo en texto: `sesiones (1:N) votaciones`, `grupos (1:N) votos_grupo/votos_diputado`, `diputados (1:N) votos_diputado`, `leyes (1:N) votacion_norma (N:1) votaciones`, `diputados_alias(N:1) diputados`. `votacion_norma` tiene 4 filas reales de alta confianza (195/1 RDL 20, 195/2 RDL 20, 203/1 RDL 26, 203/2 RDL 27); se creó solo por expediente exacto o referencia exacta cuyo título legal es sujeto único.
- Conexión única: `database._connection()` activa `PRAGMA foreign_keys=ON` y `journal_mode=WAL` en `database.py:82-96`. Índices reales: diputado/votación, votación/grupo/sentido, fecha, sesión, norma/votación, norma y diputado legislatura/nombre.
- Alias manual: `diputados_alias(alias_normalizado, diputado_id, origen, verificado, creado_en)` creado por `init_db`; `resolver_diputado(...)` consulta primero el alias. `scripts/resolver_revision.py --dry-run` no ejecutado sobre datos reales.
- Consultas públicas: `votos_de_diputado(diputado_id, sentido=None, norma_id=None, limit=20, offset=0)`, `contar_votos_de_diputado(...)`, `resumen_votos_diputado(diputado_id)`, `voto_de_diputado_en_votacion(diputado_id, votacion_id)`, `grupos_de_votacion(votacion_id)`, `diputados_de_grupo_en_votacion(votacion_id, grupo_id, sentido=None, limit=20, offset=0)`, `contar_diputados_de_grupo_en_votacion(...)`, `votaciones_de_norma(norma_id, limit=20, offset=0)`, `normas_de_votacion(votacion_id)`, `otras_votaciones_de_norma(norma_id, votacion_id, limit=20, offset=0)`, `votaciones_de_sesion(legislatura, numero_sesion)`, `votacion_anterior_siguiente(votacion_id)`, `buscar_diputados(texto, limit=20, legislatura='XV', offset=0)`.
- Scripts nuevos: `scripts/importar_padron.py`, `scripts/resolver_revision.py`, `scripts/reconciliar_diputados.py`, `scripts/verificar_integridad.py`. Integridad integrada en `scripts/auditoria.py`.
- `fecha_baja` es el campo exacto. Las 213 filas reales usan `06/10/2026`; las 62 restantes se distribuyen entre 46 fechas desde `06/09/2023` hasta `11/09/2026`, con máximos `06/12/2023` (8) y `01/12/2023` (3). Hay 27 pares con perfil activo posterior en la misma circunscripción, pero la base no prueba que sea el mismo asiento; no se concluye sustitución exacta.
- Etiqueta propuesta no implementada: «Fin de mandato: <fecha>». En esta base no hay fecha para 137 activos ni campo que permita inferir una regla general sobre ellos.
- Telemático: solo 195/1 tiene asiento `-1` en 15 filas y las 15 tienen origen `pdf`; las demás votaciones tienen cero filas `asiento_fuente=-1` en el almacén actual. La etiqueta solo debe mostrarse con `telematico_origen='pdf'` hasta obtener más PDFs reales.
- Padrón derivado: `data/snapshots/diputados_XV_20261210/diputados_con_fecha_baja_desde_bd.json`, cabecera de procedencia y SHA-256 `fcfc0c2e777734c4e32c2a8aadaf4fbe3ca8e369571b2d235a308e495ae85cb0`.
- Suite antes: 141; suite después: 151. Pruebas nuevas: migración v6, idempotencia, re-enlace de bajas, Cuesta sin fusión, telemático PDF/sin PDF, navegación sin detalle/sin votos, navegación paginada y rendimiento sintético 500.000 con `EXPLAIN QUERY PLAN`.

## (s) Bloqueo Akamai del Congreso
- `robots.txt` y las páginas pueden devolver HTTP 403/429 a clientes no navegador. El proyecto no imita navegadores, no cambia identidad ni usa proxies.
- `scraper._request()` registra el bloqueado, código y referencia Akamai. El ciclo aplica backoff 1 h, 3 h, 6 h, 24 h según 403 consecutivos y vuelve a 1 h al primer éxito.
- Durante bloqueo no se guardan novedades, no se modifica `ultima_actualizacion` y no se generan avisos de usuario.
- `/estado` muestra último éxito/fallo, 403 consecutivos, próximo reintento y referencia del bloqueo.
- `scripts/sondear_acceso.py` hace exactamente una petición a `robots.txt` y una a una página, sin reintentos ni cambio de identidad.
- Suite actual: 156 tests; desde el cierre anterior de 151 se añadieron 5 pruebas de bloqueo/backoff y acceso.

## (t) Tarea 12a — acceso controlado al Congreso
- Añadido `acceso_congreso.py`: módulo único, resultado tipado, `TransporteRequests`, `TransporteNavegador` por CDP, estado persistente y caché estricta por hash.
- `scraper.py` redirige todas las URLs de `congreso.es` al módulo; BOE y otros dominios conservan `requests`.
- Estado nuevo en `data/estado_acceso.json`, con transporte, sondeos, éxitos/fallos, bloqueos, referencia, navegación diaria y bloqueo manual.
- Configuración y `.env.example` incluyen modos, Brave, CDP, perfil, ritmo, lotes, presupuesto, ventana y sondeo diario.
- `/estado` muestra transporte, navegaciones sobre el tope, próximo sondeo, bloqueo y disponibilidad/motivo de Brave.
- Suite final: 166 tests verdes; se añadieron pruebas falsas y reloj simulado para fallback, sondeo, caché, backoff y degradación.
- Uso real 10/12/2026: índice de diputados cargado con Brave (HTTP 200); conjunto activo descargado en CSV, SHA-256 `160bc06c4cfb8de18ae5de6db4a589587d35fb6a16b4fa2a2ba04b6645424438`, 137 filas.
- El conjunto de bajas no respondió en el intento real y no se reintentó. `importar_padron.py --dry-run` encontró 137 coincidencias y 137 diferencias solo por `fecha_baja_grupo=None` frente a `""`; no modificó la BD.
- ZIP local de sesión 130: 44 archivos, 11 XML + 11 JSON + 11 PDF + 11 PNG; JSON, XML y PDF existen por cada votación, pero no se implementó procesamiento adicional.
- Navegaciones reales gastadas: 2 de 600 permitidas en el día. El CSV registra 1.212 fechas XV; estimación mínima por tope diario: 3 días, sin contar ciclos ni paradas.

## (u) Tarea 13 — navegación por ficha de diputado
- Contexto (mecanismo a): codificado en `callback_data`; no se usa pila ni estado temporal. Los callbacks máximos mantienen menos de 64 bytes.
- Prefijos nuevos: `d:f:` filtro/página de diputado; `v:dv:` votación desde diputado; `v:dg:` grupo del diputado; `v:dl:` lista paginada del grupo; `d:g:` ficha alcanzada por la lista; `v:n:` votación desde una norma; `v:no:` otras votaciones de una norma.
- Ficha de diputado: solo `detalle_estado='ok'`, 5 por página, filtros por sentidos reales, resumen factual y fecha neutra solo si existe `fecha_baja`.
- Ficha de votación: reutiliza `presentacion.ficha_votacion` y `teclados.ficha_votacion`; el contexto añade voto del diputado y navegación adicional sin duplicar el render base.
- Grafo: Diputado → filtro/página → votación → Por grupos/grupo/lista 8x2 → otra ficha → volver a lista → volver a votación → volver a la lista original. Norma → votaciones → votación contexto norma → volver a norma. Contextos ausentes vuelven al padre lógico o Inicio con mensaje amable.
- Clasificación: 0 tipos genéricos `Votación` permanecen en el inventario real actual; se ampliaron dictamen, moción, proposición no de ley, declaración y enmienda.

## (v) Tarea 15 — viabilidad de explicaciones BOE (Entrega 1)
- Estudio documentado en `docs/viabilidad_resumenes_boe.md`; sin cambios al bot ni a `transparencia.db`.
- Se verificaron robots y rutas reales del BOE. `xml.php` está prohibido para el User-Agent propio; se usó `txt.php` oficial, permitido, con pausas y caché.
- Se descargaron 110 HTML; cinco muestras de RDL, Ley y Ley Orgánica están en `tests/fixtures/`.
- Estructura observada: `.metadatosDoc`, `.analisisDoc`, `#DOdocText`, encabezados `h5.articulo` y párrafos de firma; no se inspeccionó XML.
- Inventario: 110 textos con preámbulo explícito o estructural; 28 exceden el contexto estimado y 37 el umbral con margen.
- Ollama 0.40.21: único generador `qwen3:8b` (Q4_K_M, contexto 40.960); JSON estructurado aceptado; prueba larga 4.224/40.960 tokens.
- Cinco prototipos generados; el verificador mecánico pasó sus campos descriptivos, pero las cinco fechas del modelo fueron incorrectas; usar metadatos BOE para datos objetivos.
- Riesgos: generación lenta, llamada de texto completo agotó 240 s, fidelidad semántica pendiente y sin modelo alternativo para comparar.
- Añadido `scripts/probar_ollama.py`; se conserva el cache local bajo `data/cache/boe_textos/`, excluido de Git.
- No crear esquema ni migración hasta autorización de Entrega 2; hacer y verificar copia fechada antes de modificar la base.

## (w) Tarea 15 — explicaciones BOE (Entrega 2)
- Se comprobó que no había bot ni backfill escribiendo. Antes de migrar: 194 leyes, 1 suscriptor, 15 votaciones, 4.550 votos nominales y 413 diputados; los cuatro primeros recuentos coinciden con este estado y el diputado adicional frente a 412 es el perfil provisional de Cuesta Rodríguez, anotado en Tarea 11.
- Antes de migrar: `journal_mode=wal`, `-wal` de 0 bytes y SHA-256 del archivo `35d3f6f5f48b9eddba55cd4cbc06754e28b05453324161956e68d54fa5a83d9e`; checkpoint `(0,0,0)`, integridad correcta.
- Copia previa vía `Connection.backup`: `backups/transparencia.db.20261210T214100891315Z.bak`; `integrity_check`, recuentos y checksums lógicos verificados antes del cambio.
- En WAL el hash del archivo no identifica de forma fiable el estado lógico; usar recuentos y SHA-256 por tabla con filas JSON ordenadas. Checksums antes/después iguales: leyes 194 `3f6f8699cc25789abe6a9664e9ed9c4c221e189957238bf01c5059ddd863d2fa`; suscriptores 1 `fefa4af2a6027f28fe17459b9d8be44e513e826ceea4b470351b96ada0229ce8`; votaciones 15 `83f6c09e8c399786c8345d9b9aa55c401e5929a654987ec5051d851e8329835c`; votos nominales 4.550 `efb0a3030e6ad3777dd811974de2ca1684ab17440d7dd7ef77af3a35e1ce9dac`; diputados 413 `d969e5590bdf98c8e073d777acd96346a82202e8f8a585b68f6ff1004a3dc6b7`.
- Migración idempotente aplicada: `schema_version=8`; tablas `boe_textos`, `resumenes_boe` y `resumenes_avisos_error`. La BD conserva los recuentos y checksums; `integrity_check=ok` y `foreign_key_check` vacío.
- `robots.txt` del BOE, HTTP 200, hash `e867ee391db6072d8c0b9131a2a77447c60385d9a885eccb248abd0406e51e09`; `txt.php` permitido, `xml.php` prohibido. La API de legislación consolidada está permitida, pero devuelve 404 para el RDL 42/2026 y la LO 4/2026; se mantiene el HTML como fuente general.
- Las 110 páginas HTML cacheadas se procesaron sin red y sin errores; se extrajeron rango, departamento, fechas, materias, referencias, preámbulo e índice. La API consolidada cubre materias/referencias solo en normas con texto consolidado.
- La entrada en vigor se cita desde la disposición final y solo se calcula para la frase de día siguiente sin plazo/condición adicional. La disposición con excepción no calcula fecha; tests comprueban que los cinco años erróneos de Entrega 1 se rechazan.
- Ollama 0.40.21 aceptó `think:false`; `qwen3:8b` Q4_K_M es el único generador instalado. Prueba breve: 40,80 s, 833 tokens de prompt, 176 de salida y 4,34 tokens/s; JSON estructurado válido y sin razonamiento devuelto. En `ollama ps`: 65% CPU / 35% GPU; memoria disponible: 14 GiB.
- Texto largo de 16.000 caracteres: `prompt_eval_count=4.224/16.384` en 33,60 s, sin truncamiento según el contador. `nomic-embed-text` solo permite embeddings; no se descargaron modelos.
- Pipeline local implementado: selección por contexto/tiempo, generación estructurada sin campo de vigencia, limpieza de `<think>`, verificación de cifras, fechas, referencias, idioma y forma, regeneración única, rechazo persistente, límites map/reduce y métricas de modelo/contexto/latencia/tokens.
- La verificación reforzada detecta las cinco fechas/años erróneos de las salidas crudas de Entrega 1; los cinco casos tienen tests. Para la muestra de 110 textos, 90 caben con la estrategia y el límite actual; 20 requieren más de cuatro bloques.
- Estimación para esas 90 normas: unas 6,5 h, a partir de 125,7 tokens/s de entrada en texto largo y 4,34 tokens/s de generación. No es una garantía: el primer benchmark real por bloques (BOE-A-2026-24700) agotó 300 s sin salida, así que no se completó la comparativa nueva de cinco normas ni se validó el rendimiento por bloques.
- `presentacion.explicacion_minima_boe` muestra metadatos oficiales, citas cortas y “Función experimental”; no se añadieron callbacks ni cambios al flujo del bot (Entrega 3).
- Migración, extracción, caché, pipeline, verificador y salida mínima están cubiertos por pruebas; suite completa: 197 pasaron. `scripts/verificar_integridad.py`, `compileall` de módulos de la tarea y `git diff --check` correctos.

## (x) Tarea 15b — explicaciones de títulos (Entrega 1)
- Auditoría sin cambios en el bot ni en la BD; se usó únicamente Ollama en loopback y títulos ya guardados.
- Recuento actual: meta 3; leyes 194; votaciones 15; diputados 413; votos nominales 4.550; votos por grupo 117; seguimientos 2; avisos 0; resto: diputados_alias 0, grupos 9, grupos_alias 12, sesiones 3, votacion_norma 4, suscriptores 1, boe_textos 0, resumenes_boe 0, resumenes_avisos_error 0. Integridad correcta.
- Cobertura: 194/194 títulos de norma únicos (55/267,26/952 caracteres, mínimo/media/máximo); 15/15 títulos de votación almacenados únicos (72/194,8/377).
- Para votaciones, el JSON oficial expone `informacion.textoExpediente`, que `scraper.py` parsea como `expediente`, pero no se guarda como título; `votaciones.titulo` mezcla orden del día e iniciativa. No existe `titulo_iniciativa`.
- Hay 13 JSON locales con `textoExpediente`; para los puntos 1–5 el título de iniciativa repetido está en esa caché. Los votos de sesión 203 carecen de JSON y sus títulos incluyen el RDL tras el encabezado. La caché BOE preexistente (110 HTML; 25.918.448 bytes en 235 ficheros) se conserva intacta y no se usó para el modelo.
- Benchmark `qwen3:8b`, Ollama 0.40.21, 20 títulos por modo, `num_ctx=2048`, `num_predict=200`, `temperature=0,1`, `seed=42`, `keep_alive=30m`: `think=false` frío n=5 mediana/p90 21,41/24,65 s; caliente n=15 10,25/16,48 s; salida 5,97 tokens/s.
- `think=true`: frío 41,24/44,49 s; caliente 35,48/36,93 s, 5,88 tokens/s; las 20 respuestas agotaron 200 tokens de razonamiento y no entregaron JSON válido. Solo hay otro modelo instalado, `nomic-embed-text` (embeddings).
- `ollama ps`: 52% CPU/48% GPU, 5,7 GB, contexto 2048; memoria disponible 14.765 MiB. No se descargaron modelos.
- Prototipo `think=false`: 20 salidas; sin cifras, fechas ni referencias ajenas; una falsa alerta de nombre propio por tilde en “Comisión Mixta”. El léxico de efecto detectó tres títulos para regeneración; RDL 45/2026 siguió fallando tras un reintento y debe rechazarse. Los controles mecánicos no acreditan fidelidad semántica.
- Hay 202 títulos únicos previstos tras normalizar y guardar títulos de iniciativa con la caché local: estimación caliente ≈38 min (mediana ≈35 min), sin reintentos. La mediana caliente cumple 15 s, pero p90 y frío la superan; petición viable con modelo precalentado, timeout y respaldo, y lote recomendado para cobertura completa.
- Estado al cierre de Entrega 1: faltaban migración v9, callbacks/pantallas/worker y generador/evaluador de títulos. Permanecen `RESUMEN_*`, el flujo de resúmenes de texto y sus scripts/tests; no borrar tablas/caché.
- Tests de la línea base: 197 pasaron, no 167. La verificación previa a v9, el checkpoint y la copia SQLite verificada se completaron en Entrega 2.

## (xi) Tarea 15b — explicaciones de títulos (Entrega 2)
- Commit de retorno anterior a los cambios: `f6b4f35` (“Añade el pipeline local de resúmenes BOE (tarea 15)”).
- Antes de migrar: `backups/transparencia.db.20261211T181300Z.v8-before-v9.bak`, creado con `Connection.backup` tras `PRAGMA wal_checkpoint(TRUNCATE)`. `integrity_check=ok`, `foreign_key_check` vacío y sumas lógicas por tabla iguales entre origen y copia. Recuentos previos coinciden con esta ficha: 194 leyes, 15 votaciones, 413 diputados, 4.550 votos nominales, 117 votos por grupo, 2 seguimientos, 1 suscriptor; tablas BOE/resúmenes vacías.
- Esquema v9 aplicado y verificado, con recuentos anteriores preservados. `explicaciones_titulo` (0) y `explicaciones_avisos_error` (0). `titulo_iniciativa` rellenado en 15/15 votaciones únicamente desde JSON local y títulos HTML ya almacenados; el cargador HTML y parser JSON persisten el campo en nuevas cargas. Los votos 130/1 y 130/5 usan respaldo sin invocar el modelo.
- Glosario versionado `glosario-titulos-1`: 9 definiciones aprobadas copiadas del glosario actual y 32 propuestas `revisado=0`, detalladas en `docs/glosario_titulos_borrador.md`; como máximo 4 definiciones aprobadas se inyectan. `explicacion-titulos-5` atribuye acusaciones/valoraciones a su proponente o las cita literalmente. Verificador: 18 controles, diagnósticos persistidos con control y token concreto, comprobación jurídica/parlamentaria y solapamiento informativo de bigramas.
- `OLLAMA_MODEL=gemma3:4b` es el valor predeterminado provisional y sigue siendo configurable; la elección definitiva espera la evaluación humana. Ollama se midió con Gemma como único modelo cargado (`ollama ps`: 2,9 GB, 33% CPU / 67% GPU, contexto 2048; VRAM libre: 958 MiB de 4096 MiB). En 20 títulos, frío n=5: mediana/p90 14,17/29,73 s; caliente n=15: 7,30/11,11 s. Pasaron 18/20 explicaciones tras un reintento; LO 4/2026 y RDL 41/2026 pasaron 18/18 controles cada una. Proyección caliente para ~202 títulos: ≈25 minutos, sin reintentos ni arranque.
- Los casos 130/1 y 130/5 usan respaldo sin llamar al modelo, aunque haya un título general en la caché; el texto de respaldo también indica el punto. La prueba automatizada captura los mensajes de Ollama para los casos 11 y 14 y comprueba que no se filtran encabezados del orden del día. Detalle y mensajes exactos: `docs/prototipo_explicaciones_titulos.md`.
- `2.023` no se equipara con `2023`; solo se normalizan separadores en importes monetarios y el ordinal `1.9.ª` tiene cobertura de prueba. `Propuesta de Ley` se rechaza si el título dice `Proyecto de Ley`; la negativa conserva en `comprobaciones_fallidas` y `motivo_rechazo` el nombre del control y el token concreto. El solapamiento de bigramas se informa sin intervenir en la aceptación.
- Durante la Entrega 2, `EXPLICACION_PETICION=0`; la variable y su modo síncrono se retiraron en Entrega 4 al introducir solicitudes persistentes. El rechazo de #17 («múltiples tramas corruptas…») no se corrigió en el único reintento; ese patrón fuerza siempre el respaldo y no llama al modelo. Los votos por puntos 130/1 y 130/5 tampoco llaman al modelo cuando falta el título de iniciativa.
- La generación nocturna usa lock de proceso compartido con worker y peticiones, concurrencia 1 y copia SQLite verificada con `Connection.backup`, checkpoint TRUNCATE, integridad, claves foráneas y sumas lógicas antes de escribir.
- Las pantallas incluyen «Informar de un error» con recuento anónimo, vuelven al origen guardado (norma/diputado/lista) y muestran siempre la advertencia de función experimental. Las explicaciones se muestran cuando `estado='ok'`; no existe revisión manual.
- Para Entrega 4, la evaluación debe usar 30 títulos y marcar al menos 15 que no se hayan usado al ajustar el prompt; comparar con/sin glosario y puntuar fidelidad, claridad, neutralidad y utilidad.

- Lote completo reanudado sobre 202 títulos únicos: 181 `ok`, 21 `rechazado`, 0 `error`. La ejecución de continuación procesó 93 pendientes en 907,0 s: 79 `ok`, 12 `rechazado`, 0 `error` y 2 respaldos directos sin modelo. Los 130/1 y 130/5 no generan ni generan filas de modelo.
- Rechazos automáticos persistidos con control y token concreto: principalmente longitud 350 caracteres, pronombres ambiguos, nombres propios/siglas sin respaldo y recuentos prohibidos. La única activación de la red de acusaciones fue «múltiples tramas corruptas» en la moción del Grupo Popular; quedó `rechazado` con `acusacion_atribuida: token='múltiples tramas corruptas'` y usa siempre respaldo sin llamar al modelo.

## (xii) Tarea 15b — explicaciones de títulos (Entrega 3)
- Implementación original: `l:exp:<id>`, `v:exp:<id>` y `e:report:<tipo>:<id>`; el callback síncrono a petición se retiró al introducir solicitudes persistentes en Entrega 4.
- El worker de concurrencia uno precalienta Ollama, usa backoff ante fallos transitorios y comparte un lock de proceso con los generadores de lote y evaluación.
- La generación por lote toma una copia SQLite mediante `Connection.backup`, checkpoint TRUNCATE y verificación lógica antes de escribir.
- Las tablas y cachés de resúmenes BOE de la tarea 15 siguen conservadas y sin conectarse al bot. No se eliminan tablas, datos ni cachés sin autorización.
- No hay revisión manual de explicaciones: se muestran los registros `estado='ok'`; los rechazados y errores conservan el respaldo. Los títulos con acusaciones fijadas a respaldo no invocan Ollama.
- La edición de solicitud reemplaza el modo síncrono; el `chat_id` queda temporalmente en `explicaciones_solicitudes` y se elimina al notificar, borrar datos, recibir `Forbidden` o notificar caducidad.

## (xiii) Tarea 15b — Entrega 4 y mejora de explicaciones
- Migración v10 aplicada tras copia verificada `backups/transparencia.db.20261211T221014747745Z.explanations.bak`, creada con `Connection.backup` después de `PRAGMA wal_checkpoint(TRUNCATE)`. Se comprobaron `integrity_check`, claves foráneas, recuentos y sumas lógicas: 19 tablas y 5.525 filas antes; las tablas preexistentes conservaron sus sumas salvo `meta`, cuya versión cambió. La tabla nueva `explicaciones_solicitudes` quedó vacía.
- Base actual: 194 leyes, 15 votaciones, 202 explicaciones conservadas de `explicacion-titulos-5` (181 `ok`, 21 `rechazado`) y 202 registros de `explicacion-titulos-7` (163 `ok`, 39 `rechazado`); cero solicitudes temporales e informes de error. `boe_textos` y `resumenes_boe` siguen vacías; `integrity_check=ok` y `foreign_key_check` vacío. Los votos por puntos 130/1 y 130/5 usan respaldo sin fila de modelo.
- El prompt activo de trabajo es `explicacion-titulos-7`: pide explicar acción, objeto y relación entre temas sin copiar la estructura, con máximo 450 caracteres, conservando el anclaje en título/glosario y la atribución de acusaciones. Las definiciones solo aclaran términos entre paréntesis. `gemma3:4b` sigue como modelo predeterminado provisional. El glosario está en `glosario-titulos-2`: 55 entradas, 9 revisadas y 46 propuestas que no se envían al modelo.
- Las solicitudes guardan temporalmente `chat_id`, hash del título, origen, fecha y estado; hay cuota, prioridad frente al lote, generación compartida por título, recuperación tras reinicio, backoff y caducidad. Se permiten IDs negativos válidos de grupos. El modo síncrono `EXPLICACION_PETICION`/`EXPLICACION_TIMEOUT` está retirado.
- La evaluación pareada local de 30 títulos con/sin glosario está en `docs/evaluacion_explicaciones.md`; cubre decreto-ley, ley, ley orgánica, enmienda, moción, PNL y dictamen, con 27 títulos no usados en el ajuste, 6 previamente rechazados, 7 largos y 6 votaciones. La rúbrica sigue en blanco para evaluación humana.
- `explicacion-titulos-7` se generó para los 202 títulos únicos generables. El lote final procesó 180 entradas en 2.371,3 s: 136 `ok`, 42 `rechazado` y 2 respaldos directos. Tras corregir falsos positivos de capitalización al inicio de frase (también tras paréntesis), se regeneraron 9 rechazos con copia verificada `backups/transparencia.db.20261211T235830487924Z.explanations.bak`, tomada mediante `Connection.backup` tras `wal_checkpoint(TRUNCATE)` y verificada por recuentos, sumas lógicas e integridad: 7 pasaron a `ok` y 2 siguen rechazados por controles independientes. Resultado final: 163 `ok`, 39 `rechazado`, 0 `error`; una única regla de acusación activada, «múltiples tramas corruptas», que permanece en respaldo permanente.
- El informe pareado conserva los controles originales de su ejecución del 2026-12-11; la corrección del verificador se aplicó después y se documenta aquí. El glosario aún requiere revisión humana, además de la prueba en móvil y la rúbrica de fidelidad, claridad, neutralidad y utilidad. No se ha borrado ningún módulo, tabla ni caché.

## (xiv) Tarea 16 — documentación técnica exhaustiva
- Entrada única de navegación: `docs/FUNCIONAMIENTO.md`, con secciones enlazadas en `docs/funcionamiento/`.
- Se documentaron arquitectura, fuentes, esquema vigente, módulos, explicaciones locales, código legado, scripts, tests, decisiones, operación y guía de continuación.
- Las discrepancias con la implementación, la documentación histórica y las dudas no resueltas se registran en `docs/funcionamiento/07_operacion_decisiones_y_glosario.md`; no se modificó código funcional ni la BD.
- Verificador de cobertura: `scripts/verificar_documentacion.py`; prueba de repositorio: `tests/test_documentacion.py`.
