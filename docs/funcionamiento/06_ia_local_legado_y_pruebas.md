# Explicaciones locales, pipeline legado y pruebas

## Explicación de títulos: datos de entrada y versiones

`explicacion_titulos.py` implementa una explicación acotada al título de la iniciativa, no un resumen del texto jurídico. `normalizar_titulo` normaliza espacios y caracteres para la clave estable; `hash_titulo` calcula SHA-256 del título normalizado. `titulo_para_norma` selecciona título de norma; `titulo_para_votacion` intenta usar `titulo_iniciativa`, no encabezados del orden del día; una votación por puntos sin iniciativa válida obtiene respaldo directo. `contexto_norma`/`contexto_votacion` solo clasifican el tipo, no agregan hechos al prompt.

`cargar_glosario(path)` valida el JSON completo (versión no vacía, tipos, términos únicos, patrones compilables, definición y bandera revisada). Devuelve la versión indicada por los datos y todas las entradas tipadas. `definiciones_aplicables(titulo,glosario,limite=4)` selecciona solo definiciones `revisado=1` cuyo patrón aparece en el título, con máximo efectivo de cuatro. La versión del JSON no es constante Python. Las propuestas `revisado=0` nunca se envían al cliente local.

`OllamaTituloClient` restringe endpoint local, construye solicitud JSON estructurada con solo título/contexto/definiciones permitidas, aplica timeout y parámetros configurados, quita bloques de razonamiento y produce error explícito ante timeout, HTTP, JSON o contenido inválido. `prewarm` carga el modelo sin generar una explicación de usuario. `generar_explicacion` consulta la clave versionada antes de llamar al modelo; verifica la respuesta, puede efectuar un reintento con `RETRY_REMINDER` en temperatura cero y guarda `ok`, `rechazado` o `error`. Solo devuelve texto del modelo cuando pasa todos los checks; los otros estados usan `generar_respaldo`. Los títulos fijados por `titulo_exige_respaldo` quedan registrados como rechazados y no invocan el modelo. `generar_explicacion_votacion` fuerza texto neutral directo cuando no hay título de iniciativa recuperable.

### Verificador mecánico

`verificar_explicacion` valida JSON/esquema, prefijo y longitud (máximo vigente 450 caracteres), fuente/cifras/fechas/referencias, léxico, terminología jurídica, metalinguaje, puntuación, atribución, tilde de “Según”, uso de “el título no lo detalla”, aplicación parentética de definiciones, ambigüedad, postura, referentes claros, ausencia de recuentos de elementos y forma. Devuelve `VerificacionTitulo` con checks y fallos; `_diagnostic` registra control y token concreto. Los helpers `_numbers`, `_number_key`, `_number_words`, `_unmatched_number_tokens`, `_reference_key`, `_unsupported_proper_noun`, `_lexical_failures`, `_accusation_terms`, `_accusation_terms_in_title`, `_configured_term_pattern` y `_accusation_is_attributed` hacen comprobaciones parciales especializadas. `medir_solapamiento_bigramas` es métrica informativa y no criterio de aceptación.

El verificador es mecánico: no determina que el texto sea jurídicamente correcto ni reemplaza evaluación humana. `docs/evaluacion_explicaciones.md` mantiene la comparación pareada de 30 títulos y una rúbrica humana en blanco; `docs/prototipo_explicaciones_titulos.md` conserva benchmarks y salidas históricas, no constituye evaluación actual. `scripts/evaluar_explicaciones.py` usa muestras locales/caché, puede emitir informe a `--salida` y recibe `--modelo`; el modo de prueba no requiere red de Congreso ni Ollama para el chequeo de caché, pero evaluar generación sí requiere el servicio local.

## Worker y generación por lotes

