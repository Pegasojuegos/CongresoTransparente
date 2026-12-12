> **Documento histórico/obsoleto como guía técnica actual.** Para el funcionamiento vigente, consulta [FUNCIONAMIENTO.md](FUNCIONAMIENTO.md).

# Auditoría de extracción nominal y modelo de datos

Comprobación local: 2026-12-10. No se modificaron el código del bot ni `transparencia.db`. SHA-256 de la base al inicio y al cierre: `252f8776f3f848aa0f27643fae975a1581428b5209de033481cf7b49212d78a0`.

## Alcance y límites de la comprobación

El material local incluye los 13 JSON nominales cacheados de las sesiones 130 y 195, un PDF de detalle de la sesión 195, un Diario de Sesiones de la 203 y una captura HTML de votaciones de esa sesión. No hay XML local. La petición a `https://www.congreso.es/robots.txt` devolvió HTTP 403; también dieron 403 las peticiones de prueba a la página del 02/10/2026, al calendario mensual, al XML/PDF de la sesión 130 y a los ZIP de las sesiones 130 y 195. Se respetó más de 1 s entre peticiones al dominio y se detuvieron las consultas; por ello no se afirma haber comprobado esos recursos en vivo ni se suplanta el acceso por otro cliente.

## A. Contenido de las fuentes

### A.1 JSON nominal real, sesión 130, votación 1

Archivo local: `data/cache/votaciones/VOT_20250910213532.json`. La raíz tiene tres miembros y las filas nominales tienen cuatro campos:

| Objeto | Campo | Ejemplo real |
|---|---|---|
| `informacion` | `sesion` | `130` |
|  | `numeroVotacion` | `1` |
|  | `fecha` | `10/9/2025` |
|  | `titulo` | `Proposiciones no de Ley.` |
|  | `textoExpediente` | `Proposición no de Ley del Grupo Parlamentario Popular en el Congreso, relativa a garantizar la igualdad…` |
|  | `tituloSubGrupo` | `Votación separada por puntos.` |
|  | `textoSubGrupo` | `Punto 1.` |
|  | `votacionesConjuntas` | `[]` |
| `totales` | `asentimiento` | `No` |
|  | `presentes` | `348` |
|  | `afavor` | `184` |
|  | `enContra` | `157` |
|  | `abstenciones` | `7` |
|  | `noVotan` | `2` |
| cada elemento de `votaciones` | `asiento` | `4604` |
|  | `diputado` | `Ruiz de Diego, Víctor Javier` |
|  | `grupo` | `GS` |
|  | `voto` | `No` |

No hay un campo de identificador estable de diputado en la raíz ni en sus filas. Los cuatro campos de fila aparecen en el conjunto local; no aparece un ID parlamentario.

### A.2 XML

No hay XML en `sources/`, `tests/fixtures/` ni en la caché inspeccionada, y la descarga de la fuente oficial dio 403. Por tanto, no es posible dar honestamente un inventario completo ni ejemplos de valores del XML real. El contrato que lee el parser actual —no una comprobación completa del archivo fuente— es:

| Sección reconocida por el parser | Elementos que lee |
|---|---|
| `Informacion` | `Sesion`, `NumeroVotacion`, `Fecha`, `Titulo`, `TextoExpediente` |
| `Totales` | `Presentes`, `AFavor`, `EnContra`, `Abstenciones`, `NoVotan` |
| `Votaciones/Votacion` | `Diputado`, `Grupo`, `Voto`, `Asiento` |

El parser XML construye el mismo modelo parcial usado por el parser JSON y no conserva eventuales elementos XML adicionales. Hay que recuperar un XML real antes de cerrar la comparación de todos sus campos.

### A.3 PDF nominal

El ejemplo local es `sources/detalleVotacion9-9-2026.pdf.pdf`, de la sesión 195/votación 1, 11 páginas y 105.502 bytes. La primera página incluye sesión, número de votación, fecha, título y resultado. La tabla de resultado tiene columnas `TOTAL`, `% SOBRE VOTO EMITIDO` y `% SOBRE COMPOSICIÓN (350)`, con filas `PRESENTES`, `SI`, `NO`, `ABSTENCIONES` y `NO VOTAN`. Después hay secciones `SÍ`, `NO`, `ABSTENCIONES` y `NO VOTAN`, con el grupo parlamentario como encabezado y filas de asiento y nombre. El voto telemático se marca expresamente como `TELEMÁTICO - nombre`; al final de grupos/secciones aparecen subtotales `Total`.

