# Evaluación humana de explicaciones de títulos

- Fecha: 2026-12-11T22:41+00:00
- Modelo local: `gemma3:4b`; prompt `explicacion-titulos-7`; glosario `glosario-titulos-2`.
- Comparación: mismo título y prompt con las definiciones revisadas aplicables, y sin definiciones.
- No se escribieron resultados en la caché de producción ni se consultaron fuentes de red.
- La rúbrica queda intencionalmente en blanco; la verificación automática no mide fidelidad ni utilidad semántica.
- Nota de versión: los controles de este informe son los registrados el 2026-12-11. El 2026-12-12 se corrigió `solo_fuentes` para ignorar capitalización al inicio de frase incluso tras una aclaración parentética; `JSON` se clasifica como fuga de metalinguaje. Los resultados actuales de producción están en `docs/ESTADO.md`.

## Aceptación automática por tipo

| Tipo | Con glosario: ok / rechazado / error / respaldo | Sin glosario: ok / rechazado / error / respaldo |
|---|---:|---:|
| PNL | 1 / 0 / 0 / 2 | 1 / 0 / 0 / 2 |
| decreto-ley | 7 / 15 / 0 / 0 | 15 / 7 / 0 / 0 |
| dictamen | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| enmienda | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| ley | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| ley orgánica | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| moción | 0 / 1 / 0 / 0 | 0 / 1 / 0 / 0 |

## Resultados por título

| # | Tipo | Selección | Título | Con glosario | Sin glosario |
|---:|---|---|---|---|---|
| 1 | decreto-ley | no usado al ajustar prompt | Real Decreto-ley 40/2026, de 20 de noviembre, de medidas urgentes para el impulso de la competitividad y la soberanía tecnológica en el ámbito científico e investigador. | rechazado | ok |
| 2 | ley | no usado al ajustar prompt | Ley 1/2026, de 8 de abril, integral de impulso de la economía social. | ok | ok |
| 3 | ley orgánica | no usado al ajustar prompt | Ley Orgánica 4/2026, de 13 de octubre, por la que se modifica el artículo ochenta de la Ley Orgánica 1/1979, de 26 de septiembre, General Penitenciaria para reconocer, a efectos legales, el carácter de agentes de la autoridad a los funcionarios de la Administración Penitenciaria. | ok | ok |
| 4 | enmienda | votación | Votación de la enmienda a la totalidad de devolución al Proyecto de Ley Orgánica para la protección de las personas menores de edad en los entornos digitales, presentada por el Grupo Parlamentario VOX. | ok | ok |
| 5 | moción | rechazado con prompt 5; votación | Moción consecuencia de interpelación urgente del Grupo Parlamentario Popular en el Congreso, sobre las múltiples tramas corruptas que actuaban en el Gobierno y, especialmente, en el Ministerio de Hacienda. | rechazado | rechazado |
| 6 | PNL | no usado al ajustar prompt; votación | Proposición no de Ley del Grupo Parlamentario Popular en el Congreso, relativa a garantizar la igualdad de los españoles para afrontar el inicio del curso escolar 2025/2026. | ok | ok |
| 7 | dictamen | votación | Dictamen de la Comisión Mixta para las Relaciones con el Tribunal de Cuentas en relación con la Declaración sobre la Cuenta General del Estado del ejercicio 2023, así como la Resolución adoptada por la Comisión. | ok | ok |
| 8 | decreto-ley | no usado al ajustar prompt; rechazado con prompt 5; largo (724 caracteres) | Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 39/2026, de 17 de noviembre, por el que se modifican el texto refundido de la Ley del Estatuto de los Trabajadores, aprobado por el Real Decreto Legislativo 2/2015, de 23 de octubre; el Real Decreto 902/2020, de 13 de octubre, de igualdad retributiva entre mujeres y hombres; la Ley 3/2023, de 28 de febrero, de Empleo; y el Real Decreto 723/2026, de 9 de septiembre, por el que se transpone la Directiva (UE) 2019/1152 del Parlamento Europeo y del Consejo, de 20 de junio de 2019, relativa a unas condiciones laborales transparentes y previsibles en la Unión Europea. | ok | ok |
| 9 | decreto-ley | no usado al ajustar prompt; rechazado con prompt 5; largo (558 caracteres) | Resolución de 23 de septiembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 23/2026, de 8 de septiembre, por el que se adoptan medidas fiscales y financieras urgentes que contribuyan a la reconstrucción económica y social de la isla de La Palma, así como medidas tendentes a promover la ejecución de inversiones por parte de las comunidades autónomas que han registrado superávits presupuestarios y excesos de financiación pendientes de aplicar de ejercicios anteriores a 2026. | ok | ok |
| 10 | decreto-ley | no usado al ajustar prompt; rechazado con prompt 5 | Real Decreto-ley 11/2026, de 12 de mayo, por el que se modifica la aportación de los usuarios y sus beneficiarios en la prestación farmacéutica ambulatoria. | rechazado | rechazado |
| 11 | decreto-ley | no usado al ajustar prompt; rechazado con prompt 5 | Corrección de errores del Real Decreto-ley 6/2026, de 3 de marzo, por el que se modifica la Ley 20/2022, de 19 de octubre, de Memoria Democrática, sobre reconocimiento a favor de personas fallecidas o con lesiones incapacitantes por su actividad en defensa y reivindicación de la Democracia. | rechazado | rechazado |
| 12 | decreto-ley | no usado al ajustar prompt; rechazado con prompt 5 | Resolución de 26 de marzo de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 6/2026, de 3 de marzo, por el que se modifica la Ley 20/2022, de 19 de octubre, de Memoria Democrática, sobre reconocimiento a favor de personas fallecidas o con lesiones incapacitantes por su actividad en defensa y reivindicación de la Democracia. | rechazado | rechazado |
| 13 | decreto-ley | no usado al ajustar prompt; largo (433 caracteres) | Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 38/2026, de 17 de noviembre, por el que se adoptan medidas relativas a los recursos de los sistemas de financiación territorial y medidas fiscales urgentes para evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas. | rechazado | ok |
| 14 | decreto-ley | no usado al ajustar prompt; largo (585 caracteres) | Real Decreto-ley 39/2026, de 17 de noviembre, por el que se modifican el texto refundido de la Ley del Estatuto de los Trabajadores, aprobado por el Real Decreto Legislativo 2/2015, de 23 de octubre; el Real Decreto 902/2020, de 13 de octubre, de igualdad retributiva entre mujeres y hombres; la Ley 3/2023, de 28 de febrero, de Empleo; y el Real Decreto 723/2026, de 9 de septiembre, por el que se transpone la Directiva (UE) 2019/1152 del Parlamento Europeo y del Consejo, de 20 de junio de 2019, relativa a unas condiciones laborales transparentes y previsibles en la Unión Europea. | rechazado | ok |
| 15 | decreto-ley | no usado al ajustar prompt; largo (431 caracteres) | Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 33/2026, de 10 de noviembre, por el que se adoptan medidas urgentes en respuesta a los daños causados por las inundaciones y otros sucesos acaecidos entre los días 17 y 19 de octubre de 2026, como consecuencia de la Depresión Aislada en Niveles Altos (DANA), denominada Adam. | rechazado | ok |
| 16 | decreto-ley | no usado al ajustar prompt; largo (450 caracteres) | Resolución de 16 de octubre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 24/2026, de 29 de septiembre, por el que se establecen medidas relacionadas con el plan de respuesta inmediata, reconstrucción y relanzamiento frente a los daños causados por la Depresión Aislada en Niveles Altos (DANA) en diferentes municipios entre el 28 de octubre y el 4 de noviembre de 2024. | rechazado | rechazado |
| 17 | decreto-ley | no usado al ajustar prompt; largo (418 caracteres) | Real Decreto-ley 23/2026, de 8 de septiembre, por el que se adoptan medidas fiscales y financieras urgentes que contribuyan a la reconstrucción económica y social de la isla de La Palma, así como medidas tendentes a promover la ejecución de inversiones por parte de las comunidades autónomas que han registrado superávits presupuestarios y excesos de financiación pendientes de aplicar de ejercicios anteriores a 2026. | rechazado | rechazado |
| 18 | PNL | no usado al ajustar prompt; votación | III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 1. | respaldo | respaldo |
| 19 | PNL | no usado al ajustar prompt; votación | III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 5. | respaldo | respaldo |
| 20 | decreto-ley | no usado al ajustar prompt | Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 40/2026, de 20 de noviembre, de medidas urgentes para el impulso de la competitividad y la soberanía tecnológica en el ámbito científico e investigador. | rechazado | ok |
| 21 | decreto-ley | no usado al ajustar prompt | Real Decreto-ley 41/2026, de 20 de noviembre, por el que se modifica la Ley 1/2005, de 9 de marzo, por la que se regula el régimen del comercio de derechos de emisión de gases de efecto invernadero. | rechazado | ok |
| 22 | decreto-ley | no usado al ajustar prompt | Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 41/2026, de 20 de noviembre, por el que se modifica la Ley 1/2005, de 9 de marzo, por la que se regula el régimen del comercio de derechos de emisión de gases de efecto invernadero. | rechazado | ok |
| 23 | decreto-ley | no usado al ajustar prompt | Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 37/2026, de 17 de noviembre, por el que se aprueban medidas urgentes en materia de retribuciones del personal al servicio del sector público. | ok | rechazado |
| 24 | decreto-ley | no usado al ajustar prompt | Real Decreto-ley 37/2026, de 17 de noviembre, por el que se aprueban medidas urgentes en materia de retribuciones del personal al servicio del sector público. | rechazado | ok |
| 25 | decreto-ley | no usado al ajustar prompt | Real Decreto-ley 38/2026, de 17 de noviembre, por el que se adoptan medidas relativas a los recursos de los sistemas de financiación territorial y medidas fiscales urgentes para evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas. | ok | rechazado |
| 26 | decreto-ley | no usado al ajustar prompt | Real Decreto-ley 33/2026, de 10 de noviembre, por el que se adoptan medidas urgentes en respuesta a los daños causados por las inundaciones y otros sucesos acaecidos entre los días 17 y 19 de octubre de 2026, como consecuencia de la Depresión Aislada en Niveles Altos (DANA), denominada Adam. | rechazado | ok |
| 27 | decreto-ley | no usado al ajustar prompt | Real Decreto-ley 34/2026, de 10 de noviembre, de medidas urgentes para el refuerzo de la seguridad operacional en el transporte ferroviario y la protección social del personal ferroviario. | ok | ok |
| 28 | decreto-ley | no usado al ajustar prompt | Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 34/2026, de 10 de noviembre, de medidas urgentes para el refuerzo de la seguridad operacional en el transporte ferroviario y la protección social del personal ferroviario. | rechazado | ok |
| 29 | decreto-ley | no usado al ajustar prompt | Real Decreto-ley 35/2026, de 10 de noviembre, de medidas urgentes para el reconocimiento y protección a las familias monoparentales y otras medidas de apoyo a familias. | ok | ok |
| 30 | decreto-ley | no usado al ajustar prompt | Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 35/2026, de 10 de noviembre, de medidas urgentes para el reconocimiento y protección a las familias monoparentales y otras medidas de apoyo a familias. | ok | ok |

