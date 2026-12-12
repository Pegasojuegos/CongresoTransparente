# Funcionamiento de CongresoTransparente

> **Referencia técnica del proyecto.** La fuente de verdad es el código y, para los datos actuales, `transparencia.db`; las descripciones históricas se identifican como documentación.

## Qué es y qué no es

CongresoTransparente es un bot de Telegram escrito en Python. Consulta datos publicados por el Congreso de los Diputados y el BOE, los conserva en SQLite y permite buscar iniciativas, votaciones, resultados de grupo y votos nominales disponibles. También permite seguir normas, recibir avisos y solicitar explicaciones experimentales de títulos generadas localmente. [código: `main.py`, `bot.py`, `scraper.py`, `database.py`]

No sustituye las fuentes oficiales, no emite valoraciones sobre diputados o grupos y no interpreta jurídicamente una norma. La explicación automática parte del título de la iniciativa y un glosario revisado aplicable; no procesa el texto íntegro del BOE. Los resultados se muestran como hechos publicados, con límites cuando falta detalle o la fuente no es accesible. [código: `explicacion_titulos.py`, `presentacion.py`; doc: `README.md`]

## Cómo leer este documento

El documento está dividido por tema para que una persona nueva pueda empezar por el mapa y seguir hasta la operación. Las referencias `[código: archivo:función]`, `[BD]` y `[doc: archivo]` identifican la fuente de las afirmaciones no obvias. Los motivos que no constan como decisión expresa se marcarán **Motivo inferido**.

| Sección | Contenido |
|---|---|
| [Arquitectura, principios y ciclo](funcionamiento/01_arquitectura_y_ciclo.md) | Capas, principios, diagrama de arquitectura, arranque y ciclos habituales. |
| [Fuentes y modelo de datos](funcionamiento/02_fuentes_y_datos.md) | Formatos oficiales, acceso, esquema real, campos, relaciones y migraciones. |
| [Configuración y navegación](funcionamiento/03_configuracion_y_navegacion.md) | Inventarios AST de configuración y callbacks, pantallas y recorridos. |
| [Referencia núcleo: datos y dominio](funcionamiento/04_modulos_nucleo_datos.md) | Acceso, captura, base de datos, referencias, categorías y decisiones. |
| [Referencia núcleo: Telegram y coordinación](funcionamiento/05_modulos_nucleo_telegram.md) | Presentación, teclados, callbacks, bot, arranque y configuración. |
| [Explicaciones locales, legado y pruebas](funcionamiento/06_ia_local_legado_y_pruebas.md) | Pipeline de títulos, worker, legado de resúmenes BOE, scripts, fixtures y tests. |
| [Operación, ADR, continuidad y glosario](funcionamiento/07_operacion_decisiones_y_glosario.md) | Versiones, decisiones, copias, operación, discrepancias y dudas abiertas. |
| [Inventario AST](funcionamiento/08_inventario_ast.md) | Índice verificable de módulos, clases, funciones y fixtures de tests. |

La Fase 4 completa el mapa funcional restante y las guías. El inventario AST en el verificador permite localizar símbolos, y las fichas del núcleo describen cada función pública y privada.

## Estado técnico comprobado para esta entrega

- La base local se abrió en modo solo lectura: `schema_version=10`, 20 tablas, `integrity_check=ok` y cero filas en `foreign_key_check`. [BD]
- En `explicaciones_titulo` hay 404 filas: 202 de versiones históricas (`explicacion-titulos-5` / `glosario-titulos-1`) y 202 de la pareja activa (`explicacion-titulos-7` / `glosario-titulos-2`). La clave única incorpora hash, modelo, versión de prompt y versión de glosario. [BD; código: `database.py:guardar_explicacion_titulo`]
- El prompt activo está identificado como `explicacion-titulos-7`; el JSON de glosario contiene `version: glosario-titulos-2`, que `cargar_glosario()` lee en ejecución (no hay constante Python `GLOSARIO_VERSION`). El código no define `VERIFICADOR_VERSION`; sí están implementados `solo_fuentes`, `referentes_claros` y el límite de 450 caracteres. [código: `explicacion_prompts.py`, `explicacion_titulos.py`; dato local: `data/glosario_titulos.json`]
- `RESUMEN_*` son valores fijos de compatibilidad para el código legado, no variables operativas leídas de `.env`. [código: `config.py`, `resumenes_boe.py`]
- El commit más reciente disponible es `667cf17` (2026-12-12) e incluye la tabla de solicitudes persistentes (v10), el worker y la evaluación pareada. El árbol de trabajo estaba limpio al comenzar la Fase 2. [git: `667cf17`]

## Verificación automatizada de cobertura

`scripts/verificar_documentacion.py` extrae símbolos Python, tablas/columnas SQLite, variables de configuración, callbacks, scripts/argumentos y comandos del bot. Abre la base en URI `mode=ro`; no escribe código, documentación ni datos. `tests/test_documentacion.py` ejecuta la comprobación en el repositorio y exige salida satisfactoria.

Para regenerar en stdout las tablas de configuración y callbacks derivadas del AST, sin escribir archivos:

```bash
.venv/bin/python scripts/verificar_documentacion.py --emitir-inventarios
```

La verificación normal informa de los faltantes y devuelve estado distinto de cero mientras la cobertura no esté completa:

```bash
.venv/bin/python scripts/verificar_documentacion.py
```