### A.4 Comparación nominal JSON/PDF

Se comparó la sesión 195/votación 1, para la que existen ambos archivos locales reales. Los dos contienen 350 nombres y el mismo sentido de voto para cada persona; los totales también coinciden: presentes 343, Sí 312, No 30, abstenciones 1 y no votan 7. No son registros idénticos campo a campo:

* El JSON usa siglas de grupo (`GP`, `GS`, `GVOX`, etc.); el PDF usa nombres oficiales completos. Hay nueve grupos con estas dos representaciones, no una diferencia de voto.
* El PDF marca a 15 personas como telemáticas; las 15 filas correspondientes del JSON tienen `asiento="-1"`. El parser JSON solo considera telemático el texto literal `"telematico"` y clasifica las 15 como no telemáticas. Es una discrepancia real y afecta al campo requerido aunque nombres, grupo y sentido coincidan.
* El orden de filas varía por secciones/grupos, sin diferencia en la correspondencia nombre-sentido.
* XML no disponible: no se pudo afirmar si coincide ni listar diferencias XML–JSON/PDF. Tampoco se pudieron descargar las tres versiones de una misma votación 130.

Personas con discrepancia de la marca telemática JSON/PDF: Adriana Maldonado López; Sergio Gutiérrez Prieto; Aina Vidal Sáez; Pablo Hispán Iglesias de Ussel; Mercedes Otero García; Modesto Pose Mesura; Juan Francisco Serrano Martínez; María de las Mercedes Cantalapiedra Álvarez; Miguel Ángel Paniagua Núñez; Cristina López Zamora; Rocío De Meer Méndez; Violante Tomás Olivares; Bella Verano Domínguez; Esther Peña Camarero; Carlos Simarro Vicens.

### A.5 Campo → persistencia actual → recomendación

| Campo | ¿Se guarda hoy? ¿Dónde? | ¿Debería guardarse? |
|---|---|---|
| Identificador de diputado | No hay ID de diputado en el JSON. `asiento` no se guarda; `votos_diputado.diputado_id` se busca por nombre y admite `NULL`. | Enlazar a un ID oficial solo si la fuente lo publica; conservar `asiento` como dato de procedencia, nunca tratar `-1` como identidad. Mantener alias/nombre fuente para auditoría. |
| Grupo | Sí, como texto en `votos_diputado.grupo` y `votos_grupo.grupo`; en nominales puede ser sigla y en la ficha oficial el grupo es nombre completo. | `grupo_id` de una tabla por legislatura, más sigla/nombre oficial y alias fuente. |
| Sentido | Sí, `votos_diputado.sentido`; agregados en `votos_grupo` y `votaciones`. | Sí; enum/check restringido a Sí, No, abstención y no vota. |
| Voto telemático | Sí como `telematico`, pero el JSON con `asiento=-1` se guarda mal como falso. | Sí, corregir la interpretación usando evidencia de cada formato y conservar el asiento original. |
| Presentes | Sí, `votaciones.presentes`; los detalles JSON/PDF tienen el total. | Sí, con fuente y validación frente a sentidos y no-votan. |
| No votan | Sí en `votaciones.no_votan`, `votos_grupo.no_votan` y nominales; puede ser `NULL` si el HTML no lo publica (203). | Sí, distinguir cero de desconocido y no inferirlo de un agregado no disponible. |
| Hora | No hay campo en el JSON observado ni en el esquema de `votaciones`. La hora del nombre ZIP no acredita la hora de cada voto. | Guardarla solo cuando la fuente la publique explícitamente, con zona y procedencia. |
| Título y subtítulos | `votaciones.titulo` se rellena desde HTML. JSON `tituloSubGrupo` y `textoSubGrupo` no forman parte del detalle persistido. | Conservar título fuente y subtítulos estructurados; guardar también los vínculos de votaciones conjuntas si la fuente los define. |
| Totales por grupo | Sí, en `votos_grupo`, reconstruidos desde las filas nominales; `grupo` es texto. | Sí, enlazados a `grupo_id`, conservar fuente y validar contra filas, totales del documento y HTML. |
| Fuente/hash/fecha de extracción | No hay campos específicos de procedencia para el archivo nominal. | `detalle_fuente`, hash criptográfico y `detalle_extraido_en`, además de URL/tipo y versión del parser. |

