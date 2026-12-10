# Pruebas manuales en móvil

Usa una cuenta de Telegram de prueba y un chat privado. Repite también las comprobaciones con el bot bloqueado y con notificaciones desactivadas.

## Arranque y comandos

| Acción | Comprobación |
|---|---|
| Abrir el bot | `/start` muestra el alcance y ofrece botones sin pantallas en blanco. |
| `/start` | Los botones Inicio, Leyes y decretos, Votaciones, Buscar, Avisos y Ayuda responden. |
| `/leyes` | Se muestra el menú de categorías y una lista paginada de cinco elementos. |
| `/votaciones` | Se muestran Recientes y Por fecha. |
| `/buscar` | Solicita texto libre y mantiene el teclado operativo. |
| `/buscar RDL 26/2026` | Aparecen coincidencias de norma; cada botón abre una ficha válida. |
| `/seguir RDL 26/2026` | Una coincidencia única activa el seguimiento; varias ofrecen selección. |
| `/avisos` | Permite activar y desactivar avisos globales, ver seguimientos y borrar datos. |
| `/ayuda` | Explica el uso y conserva botones de volver y fuentes. |
| `/glosario` | Las definiciones son neutrales y completas. |
| `/ultimas_leyes` | Actúa como atajo y conserva el menú actual. |
| `/ultimas_votaciones` | Actúa como atajo y muestra cobertura. |
| `/votacion 203/2` | Abre la votación pública por sesión/número. |
| `/ley 42/2026` | Resuelve la referencia y muestra fichas o estados vacíos. |
| `/diputado Abascal` | Muestra coincidencias o una ficha sin IDs internos. |
| `/historial 2026-10-02` | Muestra datos de esa fecha o un estado vacío. |
| `/suscribirse` | Confirma el alta global. |
| `/cancelar` | Confirma la baja global y no elimina seguimientos. |
| `/como_funciona` | Explica el trámite simplificado y distingue decretos-ley. |
| `/fuentes` | Lista Congreso y BOE con enlaces oficiales. |
| `/estado` autorizado | Muestra actualización, cobertura, pendientes, errores, BOE sin enlace, cifras de suscriptores y seguimientos y líneas de error. |
| `/estado` no autorizado | No responde ni revela datos. |

## Botones y pantallas

| Acción | Comprobación |
|---|---|
| Leyes: Todas | Render de tabla `<pre>`, paginación de cinco, sin IDs internos y sin desbordamiento. |
| Leyes: Leyes | El filtro devuelve solo la categoría correspondiente. |
| Leyes: Leyes orgánicas | El filtro y las fichas muestran referencias y enlaces BOE cuando existen. |
| Leyes: Decretos-ley | Se explica la convalidación sin lenguaje valorativo. |
| Ficha de norma | La fecha, fuente y enlace BOE son legibles; `Seguimiento` añade o elimina con un único botón. |
| Ficha completa | El título largo no excede el límite, se conserva el HTML y vuelve el menú anterior. |
| Votaciones recientes | Las filas usan cinco elementos por página y muestran resultado, recuentos y fecha. |
| Por fecha | El calendario abre meses con datos reales. |
| Mes del calendario | Solo aparecen días con datos guardados y botones accesibles. |
| Día del calendario | Abre la lista de votaciones del día con paginación. |
| Ficha de votación | Se muestran sesión y número públicos, totales y enlaces oficiales disponibles. |
| ¿Qué significa? | La explicación corresponde al tipo oficial de votación. |
| Vista por grupos | Las siglas y nombres son legibles; no aparecen errores ni comparaciones valorativas. |
| Grupo concreto | Los sentidos Sí, No, Abstención y No vota aparecen solo si tienen datos. |
| Página de sentido | Se muestran cinco nombres por página y navegación anterior/siguiente cuando corresponde. |
| Ficha de diputado | Se muestran los votos públicos disponibles y no IDs internos. |
| Inicio desde una ficha | Vuelve a la pantalla principal mediante el botón Inicio. |
| Callback caducado | Telegram responde sin pantalla rota y ofrece navegación en el mismo mensaje. |

## Avisos reales

1. Activar `/avisos` con la cuenta de prueba.
2. Seguir una norma vigente desde su ficha.
3. Ejecutar una actualización real o esperar el siguiente ciclo.
4. Confirmar que solo una novedad posterior a la línea base genera un único aviso.
5. Confirmar que el aviso contiene la norma, el hecho oficial y el enlace correspondiente.
6. Bloquear el bot desde la cuenta de prueba.
7. Ejecutar una actualización y comprobar que el envío fallido elimina suscripción, seguimientos y datos asociados del chat.
8. Confirmar que los demás suscriptores continúan recibiendo avisos.

## Bloqueo y operación

| Acción | Comprobación |
|---|---|
| Bloquear el bot | No quedan suscripciones ni seguimientos del chat tras el siguiente envío. |
| Rotación de log | La aplicación crea `LOG_FILE` y conserva `LOG_BACKUP_COUNT` rotaciones. |
| Token | Ninguna línea contiene el token ni una URL `api.telegram.org/bot<TOKEN>`. |
| Copia automática | Se crea una copia `.bak` bajo `BACKUP_DB_DIR`; se conservan como máximo `BACKUP_DB_RETENTION`. |
| Reinicio | Arrancar con SQLite existente no elimina leyes ni suscriptores y no repite la carga pesada inmediata. |
| Detención | Ctrl+C o señal de sistema termina el polling y registra el cierre limpio. |
| Error global | Ante una excepción Telegram recibe un mensaje amable y el log registra el fallo. |

## Riesgos pendientes y mejoras futuras

- Añadir datos del Senado.
- Cargar y comparar legislaturas anteriores de forma explícita.
- Mejorar la cobertura de sesiones cuyo Diario o ZIP no incluye detalle nominal.
- Ampliar el reconocimiento de resoluciones y otras referencias normativas sin generar enlaces ambiguos.
- Añadir despliegue 24/7 con supervisor, reinicio automático y monitorización externa.
- Añadir alertas operativas fuera de Telegram para fallos repetidos.
- Conservar métricas de latencia y cobertura por fuente.