## Salidas y controles

### 1. Con glosario — Real Decreto-ley 40/2026, de 20 de noviembre, de medidas urgentes para el impulso de la competitividad y la soberanía tecnológica en el ámbito científico e investigador.

- Resultado: `rechazado`; latencia 24.40 s; llamadas 2; bigramas compartidos: 77.8%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='Este Real Decreto' (nombre propio o sigla sin respaldo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 40/2026, de 20 de noviembre, establece medidas urgentes para impulsar la competitividad y la soberanía tecnológica en el ámbito científico e investigador. Este decreto-ley, como norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad, busca fomentar la competitividad y la soberanía tecnológica en la ciencia y la investigación."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Real Decreto-ley 40/2026, de 20 de noviembre, establece medidas urgentes para impulsar la competitividad y la soberanía tecnológica en el ámbito científico e investigador. (decreto-ley) Este Real Decreto-ley es una norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad."
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 40/2026, de 20 de noviembre, de medidas urgentes para el impulso de la competitividad y la soberanía tecnológica en el ámbito científico e…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto.

### 1. Sin glosario — Real Decreto-ley 40/2026, de 20 de noviembre, de medidas urgentes para el impulso de la competitividad y la soberanía tecnológica en el ámbito científico e investigador.

- Resultado: `ok`; latencia 6.63 s; llamadas 1; bigramas compartidos: 77.8%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{"explicacion":"Según su título, el Real Decreto-ley 40/2026, de 20 de noviembre, establece medidas urgentes para fomentar la competitividad y la soberanía tecnológica en el ámbito científico e investigador."}
```
- Texto mostrado: Según su título, el Real Decreto-ley 40/2026, de 20 de noviembre, establece medidas urgentes para fomentar la competitividad y la soberanía tecnológica en el ámbito científico e investigador.

### 2. Con glosario — Ley 1/2026, de 8 de abril, integral de impulso de la economía social.

- Resultado: `ok`; latencia 5.44 s; llamadas 1; bigramas compartidos: 100.0%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Ley 1/2026, de 8 de abril, integral de impulso de la economía social, establece medidas de forma global."
}
```
- Texto mostrado: Según su título, la Ley 1/2026, de 8 de abril, integral de impulso de la economía social, establece medidas de forma global.

### 2. Sin glosario — Ley 1/2026, de 8 de abril, integral de impulso de la economía social.

- Resultado: `ok`; latencia 7.09 s; llamadas 1; bigramas compartidos: 100.0%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Ley 1/2026, de 8 de abril, integral de impulso de la economía social, establece medidas para impulsar este tipo de economía."
}
```
- Texto mostrado: Según su título, la Ley 1/2026, de 8 de abril, integral de impulso de la economía social, establece medidas para impulsar este tipo de economía.

### 3. Con glosario — Ley Orgánica 4/2026, de 13 de octubre, por la que se modifica el artículo ochenta de la Ley Orgánica 1/1979, de 26 de septiembre, General Penitenciaria para reconocer, a efectos legales, el carácter de agentes de la autoridad a los funcionarios de la Administración Penitenciaria.

- Resultado: `ok`; latencia 8.63 s; llamadas 1; bigramas compartidos: 62.8%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Ley Orgánica 4/2026 modifica el artículo ochenta de la Ley Orgánica 1/1979 para reconocer, a efectos legales, el carácter de agentes de la autoridad a los funcionarios de la Administración Penitenciaria."
}
```
- Texto mostrado: Según su título, la Ley Orgánica 4/2026 modifica el artículo ochenta de la Ley Orgánica 1/1979 para reconocer, a efectos legales, el carácter de agentes de la autoridad a los funcionarios de la Administración Penitenciaria.

### 3. Sin glosario — Ley Orgánica 4/2026, de 13 de octubre, por la que se modifica el artículo ochenta de la Ley Orgánica 1/1979, de 26 de septiembre, General Penitenciaria para reconocer, a efectos legales, el carácter de agentes de la autoridad a los funcionarios de la Administración Penitenciaria.

- Resultado: `ok`; latencia 8.11 s; llamadas 1; bigramas compartidos: 62.8%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Ley Orgánica 4/2026 modifica el artículo ochenta de la Ley Orgánica 1/1979 para reconocer, a efectos legales, el carácter de agentes de la autoridad a los funcionarios de la Administración Penitenciaria."
}
```
- Texto mostrado: Según su título, la Ley Orgánica 4/2026 modifica el artículo ochenta de la Ley Orgánica 1/1979 para reconocer, a efectos legales, el carácter de agentes de la autoridad a los funcionarios de la Administración Penitenciaria.

### 4. Con glosario — Votación de la enmienda a la totalidad de devolución al Proyecto de Ley Orgánica para la protección de las personas menores de edad en los entornos digitales, presentada por el Grupo Parlamentario VOX.

- Resultado: `ok`; latencia 7.24 s; llamadas 1; bigramas compartidos: 71.9%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Grupo Parlamentario VOX plantea una enmienda a la totalidad (propuesta para devolver o sustituir una ley) al Proyecto de Ley Orgánica para la protección de las personas menores de edad en los entornos digitales."
}
```
- Texto mostrado: Según su título, el Grupo Parlamentario VOX plantea una enmienda a la totalidad (propuesta para devolver o sustituir una ley) al Proyecto de Ley Orgánica para la protección de las personas menores de edad en los entornos digitales.

### 4. Sin glosario — Votación de la enmienda a la totalidad de devolución al Proyecto de Ley Orgánica para la protección de las personas menores de edad en los entornos digitales, presentada por el Grupo Parlamentario VOX.

- Resultado: `ok`; latencia 6.87 s; llamadas 1; bigramas compartidos: 71.9%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, se vota una enmienda a la totalidad propuesta por el Grupo Parlamentario VOX a un Proyecto de Ley Orgánica para la protección de las personas menores de edad en los entornos digitales."
}
```
- Texto mostrado: Según su título, se vota una enmienda a la totalidad propuesta por el Grupo Parlamentario VOX a un Proyecto de Ley Orgánica para la protección de las personas menores de edad en los entornos digitales.

### 5. Con glosario — Moción consecuencia de interpelación urgente del Grupo Parlamentario Popular en el Congreso, sobre las múltiples tramas corruptas que actuaban en el Gobierno y, especialmente, en el Ministerio de Hacienda.

- Resultado: `rechazado`; latencia 0.00 s; llamadas 0; sin salida del modelo.
- Controles: No aplica (respaldo directo; modelo no invocado)
- Rechazo: acusacion_atribuida: token='múltiples tramas corruptas' (respaldo fijo: la muestra del modelo no atribuyó la acusación)
- Texto mostrado: Según su título, la votación se refiere a la iniciativa: Moción consecuencia de interpelación urgente del Grupo Parlamentario Popular en el Congreso, sobre las múltiples tramas corruptas que actuaban en el…. La votación registra la decisión adoptada sobre el asunto indicado. grupo parlamentario: Agrupación de diputados constituida para organizar el trabajo parlamentario.

### 5. Sin glosario — Moción consecuencia de interpelación urgente del Grupo Parlamentario Popular en el Congreso, sobre las múltiples tramas corruptas que actuaban en el Gobierno y, especialmente, en el Ministerio de Hacienda.

- Resultado: `rechazado`; latencia 0.00 s; llamadas 0; sin salida del modelo.
- Controles: No aplica (respaldo directo; modelo no invocado)
- Rechazo: acusacion_atribuida: token='múltiples tramas corruptas' (respaldo fijo: la muestra del modelo no atribuyó la acusación)
- Texto mostrado: Según su título, la votación se refiere a la iniciativa: Moción consecuencia de interpelación urgente del Grupo Parlamentario Popular en el Congreso, sobre las múltiples tramas corruptas que actuaban en el…. La votación registra la decisión adoptada sobre el asunto indicado.

### 6. Con glosario — Proposición no de Ley del Grupo Parlamentario Popular en el Congreso, relativa a garantizar la igualdad de los españoles para afrontar el inicio del curso escolar 2025/2026.

- Resultado: `ok`; latencia 5.67 s; llamadas 1; bigramas compartidos: 51.9%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
    "explicacion": "Según su título, el Grupo Parlamentario Popular plantea una Proposición no de ley en el Congreso para asegurar la igualdad de los ciudadanos españoles al comienzo del curso escolar 2025/2026."
}
```
- Texto mostrado: Según su título, el Grupo Parlamentario Popular plantea una Proposición no de ley en el Congreso para asegurar la igualdad de los ciudadanos españoles al comienzo del curso escolar 2025/2026.