## B. Estado almacenado

### B.1 Las 13 votaciones con `detalle_estado='ok'`

En cada una hay 350 filas nominales. Las columnas de grupos y del documento coinciden exactamente con las filas por sentido; no se encontró descuadre. `No votan` completa las 350 filas, mientras que `presentes` suma Sí + No + abstenciones.

| Sesión/votación | Sí | No | Abst. | No votan | Filas nominales | Descuadre documento/grupos |
|---|---:|---:|---:|---:|---:|---:|
| 130/1 | 184 | 157 | 7 | 2 | 350 | 0 |
| 130/2 | 176 | 165 | 7 | 2 | 350 | 0 |
| 130/3 | 171 | 166 | 11 | 2 | 350 | 0 |
| 130/4 | 179 | 157 | 12 | 2 | 350 | 0 |
| 130/5 | 146 | 202 | 0 | 2 | 350 | 0 |
| 130/6 | 171 | 170 | 7 | 2 | 350 | 0 |
| 130/7 | 33 | 177 | 138 | 2 | 350 | 0 |
| 130/8 | 171 | 177 | 0 | 2 | 350 | 0 |
| 130/9 | 33 | 178 | 137 | 2 | 350 | 0 |
| 130/10 | 178 | 170 | 0 | 2 | 350 | 0 |
| 130/11 | 157 | 40 | 151 | 2 | 350 | 0 |
| 195/1 | 312 | 30 | 1 | 7 | 350 | 0 |
| 195/2 | 342 | 0 | 0 | 8 | 350 | 0 |

### B.2 Emparejamiento de diputados

Hay 4.550 filas nominales; 1.781 tienen `diputado_id` no nulo (**39,14 %**) y 2.769 son nulas (**60,86 %**). Son 220 nombres distintos sin enlace:

* **219 nombres (2.758 filas)** sí tienen coincidencia normalizada única en `diputados` con `estado='baja'`. La causa probable no es que falte el conjunto de bajas: se cargó después de guardar esas filas y `cargar_diputados()` no vuelve a enlazar los votos históricos. El guardado del detalle resuelve el ID solo en ese momento.
* **Cuesta Rodríguez, María del Socorro (11 filas)** no tiene coincidencia normalizada exacta en `diputados`; existe la variante `Cuesta Rodríguez, María`. Es una posible variante de grafía/nombre, pero no se debe fusionar sin validar identidad.

Lista completa de los 219 nombres que sí están en `diputados` como baja pero tienen `diputado_id=NULL` en los votos:

<details>
<summary>219 nombres sin enlace por baja histórica (2.758 filas nominales)</summary>

