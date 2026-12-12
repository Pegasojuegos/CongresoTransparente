> **Documento histórico/obsoleto como guía técnica actual.** Para el funcionamiento vigente, consulta [FUNCIONAMIENTO.md](FUNCIONAMIENTO.md).

# Auditoría inicial — Tarea 1

Fecha de comprobación: 2026-12-09. Se inspeccionaron los archivos locales, `transparencia.db` en modo SQLite de solo lectura y las fuentes oficiales indicadas. El ZIP y las respuestas del BOE se guardaron solo en temporales. No se envió ningún mensaje a Telegram.

## Comprobación de la fase anterior

| Componente | Resultado |
|---|---|
| Migración y clave de votación | Existe. `votaciones` tiene `UNIQUE (legislatura, sesion, numero_votacion)` y `meta.schema_version=2`. La prueba de migración idempotente verifica que conserva `leyes`, suscriptores y metadatos. Riesgo: si encuentra el esquema antiguo, elimina `votaciones` y los detalles asociados; no hace copia previa ni migra esos votos. |
| `scripts/auditoria.py` | Existe y ejecuta contra una copia. Es de solo lectura en las consultas que realiza, pero abre la BD en modo normal y usa `print`. Además, cuenta como «sin detalle» solo votaciones sin URL PDF/XML/JSON: así informó 0 aunque hay dos filas `sin_detalle`. |
| `scripts/backfill_votaciones.py` | Existe; `--help` funciona y la carga del 2026-10-02 guardó dos votaciones en una BD temporal. No se ejecutó sobre la BD real porque `init_db` y el backfill escriben en ella. |
| Parser de votaciones por fecha | Existe: admite `AAAA-MM-DD` y `dd/mm/aaaa`, solicita `targetDate` y filtra por la fecha devuelta. Los parsers tienen fixture real de 2025; no se hizo una nueva carga de red del histórico. |
| Detalle por votación JSON/PDF | Existen ambos parsers y el guardado/validación. Las pruebas analizan fixtures JSON y PDF de la sesión 195, con 350 filas cada uno; la BD guarda detalle en 13 votaciones. |
| Tabla `diputados` | Existe; contiene 412 filas (legislatura XV). |

Las pruebas del repositorio terminaron con **34 passed** usando `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`; sin esa variable, el entorno carga un plugin ROS externo que falla al importar `yaml`.

No falta ninguno de los seis componentes solicitados. Además, el backfill se ejecutó para 2026-10-02 contra una BD temporal: terminó correctamente y guardó las dos votaciones de esa fecha; no procesó detalles (`--max-detalles 0`).

## Cobertura real de la BD

| Métrica | Valor |
|---|---:|
| Primera fecha de votación guardada | 2025-09-10 |
| Última fecha de votación guardada | 2026-10-02 |
| Votaciones con detalle nominal (`detalle_estado=ok`) | 13 de 15 |
| Votaciones sin detalle nominal (`sin_detalle`) | 2 de 15 |
| Hueco de la última votación hasta hoy (2026-12-09) | 68 días |
| Iniciativas guardadas | 194; última fecha 2026-11-24 |

Las dos votaciones sin detalle son de la sesión 203 (1 y 2). `no_votan` también es `NULL` en esas dos filas.

## ZIP oficial de la sesión 203

Se descargó temporalmente `https://www.congreso.es/webpublica/opendata/votaciones/Leg15/Sesion203/20261002/VOT_20261002180000.zip` (HTTP 200, **21.850 bytes**). Contiene dos gráficos circulares PNG: `sesion203votacion1.png` (11.046 bytes; Sí 172, No 178, Abstenciones 0) y `sesion203votacion2.png` (11.079 bytes; Sí 166, No 184, Abstenciones 0). No contiene JSON, XML ni PDF, y los gráficos solo muestran recuentos, por tanto no hay detalle nominal por votación dentro de este ZIP. No se guardó en la BD.

