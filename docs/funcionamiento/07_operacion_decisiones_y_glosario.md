# Operación, decisiones, continuidad y glosario

## ADR — decisiones verificables e inferidas

Un ADR (registro de decisión arquitectónica) conserva contexto, decisión, razones disponibles y consecuencias. “Motivo documentado” se reserva para una razón que aparece explícitamente en código o documento; no equivale a demostrar que fuera la única razón.

| Decisión | Contexto y decisión | Alternativas consideradas | Motivo y consecuencias | Fecha/commit |
|---|---|---|---|---|
| Identidad pública de una votación | Usar `(legislatura, sesión, número_votacion)` además del `id` técnico SQLite. | No constan alternativas en el registro disponible. | **Motivo documentado:** `docs/ESTADO.md` (f) fija la clave oficial compuesta; separar el ID técnico evita confundir claves locales y públicas. | Fecha/commit de decisión no conservados; consta en `ESTADO.md` (f). |
| Fuente de detalle nominal | Preferir JSON, luego XML, luego PDF, con validación contra recuentos HTML antes de persistir. | El orden de formatos alternativo no está registrado como deliberación. | **Motivo inferido:** formatos estructurados pueden conservar identidad mejor que extracción desde PDF. La motivación comparativa no está formulada expresamente; la consecuencia es rechazar y no persistir inconsistencias. | Fecha/commit de decisión no conservados; implementación actual y `ESTADO.md` (f). |
| Matcher BOE estricto | Aceptar publicación solo si referencia, disposición directa, fecha y unicidad coinciden. | No consta que se evaluara un matcher permisivo. | **Motivo documentado:** evitar asociaciones ambiguas; `ESTADO.md` (j). Consecuencia: candidatos parecidos pueden quedar sin enlace. | Fecha/commit exactos no disponibles; consta en `ESTADO.md` (j). |
| Contexto de navegación en callback | Los botones incluyen parámetros mínimos para volver a grupo/diputado/norma; algunos orígenes de explicación viven en `context.user_data`. | No se documentó elección entre payload íntegro, pila global o estado por usuario. | **Motivo inferido:** mantener payloads acotados y retorno disponible. No es totalmente stateless; los 64 bytes son límite Telegram. | Fecha/commit de decisión no conservados; código actual en `callbacks.py`, `bot.py`, `teclados.py`. |
| Acceso Congreso mediante requests y Brave/CDP | `auto` puede alternar al navegador controlado con reglas, ventanas y presupuestos; no hay proxy ni evasión de desafíos. | No consta una comparación formal con otros navegadores o solo requests. | **Motivo documentado:** respetar robots, ritmos y respuesta de la fuente; `ESTADO.md` y `permiso_congreso.md`. | Fecha/commit exactos no disponibles; documentos citados. |
| Abandono del resumen del texto BOE en bot | El pipeline `boe_textos.py`/`resumenes_boe.py` y sus tablas/cachés permanecen, pero no se integran en navegación normal. | No consta una alternativa descartada formalmente; la integración quedó fuera del flujo. | **Motivo documentado:** `ESTADO.md` (xii) lo declara desconectado; `viabilidad_resumenes_boe.md` registra coste/tiempos y errores de extracción. El código no se borró. | Tarea 15 (xii); commit individual no disponible aquí. |
| Explicaciones solo desde el título | No se envía el texto completo del BOE ni encabezados del orden del día como fuente; contexto identifica tipo/punto. | No consta comparación de prompts que envíen el texto completo como decisión formal. | **Motivo documentado:** acotar hechos al título y evitar inferencias desde encabezados; pruebas en `tests/test_explicacion_titulos.py`. | Tarea 15b; snapshot actual en `667cf17` (2026-12-12), no se atribuye como commit de origen. |
| Controles mecánicos y respaldo | Verificador rechaza estructura/reglas concretas; tras un reintento se muestra respaldo factual, sin revisión humana. | No consta alternativa de revisión manual como flujo implementado. | **Motivo documentado:** reducir contenido no sustentado; `ESTADO.md` (xi–xiii). **Límite:** no prueba fidelidad semántica. | Documentado en `ESTADO.md` (xi–xiii); commits históricos individuales no conservados en esta entrada. |
| Acusaciones: respaldo permanente | Patrón “múltiples tramas corruptas” activa respaldo directo y no modelo. | La alternativa de volver a intentar fue probada y no corrigió la salida. | **Motivo documentado:** el modelo presentó la alegación como hecho y falló el reintento; `prototipo_explicaciones_titulos.md`, ajuste v5. | `explicacion-titulos-5`; fecha/commit exactos no registrados en el documento. |
| `gemma3:4b` | Modelo predeterminado configurable y provisional, no decisión permanente. | Hay mediciones locales de Gemma y `qwen3:8b`; no consta decisión final entre ellos. | **Motivo documentado:** resultados y rendimiento observados, pero `ESTADO.md` deja pendiente valoración humana. | `ESTADO.md` (xi–xiii); commit de selección no atribuido. |
| Solicitudes persistentes | Tabla con chat, hash, origen, fecha y estado; recuperación tras reinicio, cuotas, prioridad y caducidad. | El modo previo síncrono `EXPLICACION_PETICION` se retiró; no consta deliberación sobre otra cola. | **Motivo inferido:** continuar trabajo y notificaciones tras reinicio. Consecuencia: `chat_id` se conserva temporalmente y se elimina al notificar/caducar. | Migración v10 y commit `667cf17` (2026-12-12). |
| Backup por SQLite Backup API + checks lógicos | Antes de migraciones y lotes se hace checkpoint, `Connection.backup`, `integrity_check`, claves/recuentos y sumas lógicas. | No consta otra alternativa en el registro disponible; se indica expresamente que el hash del archivo no sirve por sí solo con WAL. | **Motivo documentado:** el archivo principal puede no reflejar el estado lógico; `ESTADO.md` (w). | Tarea 15, apartados (w)/(xi–xiii); commit individual no atribuido. |