### 6. Sin glosario — Proposición no de Ley del Grupo Parlamentario Popular en el Congreso, relativa a garantizar la igualdad de los españoles para afrontar el inicio del curso escolar 2025/2026.

- Resultado: `ok`; latencia 27.42 s; llamadas 2; bigramas compartidos: 59.3%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Grupo Parlamentario Popular plantea una proposición no de ley para asegurar la igualdad de los ciudadanos españoles al comenzar el curso escolar 2025/2026. (proposición) La iniciativa se centra en garantizar que todos los estudiantes tengan las mismas oportunidades. (igualdad) Según”
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, el Grupo Parlamentario Popular plantea garantizar la igualdad de los españoles para afrontar el inicio del curso escolar 2025/2026."
}
```
- Texto mostrado: Según su título, el Grupo Parlamentario Popular plantea garantizar la igualdad de los españoles para afrontar el inicio del curso escolar 2025/2026.

### 7. Con glosario — Dictamen de la Comisión Mixta para las Relaciones con el Tribunal de Cuentas en relación con la Declaración sobre la Cuenta General del Estado del ejercicio 2023, así como la Resolución adoptada por la Comisión.

- Resultado: `ok`; latencia 12.25 s; llamadas 2; bigramas compartidos: 36.4%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Comisión Mixta presenta un dictamen sobre la Cuenta General del Estado de 2023. (dictamen) También figura una resolución adoptada por la Comisión. (resolución)"
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, la Comisión Mixta presenta un dictamen sobre la Cuenta General del Estado de 2023, así como figura una resolución adoptada por la Comisión."
}
```
- Texto mostrado: Según su título, la Comisión Mixta presenta un dictamen sobre la Cuenta General del Estado de 2023, así como figura una resolución adoptada por la Comisión.

### 7. Sin glosario — Dictamen de la Comisión Mixta para las Relaciones con el Tribunal de Cuentas en relación con la Declaración sobre la Cuenta General del Estado del ejercicio 2023, así como la Resolución adoptada por la Comisión.

- Resultado: `ok`; latencia 10.57 s; llamadas 2; bigramas compartidos: 36.4%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Comisión Mixta presenta un dictamen sobre la Cuenta General del Estado de 2023. (dictamen) También figura una resolución adoptada por la Comisión. (resolución)"
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, la Comisión Mixta presenta un dictamen sobre la Cuenta General del Estado de 2023, así como figura una resolución adoptada por la Comisión."
}
```
- Texto mostrado: Según su título, la Comisión Mixta presenta un dictamen sobre la Cuenta General del Estado de 2023, así como figura una resolución adoptada por la Comisión.

### 8. Con glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 39/2026, de 17 de noviembre, por el que se modifican el texto refundido de la Ley del Estatuto de los Trabajadores, aprobado por el Real Decreto Legislativo 2/2015, de 23 de octubre; el Real Decreto 902/2020, de 13 de octubre, de igualdad retributiva entre mujeres y hombres; la Ley 3/2023, de 28 de febrero, de Empleo; y el Real Decreto 723/2026, de 9 de septiembre, por el que se transpone la Directiva (UE) 2019/1152 del Parlamento Europeo y del Consejo, de 20 de junio de 2019, relativa a unas condiciones laborales transparentes y previsibles en la Unión Europea.

- Resultado: `ok`; latencia 21.80 s; llamadas 2; bigramas compartidos: 25.2%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 39/2026. Este Real Decreto-ley modifica leyes como el Estatuto de los Trabajadores, la Ley de Empleo y la Directiva (UE) 2019/1152. La convalidación es la decisión del Congreso de mantener o derogar el Real Decreto-ley."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 39/2026 (que modifica la Ley del Estatuto de los Trabajadores, el Real Decreto 902/2020, la Ley de Empleo y el Real Decreto 723/2026) (decreto-ley). El Congreso decide publicar este acuerdo tras la convalidación del Real Decreto-ley."
}
```
- Texto mostrado: Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 39/2026 (que modifica la Ley del Estatuto de los Trabajadores, el Real Decreto 902/2020, la Ley de Empleo y el Real Decreto 723/2026) (decreto-ley). El Congreso decide publicar este acuerdo tras la convalidación del Real Decreto-ley.

### 8. Sin glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 39/2026, de 17 de noviembre, por el que se modifican el texto refundido de la Ley del Estatuto de los Trabajadores, aprobado por el Real Decreto Legislativo 2/2015, de 23 de octubre; el Real Decreto 902/2020, de 13 de octubre, de igualdad retributiva entre mujeres y hombres; la Ley 3/2023, de 28 de febrero, de Empleo; y el Real Decreto 723/2026, de 9 de septiembre, por el que se transpone la Directiva (UE) 2019/1152 del Parlamento Europeo y del Consejo, de 20 de junio de 2019, relativa a unas condiciones laborales transparentes y previsibles en la Unión Europea.

- Resultado: `ok`; latencia 23.46 s; llamadas 2; bigramas compartidos: 24.3%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 39/2026. Este Real Decreto-ley modifica varias leyes, incluyendo el texto refundido de la Ley del Estatuto de los Trabajadores, el Real Decreto 902/2020, la Ley 3/2023 de Empleo y el Real Decreto 723/2026. El Real Decreto 723/2026 transpone una Directiva de la Unión Europea."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 39/2026 (que modifica la Ley del Estatuto de los Trabajadores, el Real Decreto 902/2020, la Ley 3/2023 y el Real Decreto 723/2026)."
}
```
- Texto mostrado: Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 39/2026 (que modifica la Ley del Estatuto de los Trabajadores, el Real Decreto 902/2020, la Ley 3/2023 y el Real Decreto 723/2026).

### 9. Con glosario — Resolución de 23 de septiembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 23/2026, de 8 de septiembre, por el que se adoptan medidas fiscales y financieras urgentes que contribuyan a la reconstrucción económica y social de la isla de La Palma, así como medidas tendentes a promover la ejecución de inversiones por parte de las comunidades autónomas que han registrado superávits presupuestarios y excesos de financiación pendientes de aplicar de ejercicios anteriores a 2026.

- Resultado: `ok`; latencia 21.59 s; llamadas 2; bigramas compartidos: 31.4%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 23/2026. Este decreto-ley, dictado el 8 de septiembre de 2026, establece medidas fiscales y financieras urgentes para la reconstrucción económica y social de la isla de La Palma. Además, promueve la ejecución de inversiones por parte de las comunidades autónomas con superávits presupuestarios pendientes de aplicar."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 23/2026 (una norma urgente que incluye medidas fiscales y financieras para La Palma) y de medidas que promueven la ejecución de inversiones por parte de comunidades autónomas con superávits (una convalidación es la decisión del Congreso de mantener o derogar un decreto-ley)."
}
```
- Texto mostrado: Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 23/2026 (una norma urgente que incluye medidas fiscales y financieras para La Palma) y de medidas que promueven la ejecución de inversiones por parte de comunidades autónomas con superávits (una convalidación es la decisión del Congreso de mantener o derogar un decreto-ley).

### 9. Sin glosario — Resolución de 23 de septiembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 23/2026, de 8 de septiembre, por el que se adoptan medidas fiscales y financieras urgentes que contribuyan a la reconstrucción económica y social de la isla de La Palma, así como medidas tendentes a promover la ejecución de inversiones por parte de las comunidades autónomas que han registrado superávits presupuestarios y excesos de financiación pendientes de aplicar de ejercicios anteriores a 2026.

