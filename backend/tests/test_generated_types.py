"""D2: frontend API types are generated from the schemas and kept current."""

import pytest

from scripts import generate_ts_types as gen


@pytest.mark.parametrize(
    ("schema", "expected"),
    [
        ({"type": "string"}, "string"),
        ({"type": "integer"}, "number"),
        ({"type": "boolean"}, "boolean"),
        ({"type": "string", "format": "date-time"}, "string"),
        ({"$ref": "#/components/schemas/Contact"}, "Contact"),
        ({"anyOf": [{"type": "string"}, {"type": "null"}]}, "string | null"),
        ({"enum": ["a", 'say "hi"']}, '"a" | "say \\"hi\\""'),
        ({"type": "array", "items": {"$ref": "#/x/Recipient"}}, "Recipient[]"),
        (
            {"type": "array", "items": {"anyOf": [{"type": "string"}, {"type": "integer"}]}},
            "(string | number)[]",
        ),
        ({"type": "object", "additionalProperties": {"type": "integer"}}, "Record<string, number>"),
        ({"type": "object"}, "Record<string, unknown>"),
        ({}, "unknown"),
    ],
)
def test_schema_nodes_convert_to_typescript(schema, expected):
    assert gen.ts_type(schema) == expected


def test_required_and_optional_properties():
    schema = {
        "type": "object",
        "properties": {"id": {"type": "string"}, "note": {"type": "string"}},
        "required": ["id"],
    }

    assert gen.render({"Thing": schema}).endswith(
        "export interface Thing {\n  id: string;\n  note?: string;\n}\n"
    )


def test_unsupported_schemas_fail_loudly():
    with pytest.raises(gen.UnsupportedSchemaError):
        gen.ts_type({"type": "tuple"})


def test_response_fields_with_defaults_are_required():
    """`unconfirmed` has a default but is always sent, so it must not be optional."""
    output = gen.current_output()

    assert "  unconfirmed: number;" in output
    assert "  name?: string | null;" in output  # request field with a default stays optional


def test_committed_frontend_types_are_current():
    assert gen.main(["--check"]) == 0, "Run: python scripts/generate_ts_types.py"