## Tipos y apartados de las fuentes

`TIPO` del JSON oficial de iniciativas (194 filas; coincide con `leyes.estado`):

| Tipo literal de fuente | Frecuencia |
|---|---:|
| Reales decretos | 157 |
| Leyes | 22 |
| Leyes organicas | 15 |

Encabezados `h4` reales leídos de `sources/votaciones.html` (sesión 203) y `tests/fixtures/votaciones-2025-09-10.html` (muestra de otra fecha):

| Encabezado literal | Frecuencia en esas dos páginas |
|---|---:|
| PUNTO UNICO. Convalidación o derogación de Reales Decretos-leyes. | 1 |
| III. Proposiciones no de Ley. | 1 |
| IV. Mociones consecuencia de interpelaciones urgentes. | 1 |
| VIII. Debates de totalidad de iniciativas legislativas. | 1 |
| IX. Declaración sobre la Cuenta General del Estado. | 1 |

La frecuencia de encabezados es de estas dos capturas, no de todo el histórico.

## Muestra de 25 títulos y referencias extraídas

Se aplicó una regex sobre el primer número explícito con formato `Real Decreto-ley N/AAAA`, `Real Decreto Legislativo N/AAAA`, `Ley Orgánica N/AAAA` o `Ley N/AAAA`; salida abreviada como `RDL`, `RDLeg`, `LO` o `Ley`. Los títulos se muestran truncados a 135 caracteres; `—` significa que no se extrajo referencia de ese título.

| Fuente | Fecha | Título real (extracto) | Referencia |
|---|---|---|---|
| Ley | 01/10/2026 | Ley 4/2026, de 1 de octubre, por la que se modifican el Texto Refundido de la Ley General de derechos de las personas con discapacidad… | Ley 4/2026 |
| Ley | 29/07/2026 | Ley 3/2026, de 29 de julio, de modificación de normas sobre el programa de cribado neonatal del Sistema Nacional de Salud… | Ley 3/2026 |
| Ley | 29/07/2026 | Ley 2/2026, de 29 de julio, de modificación del Real Decreto Legislativo 8/2015, de 30 de octubre… | Ley 2/2026 |
| Ley | 08/04/2026 | Corrección de errores de la Ley 1/2026, de 8 de abril, integral de impulso de la economía social. | Ley 1/2026 |
| Ley | 08/04/2026 | Ley 1/2026, de 8 de abril, integral de impulso de la economía social. | Ley 1/2026 |
| Ley | 26/12/2025 | Ley 10/2025, de 26 de diciembre, por la que se regulan los servicios de atención a la clientela. | Ley 10/2025 |
| Ley | 03/12/2025 | Ley 9/2025, de 3 de diciembre, de Movilidad Sostenible. | Ley 9/2025 |
| Ley | 29/09/2025 | Ley 8/2025, de 29 de septiembre, por la que se modifican la Ley 48/1960… | Ley 8/2025 |
| Ley | 28/07/2025 | Ley 7/2025, de 28 de julio, por la que se crea la Agencia Estatal de Salud Pública… | Ley 7/2025 |
| Ley | 28/07/2025 | Ley 6/2025, de 28 de julio, de modificación de la Ley 19/1994… | Ley 6/2025 |
| Ley | 24/07/2025 | Ley 5/2025, de 24 de julio, por la que se modifican el texto refundido de la Ley sobre responsabilidad civil… | Ley 5/2025 |
| Ley | 24/07/2025 | Ley 4/2025, de 24 de julio, por la que se modifica la Ley 28/1990… | Ley 4/2025 |
| Ley | 29/04/2025 | Ley 3/2025, de 29 de abril, por la que se modifica la Ley 12/2002… | Ley 3/2025 |
| Votación | 2026-10-02 | PUNTO UNICO. Convalidación o derogación de Reales Decretos-leyes. · Real Decreto-ley 26/2026… | RDL 26/2026 |
| Votación | 2026-10-02 | PUNTO UNICO. Convalidación o derogación de Reales Decretos-leyes. · Real Decreto-ley 27/2026… | RDL 27/2026 |
| Votación | 2026-09-09 | IV. Convalidación o derogación de Reales Decretos-leyes. · Real Decreto-ley 20/2026… | RDL 20/2026 |
| Votación | 2026-09-09 | IV. Convalidación o derogación de Reales Decretos-leyes. · Tramitación como Proyecto de Ley… del Real Decreto-ley 20/2026… | RDL 20/2026 |
| Votación | 2025-09-10 | III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 5. | — |
| Votación | 2025-09-10 | III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 1. | — |
| Votación | 2025-09-10 | III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 2. | — |
| Votación | 2025-09-10 | III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 3. | — |
| Votación | 2025-09-10 | III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 4. | — |
| Votación | 2025-09-10 | III. Proposiciones no de Ley. · Proposición no de Ley del Grupo Parlamentario Socialista… | — |
| Votación | 2025-09-10 | IV. Mociones consecuencia de interpelaciones urgentes. · Moción… del Grupo Parlamentario VOX… | — |
| Votación | 2025-09-10 | IV. Mociones consecuencia de interpelaciones urgentes. · Moción… del Grupo Parlamentario Popular… | — |