No usar `VERIFICADOR_VERSION` no aparece como una decisión explícita en los documentos ni en el historial accesible: el hecho verificable es que esa constante no existe. No se inventa una deliberación ni una fecha. La alternativa de añadir versión del verificador o hash de reglas no está registrada como considerada; el resultado actual y su impacto en caché se describen abajo. Cambiar solo el código de verificación no modifica la clave y no invalida explicaciones existentes, por lo que es una deuda de diseño abierta, no una política deliberada documentada.

### Historial de prompt y glosario para explicaciones

| Versión | Cambio trazable | Motivo trazable y estado |
|---|---|---|
| `explicacion-titulos-5` | Añade regla para atribuir acusaciones/valoraciones al proponente o citarlas literalmente. | **Motivo documentado:** la salida del modelo presentaba las “múltiples tramas corruptas” como hecho; tras reintento fallido el caso quedó con respaldo permanente. Fuente: `docs/prototipo_explicaciones_titulos.md` (ajuste v5), `docs/ESTADO.md` (xi). |
| `explicacion-titulos-6` | No hay snapshot o diff v6 en la rama; no se encuentra referencia de v6 en la documentación consultada. | **Duda abierta:** no es posible afirmar qué cambió ni cuándo. No se inventa una versión histórica. |
| `explicacion-titulos-7` | Prompt actual: explicar acción, objeto y relaciones sin copiar el orden del título; máximo 450 caracteres; definiciones solo como aclaración parentética; mantiene atribución de alegaciones. | El estado (xiii) documenta el objetivo de claridad/relación, anclaje en título/glosario y el límite. **Motivo inferido:** el límite más amplio que muestras históricas de 350 puede reducir rechazos por longitud; no consta causalidad literal. El archivo `explicacion_prompts.py` se añadió a Git como v7 en `667cf17`, por lo que versiones anteriores no tienen diff de código recuperable en esta rama. |
| `glosario-titulos-1` | `docs/ESTADO.md` (xi) registra 9 aprobadas y 32 propuestas. | Solo las revisadas se envían, con máximo cuatro por título. La motivación de cada definición está en fuentes locales cuando se especifica; no se conserva un snapshot completo v1. |
| `glosario-titulos-2` | JSON actual con 55 entradas: 9 `revisado=1`, 46 `revisado=0`; el JSON se añadió en `667cf17`. | **Motivo inferido:** el aumento de propuestas probablemente busca cubrir más vocabulario. No consta una lista v1 completa para un diff término a término ni evidencia de que las 46 propuestas hayan sido aprobadas. |

