# CongresoTransparente

Softbot educativo de transparencia parlamentaria que recopila iniciativas legislativas aprobadas y votaciones del Pleno del Congreso de los Diputados y las consulta desde Telegram. Su diseño separa percepción (scraper), decisión (novedades) y acción (bot).

## Alcance del MVP

- Iniciativas legislativas aprobadas del conjunto JSON enlazado desde los datos abiertos del Congreso.
- Resultados de votaciones del Pleno mostrados por la página oficial del Congreso.
- Consulta opcional de sumarios del BOE para enlazar una publicación cuando hay una coincidencia clara.
- Consultas de últimas iniciativas y votaciones, y suscripciones a avisos neutrales.

No incluye diputados individuales, intervenciones, comisiones, Senado ni detalle individual de ZIP. La página de votaciones contiene una fecha seleccionada por respuesta; aunque su JavaScript muestra parámetros para navegar fechas y legislaturas, este MVP procesa la página por defecto y no recorre automáticamente el calendario.

El JSON de ejemplo no incluye expediente parlamentario ni URL BOE. El identificador de base de datos de esas iniciativas es una huella técnica que comienza por `json:` y no debe interpretarse como identificador oficial. El resultado de votación no se infiere de los títulos. En el HTML de votaciones se guardan expediente, recuentos, resultado comparativo, enlace de detalle y URL del ZIP.

Si las fuentes fallan, la base conserva los registros existentes. Si se inicia vacía, se incluyen tres registros claramente marcados como demostración. La primera carga completa establece una línea base y no notifica el histórico.

## Instalación y configuración

1. Instala Python 3.10 o posterior.
2. Crea un bot con [@BotFather](https://t.me/BotFather), usa `/newbot` y copia el token entregado.
3. Crea y activa un entorno virtual:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

4. Instala las dependencias:

   ```bash
   pip install -r requirements.txt
   ```

5. Copia `.env.example` a `.env` y configura `TELEGRAM_BOT_TOKEN`:

   ```bash
   cp .env.example .env
   ```

   Variables opcionales: `DB_PATH`, `UPDATE_INTERVAL_HOURS`, `REQUEST_TIMEOUT` y `LOG_LEVEL`.
6. Arranca el bot:

   ```bash
   python main.py
   ```

7. Ejecuta las pruebas:

   ```bash
   pytest
   ```

La aplicación inicia SQLite, realiza una actualización inicial y luego comienza el polling. La actualización periódica usa el intervalo configurado, por defecto seis horas. Para detenerla, usa Ctrl+C.

## Comandos de Telegram

- `/start`: objetivo, alcance y comandos disponibles.
- `/ultimas_leyes`: últimas iniciativas guardadas, con tipo de origen, fecha, fuente y enlace BOE si existe.
- `/ultimas_votaciones`: últimas votaciones con resultado comparativo, recuentos, detalle y ZIP oficial.
- `/suscribirse`: activa avisos; solo se guarda el `chat_id` necesario para gestionar la suscripción.
- `/cancelar`: elimina la suscripción.
- `/como_funciona`: explicación simplificada de la tramitación legislativa.
- `/fuentes`: fuentes oficiales, alcance informativo y neutralidad del bot.

El Congreso y el BOE son fuentes oficiales; se recomienda consultar sus condiciones de reutilización antes de redistribuir contenidos. Las respuestas enlazan la fuente correspondiente. Los textos consolidados del BOE son informativos: para efectos jurídicos prevalece la publicación oficial. El bot describe datos y no ofrece interpretación política.

## Fuentes y licencias

- [Datos abiertos del Congreso: iniciativas legislativas](https://www.congreso.es/es/opendata/iniciativas).
- [Votaciones del Congreso](https://www.congreso.es/opendata/votaciones).
- [API de datos abiertos del BOE](https://www.boe.es/datosabiertos/api/).
- [Condiciones de reutilización y aviso legal del Congreso](https://www.congreso.es/es/aviso-legal).
- [Aviso legal del BOE](https://www.boe.es/legislacion/aviso_legal.php).

Los fixtures bajo `sources/` y `tests/fixtures/` se usan como ejemplos para pruebas del parser. Este proyecto no sustituye a las publicaciones oficiales ni atribuye al material oficial una licencia distinta de la que indiquen sus titulares.

## Pruebas manuales

Con el bot activo, abre una conversación privada, pulsa **Start** y comprueba:

1. `/start`: muestra objetivo, alcance del Congreso y comandos.
2. `/ultimas_leyes`: muestra fuente, tipo disponible y última actualización; si la ficha es de demo, muestra la advertencia exacta `⚠️ DATOS DE DEMOSTRACIÓN, no son reales`.
3. `/ultimas_votaciones`: muestra Sí, No, Abstenciones, el resultado según comparación de Sí/No, enlace de detalle y ZIP; comprueba la etiqueta de demo si corresponde.
4. `/suscribirse`: confirma la suscripción e informa del almacenamiento del `chat_id`.
5. `/cancelar`: confirma la baja; repetirlo informa que ya no había suscripción.
6. `/como_funciona`: muestra los seis pasos, la advertencia de resumen simplificado y la nota de convalidación de reales decretos-leyes.
7. `/fuentes`: lista los enlaces oficiales, advierte sobre los textos consolidados del BOE y declara que el bot no interpreta políticamente.
8. Envía los comandos varias veces para verificar que el bot sigue respondiendo; espera una actualización de fuentes para comprobar que solo las novedades posteriores a la línea base generan avisos.

Para validar la etiqueta de demo de forma aislada, usa una base nueva sin conectividad a las fuentes y consulta los tres registros iniciales.