`explicacion_service.py` define `ExplicacionItem` (origen, ID interno, título, contexto, fecha y punto) y `ExplicacionWorker`. `generation_lock(blocking)` usa `fcntl.flock` sobre un lock junto a la BD para serializar worker, evaluación y lote en el mismo host. La cola de prioridad coloca solicitudes explícitas antes de títulos de cobertura; `_queued` evita duplicar un hash dentro del proceso. Al iniciar, `run` intenta precalentar, procesa solicitudes caducadas, restaura `procesando` a `pendiente`, recupera solicitudes persistentes y encola un lote reciente. La concurrencia efectiva es uno. Los errores transitorios se reencolan con backoff exponencial acotado; fallos definitivos notifican y conservan el respaldo. La solicitud se elimina una vez notificada correctamente; si falla el envío se deja pendiente para reintento.

`listar_titulos_unicos(incluir)` lee SQLite local, excluye demo, elimina duplicados por hash y ordena recientes primero; `enqueue_recent` respeta límite de arranque, `enqueue_after_update` usa máximo de cola. `scripts/generar_explicaciones.py` valida tipos, crea copia SQLite vía `Connection.backup` después de checkpoint, compara integridad/recuentos/sumas lógicas, toma lock y procesa entradas; opciones: `--limite`, `--incluir` (`normas`, `votaciones`), `--solo-pendientes`, `--modelo`. No contacta fuentes del Congreso; el modelo Ollama es local y opcionalmente requerido según haya elementos que generar. Si la BD no coincide con la copia validada, aborta en lugar de continuar silenciosamente.

## Código legado de resúmenes de texto BOE

`boe_textos.py` y `resumenes_boe.py` conservan extracción y generación experimental de textos BOE. `BOEClient` aplica robots, límite de ritmo y consulta permitida al HTML `txt.php`; `parse_boe_html` extrae metadatos, preámbulo, secciones y referencias. `resumenes_boe.py` implementa selección/resumen en bloques, verificación mecánica y cliente Ollama independiente. `resumen_prompts.py` es su prompt, distinto al prompt de títulos.

Este pipeline está desconectado del flujo normal del bot; tablas `boe_textos` y `resumenes_boe` están vacías en la BD observada, pero quedan módulos, fixtures/caché y scripts/tests. `RESUMEN_*` son constantes fijas de compatibilidad, no variables `.env`. No eliminar código/datos solo por estar inactivos: decisión pendiente de autorización y migración.

## Scripts de operación y sus argumentos

Los argumentos son los literales registrados mediante `argparse` en la versión local del código:

| Script | Argumentos | Efecto |
|---|---|---|
| `scripts/auditoria.py` | ninguno | Lee BD y produce diagnóstico de datos/cobertura; no argumento de escritura. |
| `scripts/backfill_votaciones.py` | `--desde`, `--hasta`, `--legislatura`, `--max-detalles`, `--solo-leyes`, `--presupuesto` | Descarga/reprocesa períodos y guarda votaciones/detalles en la BD configurada. Requiere acceso Congreso bajo políticas normales. |
| `scripts/backup_db.py` | `--db`, `--dir`, `--retencion` | Copia SQLite con Backup API y aplica retención al directorio indicado. |
| `scripts/enlazar_boe.py` | `--desde` | Busca publicaciones BOE pendientes a partir de fecha y persiste asociaciones únicas. |
| `scripts/evaluar_explicaciones.py` | `--salida`, `--modelo` | Ejecuta evaluación local y guarda informe en el destino indicado; puede invocar Ollama. |
| `scripts/generar_explicaciones.py` | `--limite`, `--incluir`, `--solo-pendientes`, `--modelo` | Genera caché versionada tras copia verificada y lock; puede invocar Ollama. |
| `scripts/importar_padron.py` | `--carpeta`, `--dry-run`, `--db` | Importa padrón local; `--dry-run` evita persistir. |
| `scripts/preview_pantallas.py` | ninguno | Renderiza previsualizaciones locales de pantallas. |
| `scripts/probar_ollama.py` | `--modelo`, `--texto-largo`, `--omitir-contexto`, `--comparar-cinco` | Benchmarks del servicio Ollama local y fixtures; puede enviar prompts al endpoint local. |
| `scripts/reconciliar_diputados.py` | `--db`, `--legislatura` | Inspecciona/reconcilia nombres del padrón y alias en BD. |
| `scripts/resolver_revision.py` | `--alias`, `--diputado-id`, `--dry-run`, `--db` | Resuelve un alias hacia diputado; persiste salvo `--dry-run`. |
| `scripts/sondear_acceso.py` | `--navegador`, `--reanudar` | Hace sondeo acotado Congreso; puede seleccionar transporte y reanudar estado local. |
| `scripts/verificar_documentacion.py` | `--db`, `--emitir-inventarios` | AST/cobertura, lee BD con URI `mode=ro`; `--emitir-inventarios` escribe solo en stdout. |
| `scripts/verificar_integridad.py` | ninguno | Comprueba invariantes de integridad; su expectativa de esquema v8 es obsoleta frente a la v10 observada. |
| `probar_navegador.py` | ninguno | Utilidad de prueba CDP independiente; no importada por el flujo de producción. |