No existe `VERIFICADOR_VERSION` ni hash separado del código del verificador o del contenido íntegro de definiciones. La obsolescencia se decide por la clave de caché `(texto_hash, modelo, prompt_version, glosario_version)`: cambiar título normalizado, modelo, versión de prompt o etiqueta de glosario lleva a una clave distinta y permite regenerar. Cambiar solo el código del verificador, o editar definiciones manteniendo la misma etiqueta del JSON, no invalida filas existentes automáticamente. Una salida nueva se verifica al generarse; una falla inicial permite un único reintento inmediato con recordatorio, y si vuelve a fallar queda `rechazado` con diagnósticos y se muestra respaldo. El worker considera `ok` y `rechazado` de la combinación actual como registro presente; reintenta errores transitorios, no regenera por sí solo todos los rechazados históricos. [código: `explicacion_titulos.generar_explicacion`, `explicacion_service._has_current_record`, `database.obtener_explicacion_titulo`]

## Guía de operación

Los pasos siguientes describen rutas observables del repositorio. Antes de ejecutar cualquier comando que escriba, confirmar `.env`, `DB_PATH`, existencia de copia y si el proceso del bot está detenido.

### Instalar, configurar, ejecutar y probar

1. Instalar Python y dependencias declaradas por el proyecto; crear entorno virtual y ejecutar `pip install -r requirements.txt` (o el mecanismo que indique la versión vigente del README si cambia).
2. Copiar `.env.example` a `.env`; configurar `TELEGRAM_BOT_TOKEN`, `DB_PATH` y, si corresponde, accesos de Ollama/Brave. No compartir token ni logs que lo contengan.
3. Arrancar con `.venv/bin/python main.py` desde la raíz. `database.init_db()` aplica migración al iniciar; comprobar logs y `/estado` si existe `ADMIN_CHAT_ID`.
4. Ejecutar suite local con `.venv/bin/python -m pytest`. La verificación documental usa `python3 scripts/verificar_documentacion.py`; no contacta red ni Ollama y abre la BD como SQLite `mode=ro`.
5. Si se cambia presentación, ejecutar tests de presentación/golden y revisar diferencias de HTML escapado y límites Telegram.

### Backfill, auditoría y explicaciones

- Antes de backfill, crear copia con `python3 scripts/backup_db.py --db "$DB_PATH" --dir backups --retencion 7`; confirmar ruta literal y retención, porque el script puede eliminar copias antiguas dentro del directorio seleccionado.
- Para backfill de votaciones usar `scripts/backfill_votaciones.py --desde YYYY-MM-DD --hasta YYYY-MM-DD`, opcionalmente `--legislatura`, `--max-detalles`, `--solo-leyes` y `--presupuesto`. Requiere acceso oficial y escribe en BD.
- Para BOE, `scripts/enlazar_boe.py --desde YYYY-MM-DD` limita la búsqueda por fecha; `scripts/auditoria.py` informa cobertura. `scripts/importar_padron.py --dry-run` sirve para validar primero el conjunto local; quitar `--dry-run` sí persiste. Reconciliación/corrección requieren backup y revisión de argumentos.
- Para generar títulos: arrancar Ollama local y modelo configurado, comprobar que el endpoint es local, luego `scripts/generar_explicaciones.py --limite N --incluir normas votaciones --solo-pendientes --modelo gemma3:4b` según objetivo. El script hace copia verificada y adquiere lock. No ejecutar evaluación/generación si Ollama debe permanecer apagado.
- Evaluación `scripts/evaluar_explicaciones.py --modelo gemma3:4b --salida ruta.json` produce un artefacto de evaluación y puede invocar Ollama. Guardar la salida donde la opción señale y registrar versión/prompt/glosario.

