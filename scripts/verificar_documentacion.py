#!/usr/bin/env python3
"""Comprobar cobertura documental con AST y una conexión SQLite de solo lectura."""

from __future__ import annotations

import argparse
import ast
from collections import defaultdict
import os
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
CORE_MODULES = (
    "acceso_congreso.py",
    "scraper.py",
    "database.py",
    "referencias.py",
    "categorias.py",
    "presentacion.py",
    "teclados.py",
    "callbacks.py",
    "bot.py",
    "main.py",
    "decision.py",
    "config.py",
)


def _literal(node: ast.AST) -> object | None:
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError):
        return None


def _module_name(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _python_files() -> list[Path]:
    result: set[Path] = set()
    for folder in ("sources", "scripts", "tests"):
        result.update((ROOT / folder).rglob("*.py"))
    result.update(path for path in ROOT.glob("*.py") if path.is_file())
    return sorted(path for path in result if "__pycache__" not in path.parts)


def _ast_symbols(path: Path) -> tuple[set[str], set[str], set[str]]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    module = _module_name(path)
    modules = {module}
    classes: set[str] = set()
    functions: set[str] = set()

    def visit(body: list[ast.stmt], parents: tuple[str, ...] = ()) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                qualified = ".".join((*parents, node.name))
                classes.add(f"{module}:{qualified}")
                visit(node.body, (*parents, node.name))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified = ".".join((*parents, node.name))
                functions.add(f"{module}:{qualified}")
                visit(node.body, (*parents, node.name))
            elif isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
                visit(node.body, parents)
                visit(getattr(node, "orelse", []), parents)
            elif isinstance(node, ast.Try):
                visit(node.body, parents)
                visit(node.orelse, parents)
                visit(node.finalbody, parents)
                for handler in node.handlers:
                    visit(handler.body, parents)

    visit(tree.body)
    return modules, classes, functions


def _database_schema(db_path: Path) -> dict[str, set[str]]:
    if not db_path.is_file():
        raise FileNotFoundError(f"No existe la base de datos: {db_path}")
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return {
            table: {
                row[1]
                for row in connection.execute(f'PRAGMA table_info("{table}")')
            }
            for (table,) in tables
        }


def _config_variables() -> set[str]:
    path = ROOT / "config.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        names.update(
            target.id
            for target in targets
            if isinstance(target, ast.Name) and target.id.isupper()
        )
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        if isinstance(node.func, ast.Attribute) and node.func.attr == "getenv":
            name = _literal(node.args[0])
            if isinstance(name, str):
                names.add(name)
        elif (
            isinstance(node.func, ast.Name)
            and node.func.id in {"_positive_number", "_boolean"}
        ):
            name = _literal(node.args[0])
            if isinstance(name, str):
                names.add(name)
    return names


def _callback_patterns() -> list[tuple[str, str]]:
    path = ROOT / "callbacks.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_CALLBACK_PATTERNS"
            and isinstance(node.value, (ast.Tuple, ast.List))
        ):
            patterns: list[tuple[str, str]] = []
            for item in node.value.elts:
                if not isinstance(item, (ast.Tuple, ast.List)) or len(item.elts) != 2:
                    continue
                action = _literal(item.elts[0])
                compiled = item.elts[1]
                if not isinstance(compiled, ast.Call) or not compiled.args:
                    continue
                pattern = _literal(compiled.args[0])
                if isinstance(action, str) and isinstance(pattern, str):
                    patterns.append((action, pattern))
            return patterns
    raise ValueError("No se encontró _CALLBACK_PATTERNS en callbacks.py")


def _script_arguments(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    arguments: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_argument"
            and node.args
        ):
            argument = _literal(node.args[0])
            if isinstance(argument, str) and argument.startswith("-"):
                arguments.add(argument)
    return arguments


def _bot_commands() -> set[str]:
    path = ROOT / "bot.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    commands: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        if not (
            isinstance(function, ast.Name) and function.id == "CommandHandler"
        ) and not (
            isinstance(function, ast.Attribute) and function.attr == "CommandHandler"
        ):
            continue
        if node.args:
            command = _literal(node.args[0])
            if isinstance(command, str):
                commands.add(f"/{command}")
    return commands


