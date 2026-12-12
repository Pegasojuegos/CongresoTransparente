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
| `/estado` autorizado con explicaciones | Muestra Ollama activo/no disponible, modelo, cola de fondo y solicitada, resultados `ok`/rechazados/error, latencia mediana, informes y solicitudes pendientes. |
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
| Ficha de norma: En palabras sencillas | Muestra explicación `ok` o respaldo; conserva el aviso experimental y «Informar de un error». |
| Ficha de votación: Explicación | Muestra explicación `ok` o respaldo; desde diputado/norma vuelve al origen correcto y conserva el aviso y el botón de informe. |
| Título con acusación fijada a respaldo | Muestra la descripción básica; no aparece «Solicitar explicación» ni se llama a Ollama. |
| Votación por punto sin iniciativa | Muestra el número del punto y el respaldo; no llama a Ollama ni ofrece solicitud. |
| «Solicitar explicación» | Pulsa una vez y confirma que la pantalla cambia a «Explicación solicitada»; repetir no duplica filas ni trabajo y solo muestra «Te avisaré aquí cuando esté lista». |
| Dos chats solicitan el mismo título | Se produce una generación compartida y ambos chats reciben un mensaje nuevo; su botón «Explicación» abre la ficha. |
| Cuota y pendientes | Supera los límites en el chat de prueba; las nuevas solicitudes se rechazan con una respuesta emergente y no se encolan. |
| Explicación solicitada | Recibe mensaje nuevo y neutral con botón solo cuando termina `ok`; el texto del aviso no incluye contenido del modelo. |
| Explicación rechazada o error definitivo | Recibe texto neutral sin botón; la ficha mantiene el respaldo. |
| Solicitud con Ollama apagado | Solicita con Ollama detenido; comprueba el reintento, reinicia el bot y confirma que sigue pendiente; pasado el plazo de caducidad llega un aviso neutral. |
| Ollama encendido | Arranca el servicio local, solicita una explicación y confirma que `ollama ps` muestra solo el modelo configurado y que se genera sin tráfico a fuentes externas. |
| Borrar datos | Con una solicitud pendiente, `/avisos` → Borrar mis datos; confirma el borrado y que el `chat_id` ya no aparece en solicitudes. |
| `Forbidden` al notificar | Bloquea el bot antes del aviso de resultado; la fila temporal y los demás datos del chat se eliminan. |
| Aviso de nueva votación | Solo muestra «ℹ️ Explicación» si existe explicación guardada `ok`; nunca ofrece solicitarla desde el aviso. |
| Solicitud desactivada | Con `EXPLICACION_ACTIVO=0`, solo se muestra respaldo y no aparecen botones de explicación/solicitud. |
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

## Recorrido completo desde la ficha de diputado

1. Abrir `/buscar`, escribir el nombre de un diputado y pulsar su ficha.
2. Comprobar cabecera: nombre, grupo, circunscripción y formación en una sola línea, fecha neutra solo si existe, legislatura XV y rango factual de votaciones.
3. Comprobar exactamente cinco filas por página, numeradas, con `fecha · tipo · titular — sentido`.
4. Pulsar cada fila; debe abrirse la misma ficha de votación que desde Votaciones, con título, resultado, recuentos, grupos, fuentes y significado.
5. Comprobar la línea `Voto de Apellidos, Nombre (Grupo): Sentido` y `Voto telemático` solo cuando proceda.
6. Pulsar `👥 Su grupo en esta votación`; entrar en la lista de diputados del grupo, ocho por página y dos botones por fila.
7. Pulsar otra ficha de diputado y usar `Volver a la lista del grupo`; debe volver a la misma página.
8. Volver a la votación y pulsar `Volver a la lista de <Apellido>`; debe conservar filtro y página exactos.
9. Pulsar `Otras votaciones de esta norma` si aparece y abrir una votación; volver debe llegar a la norma lógica.
10. Desde una votación de norma abierta por Ley/Norma, comprobar que `Volver a la norma` devuelve a la ficha de la norma.
> **Guía de pruebas manuales histórica.** Consulta [FUNCIONAMIENTO.md](FUNCIONAMIENTO.md) para la arquitectura y las pruebas automatizadas vigentes.