### Copias, restauración y qué archivos no conservar indefinidamente

Las copias de migración/lote usan SQLite Backup API y verificación lógica; las copias normales usan `scripts/backup_db.py` y política de retención. La restauración debe hacerse con el bot detenido: elegir copia adecuada, comprobar `PRAGMA integrity_check`, `foreign_key_check`, `meta.schema_version` y recuentos/sumas lógicas; conservar primero la BD actual con nuevo nombre y copiar el candidato a la ruta configurada; reabrir solo después de comprobar el archivo. No restaurar copiando un `.db` mientras hay un proceso con WAL activo.

Hay copias fechadas en raíz y `backups/` (inventario local consultable con `find`); el nombre por sí solo no prueba validez. Los snapshots previos a migración, incluidos `*.v8-before-v9.bak` y `*.explanations.bak`, pueden ser redundantes **solo si** existe copia posterior verificada, cubre el mismo conjunto de datos y se ha probado su restaurabilidad. Las copias anteriores al cambio de esquema o al lote pueden ser útiles para rollback; no son prescindibles solo por antiguas. Los `transparencia.db-wal`/`-shm` son sidecars SQLite activos, no backups independientes; no borrarlos mientras haya conexiones. Los sidecars de archivos `.bak` tampoco deben eliminarse sin confirmar que la copia está cerrada y autónoma.

**Criterio para declarar prescindible (no se borra nada en esta tarea):** tener al menos una copia posterior verificable y restaurable de la misma base, conservar la copia correspondiente a cada estado/migración relevante durante el período de rollback, confirmar integridad y sumas lógicas, confirmar que no es el único respaldo de datos únicos, y revisar propietario/fecha antes de aplicar retención. Entre las candidatas más antiguas de raíz pueden existir copias intermedias redundantes; las copias identificadas como `.v8-before-v9` y `.explanations.bak` son hitos con valor de rollback explícito y no se deben descartar sin validar una alternativa. La retención automática de siete copias configurada no equivale a una auditoría histórica de las copias manuales.

### 403, Ollama apagado y BD corrupta

- **403/429/Akamai:** detener sondeos manuales repetidos. Leer estado persistido, respetar `robots.txt`, esperar el backoff de 1/3/6/24 h; revisar `/estado` y referencia del bloqueo. El modo navegador opera dentro de presupuestos/ventana y no debe usarse para evadir controles. No avanzar baseline ni emitir avisos desde ciclo bloqueado.
- **Ollama apagado:** bot de datos sigue disponible; las solicitudes persistidas pueden quedar pendientes, worker reintenta fallos transitorios con backoff y puede expirar solicitudes con aviso neutral. El usuario recibe respaldo cuando aplica; no cambiar el estado a `ok` manualmente. Para recuperación local, verificar servicio/modelo y dejar que el worker recupere pendientes.
- **BD corrupta o `integrity_check` distinto de `ok`:** detener bot y scripts escritores; no migrar ni hacer reparaciones destructivas sobre el único archivo. Copiar archivos para análisis, probar la copia más reciente conocida y verificarla; restaurar solo desde copia sana y preservar la original corrupta para diagnóstico. El checksum simple del `.db` no es suficiente si hay WAL.

## Guía para continuar el proyecto