def _documented_columns(markdown: str, tables: set[str]) -> set[str]:
    documented: set[str] = set()
    current_table: str | None = None
    table_lookup = {table.lower(): table for table in tables}
    for line in markdown.splitlines():
        if not line.startswith("|"):
            current_table = None
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 2:
            continue
        for token in re.findall(r"`([^`]+)`", cells[0]):
            candidate = token.split("/", 1)[0].strip().lower()
            if candidate in table_lookup:
                current_table = table_lookup[candidate]
                break
        if current_table is None:
            continue
        for token in re.findall(r"`([^`]+)`", cells[1]):
            column = re.match(r"[a-z_][a-z0-9_]*", token.strip(), re.IGNORECASE)
            if column:
                documented.add(f"{current_table}.{column.group(0)}")
    return documented


def _documented_symbol_inventory(markdown: str) -> set[str]:
    documented: set[str] = set()
    for line in markdown.splitlines():
        match = re.match(r"^\s*([A-Za-z0-9_./-]+\.py):\s*(.+)$", line)
        if match is None:
            continue
        module, names = match.groups()
        for name in names.split(","):
            qualified = name.strip()
            if qualified:
                documented.add(f"{module}:{qualified}")
    return documented


def _markdown() -> str:
    files = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in files
        if path.is_file()
    )


def _callback_prefix(pattern: str) -> str:
    prefix = []
    for character in pattern:
        if character in r"()[]{}.*+?|\\":
            break
        prefix.append(character)
    return "".join(prefix).rstrip("^$")


def _emit_inventories() -> None:
    """Print AST-derived config and callback tables; this command never writes files."""
    config_path = ROOT / "config.py"
    tree = ast.parse(config_path.read_text(encoding="utf-8"))
    assignments: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name) and target.id.isupper():
                assignments[target.id] = node.value

    readers: dict[str, set[str]] = defaultdict(set)
    config_names = _config_variables()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Load)
            and node.id in config_names
        ):
            readers[node.id].add("config.py")
    for path in _python_files():
        module_tree = ast.parse(path.read_text(encoding="utf-8"))
        aliases: dict[str, str] = {}
        for node in ast.walk(module_tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "config":
                        aliases[alias.asname or "config"] = "config"
            elif isinstance(node, ast.ImportFrom) and node.module == "config":
                for alias in node.names:
                    aliases[alias.asname or alias.name] = alias.name
        for node in ast.walk(module_tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and aliases.get(node.value.id) == "config"
            ):
                readers[node.attr].add(_module_name(path))
            elif (
                isinstance(node, ast.Name)
                and isinstance(node.ctx, ast.Load)
                and node.id in aliases
            ):
                imported_name = aliases[node.id]
                if imported_name != "config":
                    readers[imported_name].add(_module_name(path))
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "getattr"
                and len(node.args) >= 2
                and isinstance(node.args[0], ast.Name)
                and aliases.get(node.args[0].id) == "config"
            ):
                attribute = _literal(node.args[1])
                if isinstance(attribute, str):
                    readers[attribute].add(_module_name(path))

    print("### Variables y constantes de config.py (AST)")
    print("| Nombre | Tipo inferido | Valor/expresión por defecto | Lectores por módulo |")
    print("|---|---|---|---|")
    for name in sorted(_config_variables()):
        value = assignments.get(name)
        expression = ast.unparse(value) if value is not None else "definida indirectamente"
        inferred = "texto/mixto"
        if value is not None:
            calls = {
                node.func.id
                for node in ast.walk(value)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            }
            if isinstance(value, ast.Constant) and isinstance(value.value, bool):
                inferred = "booleano"
            elif isinstance(value, ast.Constant) and isinstance(value.value, int):
                inferred = "entero"
            elif isinstance(value, ast.Constant) and isinstance(value.value, float):
                inferred = "real"
            elif isinstance(value, ast.Constant) and isinstance(value.value, str):
                inferred = "texto"
            elif "Path" in calls:
                inferred = "Path"
            elif "_boolean" in calls or isinstance(value, ast.Constant) and isinstance(value.value, bool):
                inferred = "booleano"
            elif "_positive_number" in calls or "int" in calls or "float" in calls:
                inferred = "numérico"
            elif isinstance(value, ast.Constant) and value.value is None:
                inferred = "opcional"
        found_readers = sorted(readers.get(name, set()))
        if found_readers:
            reader_text = ", ".join(found_readers)
        elif name.startswith("RESUMEN_"):
            reader_text = "sin lector activo detectado (constante legacy)"
        elif name in assignments:
            reader_text = "config.py (lectura/definición)"
        else:
            reader_text = "config.py (entorno)"
        print(f"| `{name}` | {inferred} | `{expression}` | `{reader_text}` |")

    print("\n### Callbacks (AST)")
    print("| Acción | Patrón validado | Prefijo literal |")
    print("|---|---|---|")
    for action, pattern in _callback_patterns():
        print(f"| `{action}` | `{pattern}` | `{_callback_prefix(pattern)}` |")


