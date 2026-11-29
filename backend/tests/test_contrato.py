"""Contract-first (PA-05, PA-08): el contrato de docs/contratos coincide con el codigo y es OpenAPI 3.1 valido."""

import json
from pathlib import Path

import pytest
from openapi_spec_validator import validate

from api_core.main import crear_app
from tests.test_rbac_estructural import PUBLICAS

CONTRATO = Path(__file__).resolve().parents[2] / "docs" / "contratos" / "openapi.json"


def _generado() -> dict:
    return crear_app().openapi()


def test_el_contrato_versionado_coincide_con_el_codigo():
    esperado = json.dumps(_generado(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert CONTRATO.read_text(encoding="utf-8") == esperado, (
        "docs/contratos/openapi.json desactualizado: ejecute  python scripts/exportar_openapi.py  y revise el diff "
        "(un cambio incompatible exige nueva version mayor de la API)"
    )


def test_openapi_31_valido():
    d = json.loads(CONTRATO.read_text(encoding="utf-8"))
    assert d["openapi"].startswith("3.1")
    validate(d)


def test_operaciones_protegidas_declaran_seguridad_en_el_contrato():
    d = json.loads(CONTRATO.read_text(encoding="utf-8"))
    for ruta, ops in d["paths"].items():
        for metodo, op in ops.items():
            if (metodo.upper(), ruta) not in PUBLICAS:
                assert op.get("security"), f"{metodo.upper()} {ruta} no declara esquema de seguridad"


@pytest.mark.parametrize("codigo", ["401", "403"])
def test_endpoints_de_admin_documentan_errores_en_formato_uniforme(codigo):
    d = json.loads(CONTRATO.read_text(encoding="utf-8"))
    op = d["paths"]["/api/v1/usuarios"]["post"]
    ref = op["responses"][codigo if codigo in op["responses"] else "403"]["content"]["application/json"]["schema"][
        "$ref"
    ]
    assert ref.endswith("/ErrorRespuesta")