`--db` puede cambiar el archivo objetivo; confirmar ruta antes de cualquier script que escribe. `--desde` de enlace BOE es fecha mínima; `--desde`/`--hasta` de backfill acotan intervalo. Los scripts de benchmark y evaluación pueden consumir mucho tiempo y memoria aunque no accedan a fuentes oficiales.

Invocaciones/opciones detectadas directamente con AST (formas completas para búsqueda):

- `scripts/backfill_votaciones.py --hasta`, `scripts/backfill_votaciones.py --legislatura`, `scripts/backfill_votaciones.py --max-detalles`, `scripts/backfill_votaciones.py --presupuesto`, `scripts/backfill_votaciones.py --solo-leyes`.
- `scripts/backup_db.py --dir`, `scripts/backup_db.py --retencion`.
- `scripts/evaluar_explicaciones.py --salida`.
- `scripts/generar_explicaciones.py --incluir`, `scripts/generar_explicaciones.py --modelo`, `scripts/generar_explicaciones.py --solo-pendientes`.
- `scripts/importar_padron.py --carpeta`, `scripts/importar_padron.py --db`.
- `scripts/probar_ollama.py --comparar-cinco`, `scripts/probar_ollama.py --modelo`, `scripts/probar_ollama.py --omitir-contexto`, `scripts/probar_ollama.py --texto-largo`.
- `scripts/reconciliar_diputados.py --db`, `scripts/reconciliar_diputados.py --legislatura`.
- `scripts/resolver_revision.py --alias`, `scripts/resolver_revision.py --db`, `scripts/resolver_revision.py --diputado-id`.
- `scripts/sondear_acceso.py --navegador`, `scripts/sondear_acceso.py --reanudar`.
- `scripts/verificar_documentacion.py --db`.

## Sources, fixtures, golden files y organización de tests

`sources/` contiene muestras oficiales locales para parseo/reconciliación (incluye JSON de diputados y datos de voto); son fixtures de referencia, no garantía de que toda la Cámara o legislatura esté cubierta. `tests/fixtures/` guarda HTML/JSON/XML/PDF sintéticos o capturados que aíslan los parsers. `tests/golden/` contiene HTML esperado de pantallas; un cambio intencional de presentación requiere comparar salida y actualizar golden con revisión explícita. `data/cache/` guarda recursos de Congreso/BOE y respuestas negativas del sumario; no confundir una caché con una fuente actualizada garantizada.

Los tests principales están organizados por `test_acceso_congreso.py` (política/transporte), `test_scraper.py` (fixtures, parseo, bloqueos y matcher BOE), `test_database.py` (esquema, upserts, integridad), `test_referencias.py`, `test_presentacion.py` (HTML/teclados/golden), `test_bot.py` (comandos/callbacks), `test_main.py` (ciclo/avisos/backoff), `test_explicacion_titulos.py` (normalización/verificador/cliente), `test_explicacion_service.py` (cola, lock, reintento y solicitudes) y `test_resumenes_boe.py` (pipeline legacy). La suite se ejecuta con el runner configurado en el repositorio; la nueva prueba documental llama al verificador en subprocess y no hace red/Ollama.

Las clases locales y métodos auxiliares de tests son dobles de prueba (fake/mock) o fixtures; no son API de producción. El inventario AST adjunto conserva sus nombres para que el verificador detecte omisiones y para permitir abrir su definición exacta.