def _check(db_path: Path) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    markdown = _markdown().replace(r"\|", "|")
    documented_symbols = _documented_symbol_inventory(markdown)
    expected: dict[str, set[str]] = defaultdict(set)
    missing: dict[str, set[str]] = defaultdict(set)

    for path in _python_files():
        modules, classes, functions = _ast_symbols(path)
        expected["módulos"].update(modules)
        expected["clases"].update(classes)
        expected["funciones"].update(functions)
    schema = _database_schema(db_path)
    expected["tablas"].update(schema)
    expected["columnas"].update(
        f"{table}.{column}" for table, columns in schema.items() for column in columns
    )
    expected["configuración"].update(_config_variables())

    for action, pattern in _callback_patterns():
        expected["acciones de callback"].add(action)
        expected["patrones de callback"].add(pattern)
        expected["prefijos de callback"].add(_callback_prefix(pattern))
    for path in sorted((ROOT / "scripts").glob("*.py")):
        script = _module_name(path)
        expected["scripts"].add(script)
        expected["argumentos de scripts"].update(
            f"{script} {argument}" for argument in _script_arguments(path)
        )
    navigator_test = ROOT / "probar_navegador.py"
    if navigator_test.is_file():
        script = _module_name(navigator_test)
        expected["scripts"].add(script)
        expected["argumentos de scripts"].update(
            f"{script} {argument}" for argument in _script_arguments(navigator_test)
        )
    expected["comandos del bot"].update(_bot_commands())

    documented_columns = _documented_columns(markdown, set(schema))
    for category, items in expected.items():
        for item in items:
            # Qualified Python symbols and CLI arguments must be documented literally.
            if (
                item not in documented_columns
                if category == "columnas"
                else item not in markdown
                and not (
                    category in {"clases", "funciones"}
                    and item in documented_symbols
                )
            ):
                missing[category].add(item)
    return expected, missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.environ.get("DB_PATH", "transparencia.db")),
        help="Ruta de la base local que se inspecciona en modo de solo lectura.",
    )
    parser.add_argument(
        "--emitir-inventarios",
        action="store_true",
        help="Imprime tablas derivadas con AST; no modifica documentación ni datos.",
    )
    args = parser.parse_args(argv)
    if args.emitir_inventarios:
        _emit_inventories()
    try:
        expected, missing = _check(args.db)
    except (OSError, sqlite3.Error, SyntaxError, ValueError) as exc:
        print(f"ERROR: no se pudo comprobar la documentación: {exc}", file=sys.stderr)
        return 2

    total = sum(len(items) for items in expected.values())
    absent = sum(len(items) for items in missing.values())
    covered = total - absent
    print(f"Cobertura documental: {covered}/{total} elementos ({covered / total:.1%})")
    markdown = _markdown()
    core_symbols = {
        symbol
        for category in ("clases", "funciones")
        for symbol in expected.get(category, set())
        if symbol.split(":", 1)[0] in CORE_MODULES
    }
    core_missing = {
        symbol
        for category in ("clases", "funciones")
        for symbol in missing.get(category, set())
        if symbol.split(":", 1)[0] in CORE_MODULES
    }
    core_covered = len(core_symbols) - len(core_missing)
    print(
        "Cobertura de símbolos del núcleo: "
        f"{core_covered}/{len(core_symbols)} "
        f"({core_covered / len(core_symbols):.1%})"
    )
    for module in CORE_MODULES:
        symbols = {
            symbol for symbol in core_symbols if symbol.startswith(f"{module}:")
        }
        absent_module = {
            symbol for symbol in core_missing if symbol.startswith(f"{module}:")
        }
        if symbols:
            percentage = (len(symbols) - len(absent_module)) / len(symbols)
            print(
                f"  {module}: {len(symbols) - len(absent_module)}/"
                f"{len(symbols)} ({percentage:.1%})"
            )
    if not absent:
        print("OK: cobertura completa.")
        return 0
    print(f"FALTAN {absent} elementos:")
    for category in sorted(missing):
        items = sorted(missing[category])
        if items:
            print(f"- {category}: {len(items)}")
            for item in items:
                print(f"  - {item}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