Abades Martínez, Cristina; Aceves Galindo, José Luis; Adrio Taracido, María; Agirretxea Urresti, Joseba Andoni; Aguirre Gil de Biedma, Rocío; Agüera Gago, Cristina; Alcaraz Martos, Francisco José; Alfonso Silvestre, Alma; Almirón Ruiz, Oriol; Almodóvar Sánchez, Emilia; Alonso Cantorné, Fèlix; Alía Aguado, María Pilar; Andrés Añón, Carmen; Antuñano Colina, Pablo; Argota Castro, Trinidad Carmen; Armario González, Blanca; Asarta Cuevas, Alberto; Aznar Teruel, Evarist; Azorín Salar, Lázaro; Badia Casas, Eloi; Barrio Baroja, Carmelo; Bayón Rolo, Juan Andrés; Beamonte Mesa, Luis María; Belda Pérez-Pedrero, Enrique; Belmonte Gómez, Rafael Benigno; Blanco Arrúe, Gabriel; Boada Danés, Júlia; Bolaños García, Félix; Bondía Pinós, María Elena; Borrego Cortés, Isabel María; Cacho Isla, Iván; Calvo Gómez, Pilar; Camino Miñana, Víctor; Campos Asensi, Jorge; Canelo Matito, Andrea; Cantalapiedra Álvarez, María de las Mercedes; Carballedo Berlanga, María Eugenia; Catalán Higueras, Alberto; Cavacasillas Rodríguez, Antonio; Celaya Brey, Javier; Cercas Mena, Blanca; Cervera Pinart, Josep Maria; Clemente Muñoz, Raquel; Cobo Carmona, Ana; Cobo Pérez, Noelia; Cofiño Fernández, Rafael; Conde Bajén, Agustín; Conesa Coma, Ignasi; Cortés Carballo, Mario; Cruz Santana, Gabriel; Cuesta Rodríguez, María; Cuevas Larrosa, Raúl; De Luna Tobarra, Llanos; De la Rosa Baena, Olvido; Del Valle Rodríguez, Emilio Jesús; Delgado Arce, Celso Luis; Delgado-Taramona Hernández, Jimena; Díaz Marín, Raúl; Díaz Pérez, Yolanda; Estrems Fayos, Etna; Fernández Hernández, Pedro; Fernández Ríos, Tomás; Flores Juberías, Carlos; Folch Blanc, Javier José; Franco González, Silvia; Fullaondo la Cruz, Marije; Gallardo Barrena, Pedro Ignacio; García Adanero, Carlos; García Chavarría, María Montserrat; García Félix, Manuel; García Gomis, David; García Gurrutxaga, María Luisa; Garre Murcia, Cristóbal; Garrido Valenzuela, Irene; Gavin i Valls, Isidre; Gil Santiago, Carlos; González Gracia, Juan Antonio; González Herdaro, Ana; González López, Nahuel; González-Robatto Perote, Jacobo; Gracia Blanco, Marta; Granollers Cunillera, Inés; Gutiérrez Santiago, Víctor; Gómez Piña, Luis Antonio; Herrero Bono, José Alberto; Hoces Íñiguez, Ignacio; Iniesta Egido, Isabel; Iñarritu García, Jon; Jerez Antequera, Juan Carlos; Jiménez Linuesa, Beatriz; Jódar Pérez, Irene; Lago Peñas, Manuel; Lima García, Laura María; Llamazares Domingo, Esther; Lorente Anaya, Macarena; Lorenzo Cazorla, Juan Antonio; Losada Fernández, José; López Tagliafico, Candela; López Zamora, Cristina; Macías Gata, Alfonso Carlos; Madrenas i Mir, Marta; Madrid Olmo, Bartolomé; Marcos Ortega, Milagros; Mariscal Zabala, Manuel; Marqués Atés, Amador; Martín Blanco, Nacho; Martín García, Pedro Samuel; Martín Martínez, Andreu; Martín Rodríguez, Margarita; Martínez Gómez, Antonio; Martínez Labella, Ana; Marín Aparicio, Inmaculada; Mayoral Pérez, Jesús; Mayoral de Lamo, Alberto; Mejías Sánchez, Carina; Melgarejo Moreno, Joaquín; Mercadal Baquero, Pepe; Merino Martínez, Javier; Mesquida Mayans, Joan; Micó Micó, Àgueda; Molina León, Ainhoa; Montero Cuadrado, María Jesús; Moraleja Gómez, Tristana María; Morales Álvarez, Álvaro; Moreno Borrás, Cristina; Moreno Fernández, Mª Isabel; Moro Almaraz, María Jesús; Nacarino-Brabo Jiménez, Aurora; Navarro López, Pedro; Noriega Gómez, Javier; Ogou i Corbi, Viviane; Ortega Smith-Molina, Francisco Javier; Otero Gabirondo, Mikel; Otero García, Mercedes; Pachón Martín, Brígida; Pagès i Massó, Josep; Palencia Rubio, Héctor; Paniagua Núñez, Miguel Ángel; Parra Aparicio, Julia; Parra Gallego, Agustín; Paré Aregall, Josep; Pascual Rocamora, Sandra; Pedreño Molina, Juan Luis; Plaza García, Inés; Poblador Pacheco, María Araceli; Pose Mesura, Modesto; Pozueta Fernández, Isabel; Prieto Serrano, María Isabel; Pueyo Sanz, Jorge; Pérez Ortiz, Isabel María; Pérez Osma, Daniel; Pérez Recuerda, Isabel Gema; Quintana Carballo, Rosa; Quintanilla Navarro, Miguel Ángel; Quintero Hernández, Jonay; Rallo Lombarte, Artemi; Ramajo Prada, Óscar; Ramírez Martín, María Lourdes; Ramírez del Río, José; Recas Martín, Alda; Redondo Cárdenas, Gonzalo; Renteria Lasanta, Nerea; Requena Ruiz, Juan Diego; Rey de las Heras, Luis Alfonso; Reynal Reillo, Esperanza; Rivera Arias, Engracia; Rives Arcayna, Caridad; Robles López, Joaquín; Rodríguez Almeida, Andrés Alberto; Rodríguez Herrer, María Elvira; Rodríguez Palacios, Javier; Rodríguez Serra, Santi; Rodríguez Suárez, Esther; Rojas Manrique, Juan Antonio; Rojo Blas, Alberto; Romaní Cantera, José Ignacio; Rueda Perelló, Patricia; Ruiz Solás, María de la Cabeza; Ruiz de Diego, Víctor Javier; Sagastizabal Unzetabarrenetxea, Idoia; Sainz Martín, María; Salvador i Duch, Jordi; Sancho Íñiguez, Herminio Rufino; Santana Aguilera, Ada; Santana Perera, Noemí; Santos Maraver, Agustín; Sanz Martínez, Luisa; Sarrià Morell, Vicent Manuel; Sastre Uyá, Miguel Ángel; Senderos Oraá, Daniel; Serrada Pariente, David; Sierra Caballero, Francisco; Simarro Vicens, Carlos; Soldevilla Novials, Alba; Sáez Alonso-Muñumer, Pablo; Sáez Cruz, Emilio; Sánchez Díaz, María Carmen; Sánchez Ojeda, Carlos Alberto; Sánchez Pérez, César; Sánchez Pérez-Castejón, Pedro; Sánchez Serna, Javier; Taboadela Álvarez, Obdulia; Tarno Blanco, Ricardo; Tomás Olivares, Violante; Torres Tejada, María; Trenzano Rubio, Marta; Uriarte Bengoechea, Edurne; Valido García, Cristina; Vallugera Balañà, Pilar; Vedrina Conesa, María Elisa; Velarde Gómez, Martina; Velasco Retamosa, José Manuel; Verano Domínguez, Bella; Verdejo Vicente, Ferran; Vergara Román, Laura; Vázquez Jiménez, María del Mar; Ábalos Meco, José Luis; Álvarez González, Alicia; Álvaro Vidal, Francesc-Marc.