- **Añadir pantalla:** definir función pura en `presentacion.py`, probar escape HTML/límites/golden; crear teclado en `teclados.py`; integrar lectura/edición en `bot.py`; reservar payload dentro de los 64 bytes; actualizar tabla/documentación y test de navegación.
- **Añadir callback:** declarar acción y regex/plantilla en `callbacks.py`; prueba de codificar/decodificar y longitud; registrar rama en `bot.callback_handler`; añadir botón y origen/retorno; documentar todos los argumentos y límites.
- **Añadir tipo de votación:** capturar fixture oficial; actualizar clasificador `categorias.tipo_votacion` y parser solo si la estructura fuente lo requiere; verificar decisión neutral, almacenamiento y representación; evitar inferir resultado no publicado.
- **Añadir fuente:** confirmar formato real en `sources/` o descarga autorizada, revisar robots/ritmo/User-Agent y caché; implementar acceso separado del parser; parser valida esquema, fecha e identidad; persistir con función/constraints existentes; tests de éxito, dato ausente, bloqueo y contenido inesperado.
- **Añadir migración:** incrementar versión en `database.py`, crear migrador idempotente y pruebas de BD anterior/vigente; preservar `leyes`/`suscriptores`; backup antes de cambiar esquema y verificar integridad, claves y sumas; actualizar diccionario ER.
- **Añadir control al verificador de títulos:** definir fallo diagnosticable con token concreto, incluirlo en `VerificacionTitulo`, asegurar un único reintento, respaldo ante rechazo y persistencia de `comprobaciones_fallidas`; cubrir falsos positivos/negativos con tests; decidir explícitamente si cambiar prompt/glosario versiona caché. Sin `VERIFICADOR_VERSION`, un control nuevo no invalidará automáticamente filas existentes.

## Glosario del dominio y del proyecto

| Término | Definición |
|---|---|
| Norma | Disposición o iniciativa legislativa que se presenta, tramita o publica; en esta app “norma” también agrupa iniciativas recuperadas del Congreso. |
| Votación | Decisión registrada por una sesión sobre un asunto; puede tener resultado agregado y, si está disponible y validado, detalle nominal. |
| Expediente | Identificador que el Congreso asigna al asunto durante su tramitación; no equivale al número de ley ni de boletín. |
| Voto nominal | Registro de sentido de voto de cada diputado individual. |
| Convalidación | Decisión del Congreso de mantener o derogar un real decreto-ley. |
| Voto telemático | Voto emitido a distancia mediante el sistema autorizado del Congreso; el proyecto lo marca solo con dato fuente o asiento `-1`. |
| BOE | Boletín Oficial del Estado, publicación oficial de normas y actos. |
| Sumario | Índice diario del BOE que enumera disposiciones publicadas; no es el texto completo de la disposición. |
| Matcher | Regla de comparación que determina si una referencia de título corresponde a una publicación candidata; aquí exige coincidencia estricta y candidato único. |
| WAL | Write-Ahead Log de SQLite; guarda temporalmente cambios confirmados que pueden no estar aún en el archivo principal. |
| Hash | Resumen SHA-256; en explicaciones identifica título normalizado, no certifica verdad ni versión del verificador. |
| Golden file | Archivo esperado de salida usado para detectar cambios no intencionales de pantalla. |
| CDP | Chrome DevTools Protocol; interfaz local de control del navegador Brave utilizado para acceso controlado. |
| Respaldo de explicación | Texto neutral determinista mostrado si no hay explicación aceptada o el título está fijado a fallback. |
| Rechazado | Generación persistida que no superó controles; se conserva diagnóstico, pero se muestra respaldo. |
| Telemático | Relativo a transmisión de datos a distancia; en esta app se refiere al modo oficial de emitir voto. |

## Discrepancias detectadas (sin corregir código ni documentos antiguos)

