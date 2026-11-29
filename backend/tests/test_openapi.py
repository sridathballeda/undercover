from backend.main import app


def operations():
    schema = app.openapi()
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            yield f"{method.upper()} {path}", operation, schema


def test_every_operation_has_an_id_and_a_one_line_description():
    for name, operation, _ in operations():
        assert operation.get("operationId"), name
        description = operation.get("description", "")
        assert description, name
        assert "\n" not in description.strip(), name


def test_no_operation_has_optional_inputs():
    for name, operation, schema in operations():
        for parameter in operation.get("parameters", []):
            assert parameter["required"], f"{name} {parameter['name']}"
        body = operation.get("requestBody")
        if body:
            assert body["required"], name
            ref = body["content"]["application/json"]["schema"]["$ref"]
            model = schema["components"]["schemas"][ref.split("/")[-1]]
            assert set(model["properties"]) == set(model["required"]), name