- Resultado: `ok`; latencia 17.40 s; llamadas 2; bigramas compartidos: 25.6%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 23/2026. Este Real Decreto-ley adopta medidas fiscales y financieras urgentes para la reconstrucción económica y social de La Palma. Además, busca promover la ejecución de inversiones de las comunidades autónomas con superávits presupuestarios pendientes de aplicar."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 23/2026 (una norma que incluye medidas fiscales y financieras para La Palma) y de medidas para que las comunidades autónomas con superávits presupuestarios los apliquen."
}
```
- Texto mostrado: Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 23/2026 (una norma que incluye medidas fiscales y financieras para La Palma) y de medidas para que las comunidades autónomas con superávits presupuestarios los apliquen.

### 10. Con glosario — Real Decreto-ley 11/2026, de 12 de mayo, por el que se modifica la aportación de los usuarios y sus beneficiarios en la prestación farmacéutica ambulatoria.

- Resultado: `rechazado`; latencia 16.17 s; llamadas 2; bigramas compartidos: 84.6%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=F, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: referentes_claros: token='sus' (pronombre potencialmente ambiguo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 11/2026, de 12 de mayo, modifica la cantidad que los usuarios y sus beneficiarios deben pagar para la prestación farmacéutica ambulatoria. (Un decreto-ley es una norma urgente dictada por el Gobierno). El texto establece esta modificación."
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 11/2026 de 12 de mayo modifica la aportación de los usuarios y sus beneficiarios en la prestación farmacéutica ambulatoria. (decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad)."
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 11/2026, de 12 de mayo, por el que se modifica la aportación de los usuarios y sus beneficiarios en la prestación farmacéutica ambulatoria. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto.

### 10. Sin glosario — Real Decreto-ley 11/2026, de 12 de mayo, por el que se modifica la aportación de los usuarios y sus beneficiarios en la prestación farmacéutica ambulatoria.

- Resultado: `rechazado`; latencia 12.52 s; llamadas 2; bigramas compartidos: 73.1%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=F, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: referentes_claros: token='sus' (pronombre potencialmente ambiguo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 11/2026, de 12 de mayo, modifica la cantidad que los usuarios y sus beneficiarios deben pagar para la prestación farmacéutica ambulatoria."
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 11/2026 de 12 de mayo modifica la aportación que realizan los usuarios y sus beneficiarios en la prestación farmacéutica ambulatoria."
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 11/2026, de 12 de mayo, por el que se modifica la aportación de los usuarios y sus beneficiarios en la prestación farmacéutica ambulatoria.

### 11. Con glosario — Corrección de errores del Real Decreto-ley 6/2026, de 3 de marzo, por el que se modifica la Ley 20/2022, de 19 de octubre, de Memoria Democrática, sobre reconocimiento a favor de personas fallecidas o con lesiones incapacitantes por su actividad en defensa y reivindicación de la Democracia.

- Resultado: `rechazado`; latencia 17.89 s; llamadas 2; bigramas compartidos: 81.6%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=F, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: referentes_claros: token='su' (pronombre potencialmente ambiguo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, se propone una corrección de errores al Real Decreto-ley 6/2026, que a su vez modifica la Ley 20/2022. Esta última ley se ocupa del reconocimiento a personas con lesiones incapacitantes o fallecidas, debido a su participación en la defensa y reivindicación de la Democracia."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Corrección de errores del Real Decreto-ley 6/2026, de 3 de marzo, modifica la Ley 20/2022, de 19 de octubre, sobre reconocimiento a favor de personas fallecidas o con lesiones incapacitantes por su actividad en defensa y reivindicación de la Democracia."
}
```
- Texto mostrado: Según su título, la norma: Corrección de errores del Real Decreto-ley 6/2026, de 3 de marzo, por el que se modifica la Ley 20/2022, de 19 de octubre, de Memoria Democrática, sobre…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto.

### 11. Sin glosario — Corrección de errores del Real Decreto-ley 6/2026, de 3 de marzo, por el que se modifica la Ley 20/2022, de 19 de octubre, de Memoria Democrática, sobre reconocimiento a favor de personas fallecidas o con lesiones incapacitantes por su actividad en defensa y reivindicación de la Democracia.

- Resultado: `rechazado`; latencia 16.33 s; llamadas 2; bigramas compartidos: 59.2%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=F, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: referentes_claros: token='su' (pronombre potencialmente ambiguo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, se propone una corrección de errores al Real Decreto-ley 6/2026, que a su vez modifica la Ley 20/2022. Esta Ley 20/2022 se refiere al reconocimiento de personas que sufrieron lesiones o fallecieron por su participación en la defensa y reivindicación de la Democracia."
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, se propone una corrección de errores del Real Decreto-ley 6/2026, que modifica la Ley 20/2022 sobre reconocimiento a personas fallecidas o con lesiones incapacitantes por su actividad en defensa y reivindicación de la Democracia."
}
```
- Texto mostrado: Según su título, la norma: Corrección de errores del Real Decreto-ley 6/2026, de 3 de marzo, por el que se modifica la Ley 20/2022, de 19 de octubre, de Memoria Democrática, sobre….

### 12. Con glosario — Resolución de 26 de marzo de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 6/2026, de 3 de marzo, por el que se modifica la Ley 20/2022, de 19 de octubre, de Memoria Democrática, sobre reconocimiento a favor de personas fallecidas o con lesiones incapacitantes por su actividad en defensa y reivindicación de la Democracia.

- Resultado: `rechazado`; latencia 21.25 s; llamadas 2; bigramas compartidos: 49.3%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=F, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='Este' (nombre propio o sigla sin respaldo); referentes_claros: token='su' (pronombre potencialmente ambiguo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 6/2026. Este decreto-ley modifica la Ley 20/2022, de Memoria Democrática, y se refiere al reconocimiento de personas fallecidas o con lesiones por su actividad en defensa y reivindicación de la Democracia. La convalidación es la decisión del Congreso de mantener o derogar el decreto-ley."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (decreto-ley) del Real Decreto-ley 6/2026. Este decreto-ley modifica la Ley 20/2022, de Memoria Democrática, y se refiere al reconocimiento de personas con lesiones incapacitantes o fallecidas por su actividad en defensa y reivindicación de la Democracia."
}
```
- Texto mostrado: Según su título, la norma: Resolución de 26 de marzo de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto. convalidación: El Congreso decide si se mantiene o se deroga un decreto-ley.

### 12. Sin glosario — Resolución de 26 de marzo de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 6/2026, de 3 de marzo, por el que se modifica la Ley 20/2022, de 19 de octubre, de Memoria Democrática, sobre reconocimiento a favor de personas fallecidas o con lesiones incapacitantes por su actividad en defensa y reivindicación de la Democracia.

- Resultado: `rechazado`; latencia 19.80 s; llamadas 2; bigramas compartidos: 65.7%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=F, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: referentes_claros: token='su' (pronombre potencialmente ambiguo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 6/2026. Este Real Decreto-ley modifica la Ley 20/2022, de Memoria Democrática, en relación con el reconocimiento a personas con lesiones incapacitantes o fallecidas por su participación en la defensa y reivindicación de la Democracia."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 6/2026 (de 3 de marzo), que modifica la Ley 20/2022 (de 19 de octubre) sobre reconocimiento a personas fallecidas o con lesiones incapacitantes por su actividad en defensa y reivindicación de la Democracia."
}
```
- Texto mostrado: Según su título, la norma: Resolución de 26 de marzo de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley….

### 13. Con glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 38/2026, de 17 de noviembre, por el que se adoptan medidas relativas a los recursos de los sistemas de financiación territorial y medidas fiscales urgentes para evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas.

- Resultado: `rechazado`; latencia 31.72 s; llamadas 2; sin salida del modelo.
- Controles: json=F
- Rechazo: json: token='{\n"explicacion": "Según su título, la Resolución del Congreso de los Diputados o' (JSON inválido)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 38/2026. Este decreto-ley, dictado el 17 de noviembre de 2026, establece medidas sobre los recursos de los sistemas de financiación territorial y medidas fiscales urgentes. La convalidación es la decisión del Congreso de mantener o derogar el Real Decreto-ley."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 38/2026 (una norma urgente sobre financiación territorial y medidas fiscales). Este decreto-ley se ha convalidado (decisión del Congreso de mantenerlo) y ahora se publica.” Según.
```
- Texto mostrado: Según su título, la norma: Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto. convalidación: El Congreso decide si se mantiene o se deroga un decreto-ley.

### 13. Sin glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 38/2026, de 17 de noviembre, por el que se adoptan medidas relativas a los recursos de los sistemas de financiación territorial y medidas fiscales urgentes para evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas.