</details>

El conjunto de datos activos y el de bajas sí están contemplados por `obtener_diputados_oficiales()` y se cargan desde `main.py`; la BD contiene 137 filas activas y 275 de baja. `sources/diputados.json` por sí solo contiene 137 activos y no incluye campo ID. La falta de enlace descrita arriba es principalmente falta de reconciliación retroactiva, no falta global del dataset de bajas.

### B.3 ID en JSON

El JSON de sesión 130 usa `asiento="4604"` para Ruiz de Diego, Víctor Javier; otras filas usan `asiento="-1"`. En sesión 195, las 15 filas telemáticas tienen `asiento="-1"` y el PDF identifica esas mismas filas con la marca textual telemática. Ese campo representa asiento o un sentinel, no un ID de `sources/diputados.json`; dicho JSON contiene `NOMBRE`, `CIRCUNSCRIPCION`, `FORMACIONELECTORAL`, fechas y grupo, pero ningún `ID`. El nombre normalizado es la única clave observada para enlazar, con el riesgo de homónimos y variantes.

## C. Sesiones sin detalle nominal estructurado

### C.1 Sesión 203, 02/10/2026

La repetición de la petición de la página por fecha quedó bloqueada por HTTP 403. La captura local `sources/votaciones.html` y las dos filas guardadas en BD muestran que las votaciones 203/1 y 203/2 no tienen enlace JSON, XML ni PDF nominal; ambas enlazan al Diario con anclas `#page=56` y `#page=63`, respectivamente, y al ZIP.

El PDF local `data/cache/votaciones/DSCD-15-PL-210.PDF` demuestra que el Diario **sí contiene voto nominal**, no solo el agregado:

