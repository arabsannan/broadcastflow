"""
Generate the frontend's API types from the backend's OpenAPI schema (D2).

    python scripts/generate_ts_types.py           # write the file
    python scripts/generate_ts_types.py --check   # exit 1 if it is out of date

Run from backend/. The output, frontend/src/types/api.gen.ts, must never be
edited by hand; CI fails if it doesn't match the schemas.

The converter covers what this API uses (objects, string enums, arrays,
nullable values, string-keyed maps, $refs) and fails loudly on anything
else rather than guessing.
"""

import argparse
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
OUTPUT = BACKEND_DIR.parent / "frontend" / "src" / "types" / "api.gen.ts"

HEADER = """\
// GENERATED FILE - do not edit by hand.
// Source: the backend's Pydantic schemas (backend/app/models/schemas.py).
// Regenerate from backend/: python scripts/generate_ts_types.py
"""

_PRIMITIVES = {"string": "string", "integer": "number", "number": "number", "boolean": "boolean"}

Schema = dict[str, Any]


class UnsupportedSchemaError(ValueError):
    pass


def ts_type(schema: Schema) -> str:
    """The TypeScript type for one JSON-schema node."""
    if "$ref" in schema:
        return str(schema["$ref"]).rsplit("/", 1)[-1]
    if "anyOf" in schema:
        options = [ts_type(option) for option in schema["anyOf"]]
        return " | ".join(dict.fromkeys(options))
    if "enum" in schema:
        return " | ".join(_literal(value) for value in schema["enum"])
    kind = schema.get("type")
    if kind is None:
        return "unknown"  # no constraints: any JSON value
    if kind == "null":
        return "null"
    if kind in _PRIMITIVES:
        return _PRIMITIVES[kind]
    if kind == "array":
        item = ts_type(schema.get("items", {}))
        return f"({item})[]" if " " in item else f"{item}[]"
    if kind == "object":
        extra = schema.get("additionalProperties")
        if isinstance(extra, dict) and not schema.get("properties"):
            return f"Record<string, {ts_type(extra)}>"
        if "properties" in schema:
            return _object_body(schema, indent="")
        return "Record<string, unknown>"
    raise UnsupportedSchemaError(f"Unsupported schema: {schema}")


def _literal(value: object) -> str:
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    raise UnsupportedSchemaError(f"Unsupported enum value: {value!r}")


def _object_body(schema: Schema, indent: str) -> str:
    required = set(schema.get("required", []))
    lines = ["{"]
    for name, prop in schema.get("properties", {}).items():
        optional = "" if name in required else "?"
        lines.append(f"{indent}  {name}{optional}: {ts_type(prop)};")
    lines.append(f"{indent}}}")
    return "\n".join(lines)


def render(components: dict[str, Schema]) -> str:
    """Every component schema as an exported interface or type alias."""
    blocks = [HEADER]
    for name in sorted(components):
        schema = components[name]
        if schema.get("type") == "object" and "properties" in schema:
            blocks.append(f"export interface {name} {_object_body(schema, indent='')}\n")
        else:
            blocks.append(f"export type {name} = {ts_type(schema)};\n")
    return "\n".join(blocks)


def current_output() -> str:
    sys.path.insert(0, str(BACKEND_DIR))
    from app.main import app  # imported here so the converter is testable alone

    return render(app.openapi()["components"]["schemas"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the file is out of date")
    args = parser.parse_args(argv)

    expected = current_output()
    if args.check:
        actual = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if actual.replace("\r\n", "\n") != expected:
            print(f"{OUTPUT} is out of date. Run: python scripts/generate_ts_types.py")
            return 1
        print("Frontend API types are up to date.")
        return 0
    OUTPUT.write_text(expected, encoding="utf-8", newline="\n")
    print(f"Wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