- Resultado: `ok`; latencia 20.89 s; llamadas 2; bigramas compartidos: 76.5%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 38/2026. Este Real Decreto-ley adopta medidas sobre los recursos de los sistemas de financiación territorial y las medidas fiscales urgentes. La medida busca evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas según"
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 38/2026 (de 17 de noviembre), que adopta medidas relativas a los recursos de los sistemas de financiación territorial y a las medidas fiscales urgentes para evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas."
}
```
- Texto mostrado: Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 38/2026 (de 17 de noviembre), que adopta medidas relativas a los recursos de los sistemas de financiación territorial y a las medidas fiscales urgentes para evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas.

### 14. Con glosario — Real Decreto-ley 39/2026, de 17 de noviembre, por el que se modifican el texto refundido de la Ley del Estatuto de los Trabajadores, aprobado por el Real Decreto Legislativo 2/2015, de 23 de octubre; el Real Decreto 902/2020, de 13 de octubre, de igualdad retributiva entre mujeres y hombres; la Ley 3/2023, de 28 de febrero, de Empleo; y el Real Decreto 723/2026, de 9 de septiembre, por el que se transpone la Directiva (UE) 2019/1152 del Parlamento Europeo y del Consejo, de 20 de junio de 2019, relativa a unas condiciones laborales transparentes y previsibles en la Unión Europea.

- Resultado: `rechazado`; latencia 21.23 s; llamadas 2; bigramas compartidos: 26.6%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='También' (nombre propio o sigla sin respaldo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 39/2026 modifica diversas leyes, concretamente el texto refundido de la Ley del Estatuto de los Trabajadores, el Real Decreto 902/2020 sobre igualdad retributiva, la Ley de Empleo de 2023 y el Real Decreto 723/2026 relativo a condiciones laborales transparentes en la Unión Europea. Este Real Decreto-ley transpone una Directiva de la Unión Europea."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Real Decreto-ley 39/2026 modifica diversas leyes, incluyendo el Estatuto de los Trabajadores, la Ley de Empleo y la Directiva (UE) 2019/1152. También se refiere a la igualdad retributiva y a la transposición de una directiva europea relativa a condiciones laborales transparentes y previsibles en la Unión Europea (decreto-ley)."
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 39/2026, de 17 de noviembre, por el que se modifican el texto refundido de la Ley del Estatuto de los Trabajadores, aprobado por el Real…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto.

### 14. Sin glosario — Real Decreto-ley 39/2026, de 17 de noviembre, por el que se modifican el texto refundido de la Ley del Estatuto de los Trabajadores, aprobado por el Real Decreto Legislativo 2/2015, de 23 de octubre; el Real Decreto 902/2020, de 13 de octubre, de igualdad retributiva entre mujeres y hombres; la Ley 3/2023, de 28 de febrero, de Empleo; y el Real Decreto 723/2026, de 9 de septiembre, por el que se transpone la Directiva (UE) 2019/1152 del Parlamento Europeo y del Consejo, de 20 de junio de 2019, relativa a unas condiciones laborales transparentes y previsibles en la Unión Europea.

- Resultado: `ok`; latencia 19.42 s; llamadas 2; bigramas compartidos: 22.3%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 39/2026 modifica diversas leyes. Específicamente, ajusta el texto refundido de la Ley del Estatuto de los Trabajadores, el Real Decreto 902/2020 sobre igualdad retributiva, la Ley de Empleo de 2023 y el Real Decreto 723/2026 que transpone una Directiva de la Unión Europea. Según"
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Real Decreto-ley 39/2026 modifica diversas leyes, incluyendo el Estatuto de los Trabajadores, la Ley de Empleo y la Directiva (UE) 2019/1152 relativa a condiciones laborales transparentes en la Unión Europea."
}
```
- Texto mostrado: Según su título, el Real Decreto-ley 39/2026 modifica diversas leyes, incluyendo el Estatuto de los Trabajadores, la Ley de Empleo y la Directiva (UE) 2019/1152 relativa a condiciones laborales transparentes en la Unión Europea.

### 15. Con glosario — Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 33/2026, de 10 de noviembre, por el que se adoptan medidas urgentes en respuesta a los daños causados por las inundaciones y otros sucesos acaecidos entre los días 17 y 19 de octubre de 2026, como consecuencia de la Depresión Aislada en Niveles Altos (DANA), denominada Adam.

- Resultado: `rechazado`; latencia 31.75 s; llamadas 2; sin salida del modelo.
- Controles: json=F
- Rechazo: json: token='{\n"explicacion": "Según su título, la Resolución del Congreso de los Diputados o' (JSON inválido)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 33/2026. Este decreto-ley, dictado el 10 de noviembre de 2026, responde a los daños causados por la Depresión Aislada en Niveles Altos (DANA) denominada Adam, que ocurrieron entre el 17 y el 19 de octubre de 2026."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (convalidación = decisión del Congreso de mantener o derogar un decreto-ley) del Real Decreto-ley 33/2026. Este decreto-ley, dictado en circunstancias de extraordinaria y urgente necesidad (decreto-ley = norma urgente dictada por el Gobierno), responde a los daños causados por la Depresión Aislada en Niveles Altos (DANA) denominada Adam, que ocurrieron entre los días 17 y 19 de octubre de 2026.”} 1. Según. 1. Según. 1. Según. 1. Según. 1. Según. 1. Según. 1. Según. 1. Según. 1. Según. 1. Según. 1. Según. 1. Según. 1. Según
```
- Texto mostrado: Según su título, la norma: Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto. convalidación: El Congreso decide si se mantiene o se deroga un decreto-ley.

### 15. Sin glosario — Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 33/2026, de 10 de noviembre, por el que se adoptan medidas urgentes en respuesta a los daños causados por las inundaciones y otros sucesos acaecidos entre los días 17 y 19 de octubre de 2026, como consecuencia de la Depresión Aislada en Niveles Altos (DANA), denominada Adam.

- Resultado: `ok`; latencia 22.07 s; llamadas 2; bigramas compartidos: 66.2%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 33/2026. Este Real Decreto-ley, adoptado el 10 de noviembre de 2026, establece medidas urgentes en respuesta a los daños causados por la Depresión Aislada en Niveles Altos (DANA) denominada Adam, que ocurrieron entre el 17 y el 19 de octubre de 2026. Según"
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 33/2026 (de 10 de noviembre de 2026), que adopta medidas urgentes en respuesta a los daños causados por la Depresión Aislada en Niveles Altos (DANA) denominada Adam, que ocurrieron entre los días 17 y 19 de octubre de 2026."}
```
- Texto mostrado: Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 33/2026 (de 10 de noviembre de 2026), que adopta medidas urgentes en respuesta a los daños causados por la Depresión Aislada en Niveles Altos (DANA) denominada Adam, que ocurrieron entre los días 17 y 19 de octubre de 2026.

### 16. Con glosario — Resolución de 16 de octubre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 24/2026, de 29 de septiembre, por el que se establecen medidas relacionadas con el plan de respuesta inmediata, reconstrucción y relanzamiento frente a los daños causados por la Depresión Aislada en Niveles Altos (DANA) en diferentes municipios entre el 28 de octubre y el 4 de noviembre de 2024.

- Resultado: `rechazado`; latencia 26.39 s; llamadas 2; bigramas compartidos: 69.9%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=F
- Rechazo: solo_fuentes: token='Este Real Decreto' (nombre propio o sigla sin respaldo); forma: token="longitud=494; excedente='noviembre de 2024, en diferentes municip'" (restricción de formato)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 24/2026. Este decreto-ley, dictado el 29 de septiembre de 2026, establece medidas para la respuesta inmediata, la reconstrucción y el relanzamiento frente a los daños causados por la Depresión Aislada en Niveles Altos (DANA) entre el 28 de octubre y el 4 de noviembre de 2024, en diferentes municipios. La convalidación es la decisión del Congreso de mantener o derogar el decreto-ley."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (convalidación: el Congreso decide si se mantiene o se deroga un decreto-ley) del Real Decreto-ley 24/2026. Este Real Decreto-ley establece medidas relacionadas con el plan de respuesta inmediata, reconstrucción y relanzamiento frente a los daños causados por la Depresión Aislada en Niveles Altos (DANA) entre el 28 de octubre y el 4 de noviembre de 2024, en diferentes municipios."
}
```
- Texto mostrado: Según su título, la norma: Resolución de 16 de octubre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto. convalidación: El Congreso decide si se mantiene o se deroga un decreto-ley.

### 16. Sin glosario — Resolución de 16 de octubre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 24/2026, de 29 de septiembre, por el que se establecen medidas relacionadas con el plan de respuesta inmediata, reconstrucción y relanzamiento frente a los daños causados por la Depresión Aislada en Niveles Altos (DANA) en diferentes municipios entre el 28 de octubre y el 4 de noviembre de 2024.

- Resultado: `rechazado`; latencia 23.04 s; llamadas 2; bigramas compartidos: 71.2%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='Este Real Decreto' (nombre propio o sigla sin respaldo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 24/2026. Este Real Decreto-ley establece medidas relacionadas con el plan de respuesta inmediata, reconstrucción y relanzamiento frente a los daños causados por la Depresión Aislada en Niveles Altos (DANA) en municipios entre el 28 de octubre y el 4 de noviembre de 2024."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 24/2026. (Real Decreto-ley) Este Real Decreto-ley establece medidas relacionadas con el plan de respuesta inmediata, reconstrucción y relanzamiento frente a los daños causados por la Depresión Aislada en Niveles Altos (DANA) entre el 28 de octubre y el 4 de noviembre de 2024, en diferentes municipios."
}
```
- Texto mostrado: Según su título, la norma: Resolución de 16 de octubre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley….

### 17. Con glosario — Real Decreto-ley 23/2026, de 8 de septiembre, por el que se adoptan medidas fiscales y financieras urgentes que contribuyan a la reconstrucción económica y social de la isla de La Palma, así como medidas tendentes a promover la ejecución de inversiones por parte de las comunidades autónomas que han registrado superávits presupuestarios y excesos de financiación pendientes de aplicar de ejercicios anteriores a 2026.