* Página impresa 56: identifica el RDL 26/2026 y anuncia votación pública por llamamiento; al final comienza la lista de quienes dijeron «sí». Páginas 57–59 continúan los nombres.
* Página impresa 60: abre la lista de quienes dijeron «no»; continúa hasta la 63. En la página 63 se nombran además quienes votaron «no» telemáticamente y los miembros de la Mesa, y se publica el resultado agregado 172–178.
* Páginas 63–70: comienzan el llamamiento del RDL 27/2026 y sus listas nominales por sentido; la página 70 publica el resultado 166–184.

Por tanto, el Diario de Sesiones es una fuente nominal oficial legible para ambas votaciones, aunque no sea el JSON/XML/PDF individual de detalle ni esté parseado por el bot. El ZIP de la sesión 203 ya inspeccionado en la auditoría inicial contenía dos PNG de gráficos agregados, sin listas nominales.

### C.2 ZIP de sesiones 130 y 195

No existen esos ZIP en la caché local. Las dos descargas solicitadas devolvieron HTTP 403; no se puede certificar aquí si incluyen detalle nominal, gráficos u otros contenidos. No se extrapola el contenido del ZIP de la sesión 203. El PDF nominal individual de la sesión 195 sí está disponible localmente, pero no es el ZIP.

## D. Calendario y volumen

### D.1 CSV calendario XV

Se creó `data/exploracion/calendario_XV.csv`, una fila por día desde 2023-08-17 hasta 2026-12-10 (1.212 filas de datos). Incluye `estado_consulta` para distinguir ceros verificados de días sin evidencia. La primera fecha se usa como inicio solicitado de la legislatura, **no** como fecha confirmada de la primera votación. Datos conocidos:

| Fecha | Sesión | Votaciones | JSON/XML/PDF detalle | Solo Diario | Procedencia |
|---|---:|---:|---:|---:|---|
| 2025-09-10 | 130 | 11 | 11/11/11 | 0 | BD/caché local |
| 2026-09-09 | 195 | 2 | 2/2/2 | 0 | BD/caché local |
| 2026-10-02 | 203 | 2 | 0/0/0 | 2 | BD, captura y backfill previo |
| 2026-10-03–2026-12-09 | — | 0/día | 0/día | 0/día | Backfill documentado el 2026-12-09 |

Las fechas sin consulta/evidencia local tienen los campos de recuento vacíos, no cero, y `estado_consulta=no_verificado`. En el HTML local del 02/10/2026 el calendario marca ese día como `pleno actividad`; solo es evidencia de esa captura. No se pudo recorrer el calendario oficial completo, ni confirmar cuál fue la primera fecha con votaciones de la XV legislatura.

### D.2 Estimación de volumen y crecimiento

La muestra pedida de 20 JSON y 20 PDF de fechas distintas no se pudo construir por el 403. La evidencia disponible es 13 JSON en caché, de solo dos fechas (media **32.837 bytes**, mínimo 32.219 y máximo 34.283; total 426.885 bytes), y un único PDF nominal local de 105.502 bytes. No son 20 fechas independientes y el PDF no basta para una media robusta.

Como orden de magnitud condicionado a esa muestra: para `N` votaciones nominales, JSON sería aproximadamente `32,8 KB × N`; un PDF nominal, usando el único ejemplar, `105,5 KB × N`. Una petición de detalle por voto a 1 petición/s requiere como mínimo `N` segundos, más latencia; si se prueban JSON, XML y PDF secuencialmente antes de encontrar fuente válida, el límite alto es `3N` segundos. Como ejemplo de escala, 1.000 votos serían ~32,8 MB de JSON o ~105,5 MB de PDF, y 17–50 minutos solo de espera a 1 petición/s. El total histórico `N` no se ha podido determinar; las 15 votaciones guardadas son únicamente el mínimo conocido.

Hay 350 filas nominales por cada detalle validado. `votos_diputado` ocupa aproximadamente 208.896 bytes en páginas de tabla y 57.344 bytes en su índice, ~58,5 bytes por fila, o ~20,5 KB por votación a ese promedio. La BD completa ocupa 970.752 bytes. Conviene conservar los archivos crudos en caché después de un parseo validado: su volumen de muestra es pequeño, permiten revalidar y reproducir los datos y sustentan los hashes/procedencia. Aplicar retención/limpieza controlada, no borrado inmediato ni versionado en Git.