| Tema | Documentación/expectativa anterior | Realidad comprobada | Propuesta, no aplicada |
|---|---|---|---|
| Ritmo de Congreso | Regla permanente en `docs/ESTADO.md` menciona 1 s entre peticiones del mismo dominio. | `TransporteRequests` exige al menos 4 s; README también describe 4 s. | Alinear la regla permanente con la implementación o definir explícitamente excepción por dominio. |
| Responsable de acceso | `docs/ESTADO.md` (b) atribuye robots/rate limit al scraper. | El transporte, política, caché y estado están en `acceso_congreso.py`; scraper interpreta contenido. | Actualizar la sección arquitectónica del estado en una tarea separada. |
| Esquema vigente | `docs/ESTADO.md` conserva fotografía v9 y `scripts/verificar_integridad.py` verifica expectativas de v8. | BD inspeccionada es `schema_version=10`; migradores vigentes alcanzan v10. | Actualizar expectativas del script y tests, con backup/migración explícitos, no en esta fase documental. |
| Atomicidad de migración v7 | La migración se ejecuta desde el contexto de `migrar_db`. | `_migrar_v7` usa `connection.executescript()` sin `BEGIN` explícito en el script SQL; sqlite3 puede confirmar la transacción pendiente antes del script. | Revisar en una tarea de código si v7 debe envolver pasos DDL/DML en transacción explícita y probar fallo a mitad de migración; no se modificó aquí. |
| Variables contadas | Fase 1 contó 55 nombres del entorno; el inventario AST reporta 62 nombres. | 55 variables ambientales aparecen en `.env.example`; siete `RESUMEN_*` son constantes fijas, no configuración. | Mantener separada la tabla de constantes legacy; no añadirlas al `.env`. |
| Verificador de explicaciones | No hay `VERIFICADOR_VERSION`. | Caché versiona hash título, modelo, prompt y glosario; cambio exclusivo del verificador no marca registro obsoleto. | Considerar versionado explícito o huella de checks en futuro cambio de código, con política de invalidación y regeneración. |
| Retorno en callbacks | Descripción histórica presenta contexto en callback como general. | Origen de explicación usa `context.user_data`; el token de pantalla es estado en memoria por chat. | Precisar que navegación combina datos de callback y estado por chat. |
| Resumen BOE | Estudios previos plantearon integración futura. | Pipeline `boe_textos`/`resumenes_boe` está legado/desconectado y tablas locales vacías. | Decidir conservar o retirar en cambio separado, con retención/backup de tablas y cachés. |
| Historia de versiones | Prompt/glosario se citan como v5–v7/v1–v2. | Git contiene snapshot v7/glosario2 desde `667cf17`; no hay diff v6 ni JSON v1 completo accesible. | Registrar futuras versiones con commits y notas de cambio explícitas. |

## Dudas abiertas

- ¿Existió `explicacion-titulos-6` en una rama o entorno no presente en el historial accesible? No se debe inferir su contenido.
- ¿Cuáles eran exactamente los términos/definiciones de `glosario-titulos-1`? ESTADO documenta recuentos, no snapshot completo; por tanto, no es posible comparar v1/v2 entrada por entrada.
- ¿Se desea un `VERIFICADOR_VERSION` o un hash de checks/definiciones para invalidar cachés tras cambios? No se cambió código para decidirlo.
- ¿Qué retención humana se requiere para las copias manuales de migraciones y lotes? La retención automática no resuelve el archivo histórico.
- ¿Debe retirarse o reactivarse el pipeline legado de resúmenes de texto del BOE? El código y datos no se eliminaron.
- ¿Quién completará la evaluación humana pendiente de fidelidad, claridad, neutralidad y utilidad del modelo/glosario?
- La documentación histórica de migraciones v1–v6 no tiene funciones/migradores separados en código actual; el detalle exacto de cada paso previo solo puede afirmarse donde `docs/ESTADO.md` lo registra.