- Resultado: `rechazado`; latencia 18.89 s; llamadas 2; bigramas compartidos: 50.0%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=F, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='También' (nombre propio o sigla sin respaldo); referentes_claros: token='sus' (pronombre potencialmente ambiguo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 23/2026, de 8 de septiembre, establece medidas fiscales y financieras urgentes para la reconstrucción económica y social de la isla de La Palma. Además, incluye medidas para impulsar la ejecución de inversiones por parte de comunidades autónomas con superávits presupuestarios pendientes de aplicar."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Real Decreto-ley 23/2026, de 8 de septiembre, adopta medidas fiscales y financieras urgentes (decreto-ley) para la reconstrucción económica y social de la isla de La Palma. También incluye medidas para impulsar que las comunidades autónomas con superávits presupuestarios apliquen sus excesos de financiación pendientes de ejercicios anteriores a 2026."
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 23/2026, de 8 de septiembre, por el que se adoptan medidas fiscales y financieras urgentes que contribuyan a la reconstrucción económica y…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto.

### 17. Sin glosario — Real Decreto-ley 23/2026, de 8 de septiembre, por el que se adoptan medidas fiscales y financieras urgentes que contribuyan a la reconstrucción económica y social de la isla de La Palma, así como medidas tendentes a promover la ejecución de inversiones por parte de las comunidades autónomas que han registrado superávits presupuestarios y excesos de financiación pendientes de aplicar de ejercicios anteriores a 2026.

- Resultado: `rechazado`; latencia 17.69 s; llamadas 2; bigramas compartidos: 62.5%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='También' (nombre propio o sigla sin respaldo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 23/2026, de 8 de septiembre, establece medidas fiscales y financieras urgentes para la reconstrucción económica y social de la isla de La Palma. Además, incluye medidas para impulsar la ejecución de inversiones por parte de comunidades autónomas con superávits presupuestarios pendientes de aplicar."
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 23/2026 de 8 de septiembre adopta medidas fiscales y financieras urgentes (medidas) para la reconstrucción económica y social de la isla de La Palma. También incluye medidas para promover la ejecución de inversiones (inversiones) por parte de las comunidades autónomas que tienen superávits presupuestarios y excesos de financiación pendientes de aplicar."
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 23/2026, de 8 de septiembre, por el que se adoptan medidas fiscales y financieras urgentes que contribuyan a la reconstrucción económica y….

### 18. Con glosario — III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 1.

- Resultado: `respaldo`; latencia 0.00 s; llamadas 0; sin salida del modelo.
- Controles: No aplica (respaldo directo; modelo no invocado)
- Rechazo: Ninguno
- Texto mostrado: El título de la iniciativa no está disponible.

### 18. Sin glosario — III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 1.

- Resultado: `respaldo`; latencia 0.00 s; llamadas 0; sin salida del modelo.
- Controles: No aplica (respaldo directo; modelo no invocado)
- Rechazo: Ninguno
- Texto mostrado: El título de la iniciativa no está disponible.

### 19. Con glosario — III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 5.

- Resultado: `respaldo`; latencia 0.00 s; llamadas 0; sin salida del modelo.
- Controles: No aplica (respaldo directo; modelo no invocado)
- Rechazo: Ninguno
- Texto mostrado: El título de la iniciativa no está disponible.

### 19. Sin glosario — III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 5.

- Resultado: `respaldo`; latencia 0.00 s; llamadas 0; sin salida del modelo.
- Controles: No aplica (respaldo directo; modelo no invocado)
- Rechazo: Ninguno
- Texto mostrado: El título de la iniciativa no está disponible.

### 20. Con glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 40/2026, de 20 de noviembre, de medidas urgentes para el impulso de la competitividad y la soberanía tecnológica en el ámbito científico e investigador.

- Resultado: `rechazado`; latencia 20.61 s; llamadas 2; bigramas compartidos: 59.2%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='Este' (nombre propio o sigla sin respaldo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 40/2026. Este decreto-ley, dictado el 20 de noviembre de 2026, busca impulsar la competitividad y la soberanía tecnológica en el ámbito científico e investigador. La convalidación es el proceso mediante el cual el Congreso decide si mantiene o deroga el decreto-ley."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (convalidación: el Congreso decide si se mantiene o se deroga un decreto-ley) del Real Decreto-ley 40/2026. Este decreto-ley, dictado el 20 de noviembre de 2026, tiene como objetivo impulsar la competitividad y la soberanía tecnológica en el ámbito científico e investigador."
}
```
- Texto mostrado: Según su título, la norma: Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto. convalidación: El Congreso decide si se mantiene o se deroga un decreto-ley.

### 20. Sin glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 40/2026, de 20 de noviembre, de medidas urgentes para el impulso de la competitividad y la soberanía tecnológica en el ámbito científico e investigador.

- Resultado: `ok`; latencia 16.51 s; llamadas 2; bigramas compartidos: 44.9%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 40/2026. Este Real Decreto-ley, de 20 de noviembre, busca impulsar la competitividad y la soberanía tecnológica en el ámbito científico e investigador. La resolución del Congreso de los Diputados sirve para formalizar la publicación de este acuerdo."
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 40/2026 (una norma urgente para la competitividad y la soberanía tecnológica en ciencia e investigación)."
}
```
- Texto mostrado: Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 40/2026 (una norma urgente para la competitividad y la soberanía tecnológica en ciencia e investigación).

### 21. Con glosario — Real Decreto-ley 41/2026, de 20 de noviembre, por el que se modifica la Ley 1/2005, de 9 de marzo, por la que se regula el régimen del comercio de derechos de emisión de gases de efecto invernadero.

- Resultado: `rechazado`; latencia 18.60 s; llamadas 2; bigramas compartidos: 57.9%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=F, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='Esta' (nombre propio o sigla sin respaldo); referentes_claros: token='su' (pronombre potencialmente ambiguo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 41/2026 modifica la Ley 1/2005, relativa al comercio de derechos de emisión de gases de efecto invernadero. (Un decreto-ley es una norma urgente dictada por el Gobierno). La modificación se realiza en el régimen de comercio de estos derechos. (Se regula el comercio de derechos de emisión)."
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 41/2026 modifica la Ley 1/2005 (de 9 de marzo) que regula el comercio de derechos de emisión de gases de efecto invernadero. (decreto-ley) Esta modificación se produce en circunstancias de extraordinaria y urgente necesidad, según su definición."
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 41/2026, de 20 de noviembre, por el que se modifica la Ley 1/2005, de 9 de marzo, por la que se regula el régimen del comercio de derechos…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto.

### 21. Sin glosario — Real Decreto-ley 41/2026, de 20 de noviembre, por el que se modifica la Ley 1/2005, de 9 de marzo, por la que se regula el régimen del comercio de derechos de emisión de gases de efecto invernadero.

- Resultado: `ok`; latencia 25.41 s; llamadas 2; bigramas compartidos: 57.9%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 41/2026 modifica la Ley 1/2005, relativa al comercio de derechos de emisión de gases de efecto invernadero. (Derechos de emisión) Esta acción se realiza a través de una fecha específica, el 20 de noviembre. (Fecha de publicación) ”}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 41/2026 modifica la Ley 1/2005, de 9 de marzo, que regula el comercio de derechos de emisión de gases de efecto invernadero."
}
```
- Texto mostrado: Según su título, el Real Decreto-ley 41/2026 modifica la Ley 1/2005, de 9 de marzo, que regula el comercio de derechos de emisión de gases de efecto invernadero.

### 22. Con glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 41/2026, de 20 de noviembre, por el que se modifica la Ley 1/2005, de 9 de marzo, por la que se regula el régimen del comercio de derechos de emisión de gases de efecto invernadero.

- Resultado: `rechazado`; latencia 18.39 s; llamadas 2; bigramas compartidos: 56.9%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='Este Real Decreto' (nombre propio o sigla sin respaldo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 41/2026. Este decreto-ley modifica la Ley 1/2005, referente al régimen del comercio de derechos de emisión de gases de efecto invernadero (13 temas)."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (convalidación: decidir si se mantiene o se deroga un decreto-ley) del Real Decreto-ley 41/2026. Este Real Decreto-ley modifica la Ley 1/2005, de 9 de marzo, que regula el comercio de derechos de emisión de gases de efecto invernadero." }
```
- Texto mostrado: Según su título, la norma: Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto. convalidación: El Congreso decide si se mantiene o se deroga un decreto-ley.

### 22. Sin glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 41/2026, de 20 de noviembre, por el que se modifica la Ley 1/2005, de 9 de marzo, por la que se regula el régimen del comercio de derechos de emisión de gases de efecto invernadero.

- Resultado: `ok`; latencia 17.54 s; llamadas 2; bigramas compartidos: 50.0%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 41/2026. Este Real Decreto-ley modifica la Ley 1/2005, de 9 de marzo, que regula el comercio de derechos de emisión de gases de efecto invernadero. La resolución implica la formalización de la aprobación del Real Decreto-ley."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 41/2026 (que modifica la Ley 1/2005 sobre el comercio de derechos de emisión de gases de efecto invernadero)."
}
```
- Texto mostrado: Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 41/2026 (que modifica la Ley 1/2005 sobre el comercio de derechos de emisión de gases de efecto invernadero).

### 23. Con glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 37/2026, de 17 de noviembre, por el que se aprueban medidas urgentes en materia de retribuciones del personal al servicio del sector público.

- Resultado: `ok`; latencia 19.51 s; llamadas 2; bigramas compartidos: 56.2%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 37/2026. Este decreto-ley, aprobado el 17 de noviembre de 2026, establece medidas urgentes en materia de retribuciones del personal al servicio del sector público. (La convalidación es la decisión del Congreso de mantener o derogar un decreto-ley)."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (convalidación: el Congreso decide si se mantiene o se deroga un decreto-ley) del Real Decreto-ley 37/2026, que aprueba medidas urgentes en materia de retribuciones del personal al servicio del sector público."
}
```
- Texto mostrado: Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (convalidación: el Congreso decide si se mantiene o se deroga un decreto-ley) del Real Decreto-ley 37/2026, que aprueba medidas urgentes en materia de retribuciones del personal al servicio del sector público.