## Comprobación de coincidencias BOE

Se consultó `GET https://boe.es/datosabiertos/api/boe/sumario/{AAAAMMDD}` con `Accept: application/json`, a partir del día siguiente a la fecha de cada norma. La fuente del Congreso indica fecha de boletín 2026-11-21 para RDL 41/2026 y 2026-11-25 para RDL 42–45/2026. En esos sumarios, sección I, título y referencia exactos coinciden:

| Norma | Fecha de la norma | Sumario consultado | Referencia exacta / identificador BOE |
|---|---|---|---|
| Real Decreto-ley 41/2026 | 2026-11-20 | 2026-11-21, número 290 | Sí: RDL 41/2026 — BOE-A-2026-24438 |
| Real Decreto-ley 42/2026 | 2026-11-24 | 2026-11-25, número 293 | Sí: RDL 42/2026 — BOE-A-2026-24700 |
| Real Decreto-ley 43/2026 | 2026-11-24 | 2026-11-25, número 293 | Sí: RDL 43/2026 — BOE-A-2026-24701 |
| Real Decreto-ley 44/2026 | 2026-11-24 | 2026-11-25, número 293 | Sí: RDL 44/2026 — BOE-A-2026-24702 |
| Real Decreto-ley 45/2026 | 2026-11-24 | 2026-11-25, número 293 | Sí: RDL 45/2026 — BOE-A-2026-24703 |

La consulta confirmó que sí se podrían enlazar por referencia exacta y fecha. El código actual no lo consigue: `buscar_publicacion_boe` busca `Ley [Orgánica] N/AAAA`, no `Real Decreto-ley`; además `_section_one_items` reemplaza la marca de sección I al visitar el departamento (`codigo=7723`), de modo que devuelve cero elementos para esta estructura actual anidada (`seccion → departamento → texto → epigrafe → item`). En la muestra 2026-11-25 el API devolvió las cuatro RDL dentro de sección I, pero el helper actual encontró cero.

## Telegram y errores reportados