### D.3 Calendario oficial de sesiones plenarias

El enlace oficial está identificado en `sources/votaciones.html` como `https://www.congreso.es/calendario-de-sesiones-plenarias`, pero la consulta en vivo al dominio no fue posible (HTTP 403). La evidencia previa de `docs/ESTADO.md` documenta una consulta diaria del 02/10 al 09/12/2026 con un único día con votaciones: el 02/10. Eso hace plausible un parón real en esa ventana, pero no verifica la agenda oficial ni permite concluir si la ausencia tras el 02/10 es normal. No se debe presentar la falta de datos posteriores como confirmada ni como fallo de carga sin una nueva consulta permitida.

## E. Modelo relacional

### E.1 Esquema vigente observado

```text
meta(clave PK, valor)                     schema_version=6
leyes(id PK, expediente UNIQUE, ...)
suscriptores(chat_id PK, ...)
seguimientos(chat_id, norma_id, UNIQUE(chat_id,norma_id))
avisos_enviados(chat_id, evento_clave, UNIQUE(chat_id,evento_clave))
diputados(id PK, legislatura, nombre, nombre_normalizado, ...,
          UNIQUE(legislatura,nombre_normalizado))
votaciones(id PK, UNIQUE(legislatura,sesion,numero_votacion), ...)
  ├── votos_grupo(votacion_id FK ON DELETE CASCADE, grupo TEXT, ...,
  │               PK(votacion_id,grupo))
  └── votos_diputado(votacion_id FK ON DELETE CASCADE,
                     diputado_id FK nullable → diputados.id,
                     diputado_nombre, grupo TEXT, sentido, telematico,
                     PK(votacion_id,diputado_nombre,sentido))
```

No hay tabla `sesiones`, tabla `grupos` ni relación formal entre `leyes` y `votaciones`. `seguimientos.norma_id` tampoco declara FK a `leyes`. Las conexiones de `database.py` no ejecutan `PRAGMA foreign_keys=ON`; en la conexión inspeccionada `PRAGMA foreign_keys` vale 0, así que las FK declaradas no se hacen cumplir normalmente.

Navegación directa actual y límites:

| Recorrido deseado | Estado actual |
|---|---|
| Diputado → sus votaciones → ficha | Posible solo para filas con `diputado_id`; hoy cubre 39,14 %. Las nulas dejan fuera las bajas históricas aunque haya identidad normalizada en `diputados`. |
| Votación → grupo → diputados → ficha | Se puede filtrar por texto dentro de una votación, pero no hay `grupo_id`; las siglas del voto y los nombres oficiales del padrón no son claves comunes estables. |
| Norma → votaciones → grupos | No existe junction `votacion_norma`; las coincidencias por `referencia`/texto son consultas heurísticas y no garantizan una relación exacta. |
| Votación → otras votaciones de la misma norma | Solo aproximable por `referencia`, que puede estar vacía o ser compartida por votaciones de trámite distintas. |
| Votaciones de una misma sesión | Sí se filtran directamente por `legislatura` y `sesion`; falta una ficha/entidad de sesión con fecha y enlaces compartidos. |

### E.2 Iniciativas abiertas y enlace por expediente

`sources/iniciativas.html` ofrece, cada una en CSV/JSON/XML: iniciativas legislativas aprobadas, proyectos de ley, propuestas de reforma de estatuto de autonomía y proposiciones de ley. La descarga local de iniciativas aprobadas tiene `NUMERO_LEY`, `NUMERO_BOLETIN`, `FECHA_LEY`, `FECHA_BOLETIN`, `TIPO`, `TITULO_LEY` y `PDF`; no tiene expediente parlamentario. En la página no aparecen conjuntos abiertos equivalentes para PNL o mociones.

Los conjuntos de proyectos y proposiciones de ley podrían ayudar a enlazar enmiendas a la totalidad si publican el mismo número de expediente que el HTML de votaciones (`Núm. expte.`), pero sus campos concretos no se pudieron descargar y verificar. Para PNL y mociones no hay en esa página un dataset de iniciativa correspondiente; su enlace por expediente requeriría otra fuente oficial estructurada o persistir la ficha/iniciativa del expediente. La tabla actual `leyes.expediente` usa claves `json:<sha256>`, no el número de expediente parlamentario. Se evalúa como oportunidad; no se implementa ni se da por hecho el cruce.