### 23. Sin glosario — Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 37/2026, de 17 de noviembre, por el que se aprueban medidas urgentes en materia de retribuciones del personal al servicio del sector público.

- Resultado: `rechazado`; latencia 24.98 s; llamadas 2; bigramas compartidos: 33.3%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='JSON' (nombre propio o sigla sin respaldo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 37/2026. Este Real Decreto-ley aprueba medidas urgentes en materia de retribuciones del personal al servicio del sector público. La resolución del Congreso de los Diputados es la que hace oficial la publicación de este acuerdo.”}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 37/2026 (JSON inválido)."
}
```
- Texto mostrado: Según su título, la norma: Resolución de 26 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley….

### 24. Con glosario — Real Decreto-ley 37/2026, de 17 de noviembre, por el que se aprueban medidas urgentes en materia de retribuciones del personal al servicio del sector público.

- Resultado: `rechazado`; latencia 16.37 s; llamadas 2; bigramas compartidos: 80.8%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='Esta' (nombre propio o sigla sin respaldo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 37/2026, de 17 de noviembre, aprueba medidas urgentes en relación con las retribuciones del personal que trabaja en el sector público. Este decreto-ley es una norma con rango de ley dictada por el Gobierno en situaciones de necesidad urgente. El título no detalla el contenido específico de estas medidas."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Real Decreto-ley 37/2026, de 17 de noviembre, aprueba medidas urgentes en materia de retribuciones del personal al servicio del sector público. (decreto-ley) Esta norma es dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad."
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 37/2026, de 17 de noviembre, por el que se aprueban medidas urgentes en materia de retribuciones del personal al servicio del sector público. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto.

### 24. Sin glosario — Real Decreto-ley 37/2026, de 17 de noviembre, por el que se aprueban medidas urgentes en materia de retribuciones del personal al servicio del sector público.

- Resultado: `ok`; latencia 14.51 s; llamadas 2; bigramas compartidos: 73.1%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 37/2026, de 17 de noviembre, aprueba medidas urgentes en relación con las retribuciones del personal que trabaja en el sector público. (Retribuciones) Este Real Decreto-ley establece estas medidas. Según"
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 37/2026, de 17 de noviembre, aprueba medidas urgentes (retribuciones) en materia de retribuciones del personal al servicio del sector público."
}
```
- Texto mostrado: Según su título, el Real Decreto-ley 37/2026, de 17 de noviembre, aprueba medidas urgentes (retribuciones) en materia de retribuciones del personal al servicio del sector público.

### 25. Con glosario — Real Decreto-ley 38/2026, de 17 de noviembre, por el que se adoptan medidas relativas a los recursos de los sistemas de financiación territorial y medidas fiscales urgentes para evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas.

- Resultado: `ok`; latencia 10.17 s; llamadas 1; bigramas compartidos: 64.6%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 38/2026, de 17 de noviembre, establece medidas relacionadas con los recursos de los sistemas de financiación territorial y adopta medidas fiscales urgentes. El objetivo principal es evitar que el salario mínimo interprofesional de 2027 sea gravado en el Impuesto sobre la Renta de las Personas Físicas."
}
```
- Texto mostrado: Según su título, el Real Decreto-ley 38/2026, de 17 de noviembre, establece medidas relacionadas con los recursos de los sistemas de financiación territorial y adopta medidas fiscales urgentes. El objetivo principal es evitar que el salario mínimo interprofesional de 2027 sea gravado en el Impuesto sobre la Renta de las Personas Físicas.

### 25. Sin glosario — Real Decreto-ley 38/2026, de 17 de noviembre, por el que se adoptan medidas relativas a los recursos de los sistemas de financiación territorial y medidas fiscales urgentes para evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas.

- Resultado: `rechazado`; latencia 18.56 s; llamadas 2; bigramas compartidos: 75.0%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=F, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='Según' (nombre propio o sigla sin respaldo); punto_final: token='sonas Físicas. Según' (falta punto final)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 38/2026, de 17 de noviembre, establece medidas sobre los recursos de los sistemas de financiación territorial y adopta medidas fiscales urgentes. Estas medidas buscan evitar la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Real Decreto-ley 38/2026, de 17 de noviembre, adopta medidas sobre los recursos de los sistemas de financiación territorial y medidas fiscales urgentes. (sistema de financiación territorial) Evita la tributación del salario mínimo interprofesional de 2027 en el Impuesto sobre la Renta de las Personas Físicas. Según"
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 38/2026, de 17 de noviembre, por el que se adoptan medidas relativas a los recursos de los sistemas de financiación territorial y medidas….

### 26. Con glosario — Real Decreto-ley 33/2026, de 10 de noviembre, por el que se adoptan medidas urgentes en respuesta a los daños causados por las inundaciones y otros sucesos acaecidos entre los días 17 y 19 de octubre de 2026, como consecuencia de la Depresión Aislada en Niveles Altos (DANA), denominada Adam.

- Resultado: `rechazado`; latencia 21.79 s; llamadas 2; bigramas compartidos: 76.0%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=F, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: punto_final: token=' 2026. (decreto-ley)' (falta punto final)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 33/2026, de 10 de noviembre, establece medidas urgentes debido a los daños provocados por las inundaciones y sucesos relacionados con la Depresión Aislada en Niveles Altos (DANA) conocida como Adam, que ocurrieron entre el 17 y el 19 de octubre de 2026. Este decreto-ley es una norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Real Decreto-ley 33/2026, de 10 de noviembre, adopta medidas urgentes en respuesta a los daños causados por las inundaciones y otros sucesos relacionados con la Depresión Aislada en Niveles Altos (DANA) denominada Adam, que ocurrieron entre los días 17 y 19 de octubre de 2026. (decreto-ley)"
}
```
- Texto mostrado: Según su título, la norma: Real Decreto-ley 33/2026, de 10 de noviembre, por el que se adoptan medidas urgentes en respuesta a los daños causados por las inundaciones y otros sucesos…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto.

### 26. Sin glosario — Real Decreto-ley 33/2026, de 10 de noviembre, por el que se adoptan medidas urgentes en respuesta a los daños causados por las inundaciones y otros sucesos acaecidos entre los días 17 y 19 de octubre de 2026, como consecuencia de la Depresión Aislada en Niveles Altos (DANA), denominada Adam.

- Resultado: `ok`; latencia 10.02 s; llamadas 1; bigramas compartidos: 50.0%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 33/2026, de 10 de noviembre, establece medidas urgentes debido a los daños provocados por las inundaciones y sucesos relacionados con la Depresión Aislada en Niveles Altos (DANA) conocida como Adam, que ocurrieron entre el 17 y el 19 de octubre de 2026."
}
```
- Texto mostrado: Según su título, el Real Decreto-ley 33/2026, de 10 de noviembre, establece medidas urgentes debido a los daños provocados por las inundaciones y sucesos relacionados con la Depresión Aislada en Niveles Altos (DANA) conocida como Adam, que ocurrieron entre el 17 y el 19 de octubre de 2026.

### 27. Con glosario — Real Decreto-ley 34/2026, de 10 de noviembre, de medidas urgentes para el refuerzo de la seguridad operacional en el transporte ferroviario y la protección social del personal ferroviario.

- Resultado: `ok`; latencia 16.16 s; llamadas 2; bigramas compartidos: 65.5%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 34/2026, de 10 de noviembre, establece medidas urgentes para reforzar la seguridad en el transporte ferroviario y proteger a los trabajadores del sector ferroviario. (Un decreto-ley es una norma urgente dictada por el Gobierno). El texto incluye aspectos de seguridad operacional y protección social. Según"
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Real Decreto-ley 34/2026, de 10 de noviembre, establece medidas urgentes para reforzar la seguridad operacional en el transporte ferroviario (seguridad operacional) y proteger la seguridad social del personal ferroviario."
}
```
- Texto mostrado: Según su título, el Real Decreto-ley 34/2026, de 10 de noviembre, establece medidas urgentes para reforzar la seguridad operacional en el transporte ferroviario (seguridad operacional) y proteger la seguridad social del personal ferroviario.

### 27. Sin glosario — Real Decreto-ley 34/2026, de 10 de noviembre, de medidas urgentes para el refuerzo de la seguridad operacional en el transporte ferroviario y la protección social del personal ferroviario.