- Librería instalada: **python-telegram-bot 21.11.1**. `LinkPreviewOptions(is_disabled=True)` se importa e instancia localmente. No se llamó a la API de Telegram ni se envió ningún mensaje, así que la aceptación por el servidor no queda probada. Para verificarla sin usuarios reales: usar un chat privado de prueba controlado por el equipo, enviar una muestra con `parse_mode=HTML`, `<blockquote expandable>…</blockquote>` y `link_preview_options=LinkPreviewOptions(is_disabled=True)`, y comprobar respuesta sin error y previsualización desactivada.
- «No votan: None»: el parser lee el recuento en `counts`, pero al construir el registro final no lo copia a `no_votan`; SQLite conserva `NULL`. `_vote_detail_text` usa `.get("no_votan", ...)`, que no sustituye un valor existente `None`, y muestra literalmente `None`.
- GSUMAR «todos no»: no corresponde a la sesión 203 de la BD examinada: esa sesión tiene cero filas en `votos_grupo` y `votos_diputado`. La lista que sí existe está ligada al **ID interno 5**, sesión 130, votación 5 del 2025-09-10: 26 filas GSUMAR con sentido `no`. Sus URLs apuntan al JSON/PDF nominal oficial de esa votación. Sus sumas por grupo coinciden con el total publicado: Sí 146, No 202, abstenciones 0, no votan 2; las filas nominales también suman esos totales. La validación implementada compara agregados contra el HTML, pero no es una validación independiente de la pertenencia de cada nombre al grupo; varios `diputado_id` son `NULL`.
- Cabecera después de los diputados: no reproducible en el código/BD actuales. `/votacion` no lista diputados; los callbacks que sí los listan construyen título antes de filas y las respuestas se envían secuencialmente. Si ocurrió, no corresponde al flujo inspeccionado y requiere identificar el mensaje/ID que lo produjo.
- `/votacion 5` frente a «ID: 2»: en la BD actual no hay bug de búsqueda reproducible. El comando usa ID interno; el ID 5 devuelve sesión 130, votación 5. ID 2 es sesión 203, votación 2. El número de votación oficial solo tiene sentido junto a sesión/legislatura. Si el mismo comando devolvió ID 2, el proceso activo apunta a otra BD/estado o la entrada interpretada no fue el ID de la ficha. Las dos etiquetas mostradas corresponden a claves distintas y causan confusión.
- «PDF oficial»: `_vote_detail_text` etiqueta `pdf_url or detalle_url` de forma fija. En sesión 203 el parser guarda bajo `pdf_url` el enlace `Detalle` del Diario de Sesiones (`/public_oficiales/...`), no el PDF nominal individual. La etiqueta debe indicar el destino real.
- Mensaje suelto de falta de grupos: el callback `vg:` llama a `edit_message_text` con solo «Esta votación no tiene detalle por grupos disponible.» al encontrar lista vacía. No incluye título, fecha o contexto de la votación.
- `/ultimas_leyes`: el JSON de iniciativas ofrece PDF del Congreso y no URL BOE. Los 194 registros tienen `boe_url=NULL`; el bloque de Telegram solo agrega BOE si el campo existe y no enlaza votaciones. No obstante, las cinco RDL recientes sí tienen coincidencia BOE exacta; es un fallo del cruce indicado arriba.
- `/ley 42/2026`: el handler consulta votaciones por `expediente` exacto, no por referencia de norma ni tabla `leyes`. El registro de RDL 42/2026 tiene `expediente=json:<sha256>` y `numero_ley=42`; `42/2026` no es el expediente parlamentario esperado por este comando.

## Riesgos

1. Migrar un esquema antiguo puede borrar el histórico de votaciones/detalles y no crea copia automáticamente.
2. El backfill modifica la base; no ejecutarlo sin copia temporal con marca de tiempo.
3. La auditoría informa cero votaciones sin detalle porque trata la existencia de un PDF —aunque sea un Diario de Sesiones— como detalle nominal.
4. El cruce BOE tiene falsos negativos pese a que la API contiene coincidencias exactas.
5. IDs internos, números de votación y referencias normativas se presentan o esperan sin suficiente distinción.
6. La sesión 203 carece de detalle nominal; no atribuirle listas de diputados a partir del ZIP de dos PNG.
7. El `User-Agent` configurado es una cadena genérica de navegador y no identifica el proyecto; revisar antes de ampliar descargas automáticas.

No se crearon scripts exploratorios persistentes: las consultas se ejecutaron contra SQLite en modo de solo lectura y las descargas fueron temporales.