### E.3 Esquema objetivo y migración propuesta a versión 7

1. **`sesiones`**: `id PK`, `legislatura`, `numero`, `fecha`, `diario_url`, `zip_url`; `UNIQUE(legislatura,numero)`. `votaciones.sesion_id NOT NULL FK`.
2. **`grupos`**: `id PK`, `legislatura`, `sigla`, `nombre_oficial`, nombres/alias de fuente y vigencia; `UNIQUE(legislatura,sigla)`. `votos_grupo.grupo_id` y `votos_diputado.grupo_id` con FK, conservando el texto original para trazabilidad.
3. **`diputados`**: mantener perfil y fechas; añadir `origen` (`opendata`/`votacion`) y, si aparece, ID oficial externo. Resolver por alias normalizado con vigencia. Para persona no emparejada, crear perfil provisional `origen='votacion'` con nombre fuente y estado de revisión; no hacer fuzzy merge ni inventar un ID oficial. En v7 `votos_diputado.diputado_id NOT NULL` apunta a un perfil oficial o provisional.
4. **`votaciones`**: mantener clave pública única, reemplazar duplicación de sesión por `sesion_id`; conservar totales, título/tipo y añadir `detalle_fuente`, `detalle_hash`, `detalle_extraido_en`.
5. **`votos_diputado`**: `votacion_id`, `diputado_id NOT NULL`, `grupo_id`, `sentido CHECK`, `telematico`, `asiento_fuente`; clave única por votación y diputado (o clave de fila fuente si la fuente permite duplicados legítimos).
6. **`votos_grupo`**: `PRIMARY KEY(votacion_id,grupo_id)` y FK a voto/grupo; validar que agregados coincidan con nominales y totales fuente.
7. **`votacion_norma`**: `votacion_id FK`, `norma_id FK → leyes.id`, `rol` (p. ej. convalidación, tramitación, enmienda, debate), `PRIMARY KEY(votacion_id,norma_id,rol)`. No rellenar automáticamente relaciones ambiguas.
8. Índices: `(legislatura,numero)` en sesiones; `(legislatura,sigla)` en grupos; `(sesion_id,numero_votacion)` y `fecha` en votaciones; `(diputado_id,votacion_id)`, `(votacion_id,grupo_id,sentido)`, `(norma_id,votacion_id)` en junctions; índice sobre `leyes.referencia`.
9. **Plan v7**: copia SQLite fechada y comprobada; activar `PRAGMA foreign_keys=ON` en cada conexión; crear tablas nuevas dentro de transacción; poblar sesiones/grupos y mapear alias; marcar diputados existentes como `opendata`; reconciliar por coincidencia normalizada única y crear perfiles `votacion` para casos no resueltos; copiar votos y relaciones de normas de alta confianza; verificar conteos, sumas por sentido/grupo, `PRAGMA foreign_key_check` e `integrity_check`; escribir `meta.schema_version=7` solo al final. Conservar `leyes`, `suscriptores` y compatibilidad temporal (vistas/columnas) hasta adaptar consultas.

### E.4 Riesgos y decisiones pendientes

* HTTP 403 impidió el inventario real XML, la descarga de los dos ZIP, el calendario completo y una muestra de 20 fechas; el CSV distingue explícitamente lo desconocido.
* `asiento=-1` invalida la clasificación telemática actual en JSON/XML.
* 2.769 enlaces nulos limitan la ficha/historial de diputados; 2.758 parecen reconciliables con bajas existentes, pero necesitan migración/backfill auditado. La variante de Cuesta requiere revisión humana.
* Grupo por texto y norma por referencia no garantizan integridad; el expediente abierto no está disponible en los datasets locales actuales.
* El Diario 203 sí contiene listas por sentido; extraerlas exige parser específico y validación nominal/agregada. Aún no se ha aprobado esa fuente como alternativa de extracción automática.
* Debe aprobarse el esquema v7, la creación de perfiles provisionales, la regla telemática `asiento=-1` y el uso del Diario para detalle nominal.