- Resultado: `ok`; latencia 6.10 s; llamadas 1; bigramas compartidos: 58.6%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 34/2026, de 10 de noviembre, establece medidas urgentes para mejorar la seguridad en el transporte ferroviario y proteger los derechos del personal ferroviario."
}
```
- Texto mostrado: Según su título, el Real Decreto-ley 34/2026, de 10 de noviembre, establece medidas urgentes para mejorar la seguridad en el transporte ferroviario y proteger los derechos del personal ferroviario.

### 28. Con glosario — Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 34/2026, de 10 de noviembre, de medidas urgentes para el refuerzo de la seguridad operacional en el transporte ferroviario y la protección social del personal ferroviario.

- Resultado: `rechazado`; latencia 19.72 s; llamadas 2; bigramas compartidos: 62.7%
- Controles: json=P, texto=P, solo_fuentes=F, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: solo_fuentes: token='Este' (nombre propio o sigla sin respaldo)
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 34/2026. Este decreto-ley, dictado en circunstancias de extraordinaria y urgente necesidad, se refiere al refuerzo de la seguridad operacional en el transporte ferroviario y la protección social del personal ferroviario (decreto-ley). La resolución implica la decisión del Congreso de mantener el Real Decreto-ley."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, el Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (convalidación: el Congreso decide si se mantiene o se deroga un decreto-ley) del Real Decreto-ley 34/2026. Este decreto-ley, de 10 de noviembre, establece medidas urgentes para la seguridad operacional en el transporte ferroviario y la protección social del personal ferroviario."
}
```
- Texto mostrado: Según su título, la norma: Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley…. decreto-ley: Norma con rango de ley dictada por el Gobierno en circunstancias de extraordinaria y urgente necesidad. El artículo 86 de la Constitución regula su control posterior por el Congreso, sin anticipar el resultado de ningún caso concreto. convalidación: El Congreso decide si se mantiene o se deroga un decreto-ley.

### 28. Sin glosario — Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 34/2026, de 10 de noviembre, de medidas urgentes para el refuerzo de la seguridad operacional en el transporte ferroviario y la protección social del personal ferroviario.

- Resultado: `ok`; latencia 14.89 s; llamadas 2; bigramas compartidos: 51.0%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 34/2026. Este Real Decreto-ley establece medidas urgentes para reforzar la seguridad operacional en el transporte ferroviario y proteger al personal ferroviario. Según"
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 34/2026 (una norma sobre seguridad operacional en el transporte ferroviario y protección social del personal ferroviario)."
}
```
- Texto mostrado: Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 34/2026 (una norma sobre seguridad operacional en el transporte ferroviario y protección social del personal ferroviario).

### 29. Con glosario — Real Decreto-ley 35/2026, de 10 de noviembre, de medidas urgentes para el reconocimiento y protección a las familias monoparentales y otras medidas de apoyo a familias.

- Resultado: `ok`; latencia 7.28 s; llamadas 1; bigramas compartidos: 77.8%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 35/2026, de 10 de noviembre, establece medidas urgentes para el reconocimiento y protección de las familias monoparentales, además de incluir otras medidas de apoyo a familias."
}
```
- Texto mostrado: Según su título, el Real Decreto-ley 35/2026, de 10 de noviembre, establece medidas urgentes para el reconocimiento y protección de las familias monoparentales, además de incluir otras medidas de apoyo a familias.

### 29. Sin glosario — Real Decreto-ley 35/2026, de 10 de noviembre, de medidas urgentes para el reconocimiento y protección a las familias monoparentales y otras medidas de apoyo a familias.

- Resultado: `ok`; latencia 6.02 s; llamadas 1; bigramas compartidos: 66.7%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, el Real Decreto-ley 35/2026, de 10 de noviembre, establece medidas urgentes para reconocer y proteger a las familias monoparentales, además de incluir otras medidas de apoyo a familias."
}
```
- Texto mostrado: Según su título, el Real Decreto-ley 35/2026, de 10 de noviembre, establece medidas urgentes para reconocer y proteger a las familias monoparentales, además de incluir otras medidas de apoyo a familias.

### 30. Con glosario — Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 35/2026, de 10 de noviembre, de medidas urgentes para el reconocimiento y protección a las familias monoparentales y otras medidas de apoyo a familias.

- Resultado: `ok`; latencia 18.28 s; llamadas 2; bigramas compartidos: 46.9%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 35/2026. Este decreto-ley, dictado en circunstancias de extraordinaria y urgente necesidad, establece medidas para el reconocimiento y protección de las familias monoparentales y otras medidas de apoyo a familias. (Un acuerdo de convalidación es la decisión del Congreso de mantener o derogar un decreto-ley)."
}
```
- Salida cruda 2:
```json
{
"explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (convalidación: el Congreso decide si se mantiene o se deroga un decreto-ley) del Real Decreto-ley 35/2026, que incluye medidas para familias monoparentales y otras medidas de apoyo a familias."
}
```
- Texto mostrado: Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación (convalidación: el Congreso decide si se mantiene o se deroga un decreto-ley) del Real Decreto-ley 35/2026, que incluye medidas para familias monoparentales y otras medidas de apoyo a familias.

### 30. Sin glosario — Resolución de 18 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 35/2026, de 10 de noviembre, de medidas urgentes para el reconocimiento y protección a las familias monoparentales y otras medidas de apoyo a familias.

- Resultado: `ok`; latencia 15.51 s; llamadas 2; bigramas compartidos: 57.1%
- Controles: json=P, texto=P, solo_fuentes=P, cifras_fechas=P, referencias=P, lexico=P, terminologia_juridica=P, meta_lenguaje=P, punto_final=P, atribucion=P, tilde_segun=P, no_lo_detalla=P, definiciones_relevantes=P, sin_intencion_ambigua=P, sin_postura=P, referentes_claros=P, sin_recuento=P, acusacion_atribuida=P, forma=P
- Rechazo: Ninguno
- Salida cruda 1:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 35/2026. Este Real Decreto-ley incluye medidas para el reconocimiento y protección de las familias monoparentales, así como otras medidas de apoyo a familias. Según"
}
```
- Salida cruda 2:
```json
{
  "explicacion": "Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 35/2026 (de 10 de noviembre) que incluye medidas para familias monoparentales y otras medidas de apoyo a familias."
}
```
- Texto mostrado: Según su título, la Resolución del Congreso de los Diputados ordena la publicación del Acuerdo de convalidación del Real Decreto-ley 35/2026 (de 10 de noviembre) que incluye medidas para familias monoparentales y otras medidas de apoyo a familias.

## Rúbrica humana (rellenar)

| # | Variante | Fidelidad (1–5) | Claridad (1–5) | Neutralidad (1–5) | Utilidad (1–5) |
|---:|---|---:|---:|---:|---:|
| 1 | Con glosario |  |  |  |  |
| 1 | Sin glosario |  |  |  |  |
| 2 | Con glosario |  |  |  |  |
| 2 | Sin glosario |  |  |  |  |
| 3 | Con glosario |  |  |  |  |
| 3 | Sin glosario |  |  |  |  |
| 4 | Con glosario |  |  |  |  |
| 4 | Sin glosario |  |  |  |  |
| 5 | Con glosario |  |  |  |  |
| 5 | Sin glosario |  |  |  |  |
| 6 | Con glosario |  |  |  |  |
| 6 | Sin glosario |  |  |  |  |
| 7 | Con glosario |  |  |  |  |
| 7 | Sin glosario |  |  |  |  |
| 8 | Con glosario |  |  |  |  |
| 8 | Sin glosario |  |  |  |  |
| 9 | Con glosario |  |  |  |  |
| 9 | Sin glosario |  |  |  |  |
| 10 | Con glosario |  |  |  |  |
| 10 | Sin glosario |  |  |  |  |
| 11 | Con glosario |  |  |  |  |
| 11 | Sin glosario |  |  |  |  |
| 12 | Con glosario |  |  |  |  |
| 12 | Sin glosario |  |  |  |  |
| 13 | Con glosario |  |  |  |  |
| 13 | Sin glosario |  |  |  |  |
| 14 | Con glosario |  |  |  |  |
| 14 | Sin glosario |  |  |  |  |
| 15 | Con glosario |  |  |  |  |
| 15 | Sin glosario |  |  |  |  |
| 16 | Con glosario |  |  |  |  |
| 16 | Sin glosario |  |  |  |  |
| 17 | Con glosario |  |  |  |  |
| 17 | Sin glosario |  |  |  |  |
| 18 | Con glosario |  |  |  |  |
| 18 | Sin glosario |  |  |  |  |
| 19 | Con glosario |  |  |  |  |
| 19 | Sin glosario |  |  |  |  |
| 20 | Con glosario |  |  |  |  |
| 20 | Sin glosario |  |  |  |  |
| 21 | Con glosario |  |  |  |  |
| 21 | Sin glosario |  |  |  |  |
| 22 | Con glosario |  |  |  |  |
| 22 | Sin glosario |  |  |  |  |
| 23 | Con glosario |  |  |  |  |
| 23 | Sin glosario |  |  |  |  |
| 24 | Con glosario |  |  |  |  |
| 24 | Sin glosario |  |  |  |  |
| 25 | Con glosario |  |  |  |  |
| 25 | Sin glosario |  |  |  |  |
| 26 | Con glosario |  |  |  |  |
| 26 | Sin glosario |  |  |  |  |
| 27 | Con glosario |  |  |  |  |
| 27 | Sin glosario |  |  |  |  |
| 28 | Con glosario |  |  |  |  |
| 28 | Sin glosario |  |  |  |  |
| 29 | Con glosario |  |  |  |  |
| 29 | Sin glosario |  |  |  |  |
| 30 | Con glosario |  |  |  |  |
| 30 | Sin glosario |  |  |  |  |

La evaluación automática solo comprueba restricciones de formato y consistencia superficial. No certifica que la explicación sea fiel, clara o útil; se debe contrastar cada variante con el título.
> **Evaluación histórica; no equivale a evaluación humana completada.** Para el estado vigente y contexto técnico, consulta [FUNCIONAMIENTO.md](FUNCIONAMIENTO.md).
