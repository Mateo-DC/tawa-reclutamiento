"""SV-01: clientes (RF-01). Integracion con PostgreSQL real."""

import json
import uuid

import pytest

from api_core.core.validaciones import digito_verificador_ruc
from tests.pg_util import URL_ADMIN

pytestmark = [pytest.mark.integracion, pytest.mark.skipif(not URL_ADMIN, reason="sin TAWA_TEST_PG_URL")]


def ruc(n: int) -> str:
    base = f"2012{n:06d}"
    return base + digito_verificador_ruc(base)


def cuerpo(n: int = 1, **kw):
    return {"razon_social": f"Empresa {n} SAC", "ruc": ruc(n), **kw}


async def test_admin_y_reclutador_crean_clientes(api):
    _, adm = await api.admin()
    _, rec, _ = await api.rec("r@tawa.pe")
    for tok, n in ((adm, 1), (rec, 2)):
        r = await api.req("POST", "/clientes", tok, json=cuerpo(n, contacto="Compras - 999111222"))
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["ruc"] == ruc(n) and d["activo"] is True and d["contacto"] == "Compras - 999111222"
    assert await api.acciones("cliente_creado") == 2


async def test_ruc_invalido_duplicado_y_campos_extra(api):
    _, adm = await api.admin()
    assert (await api.req("POST", "/clientes", adm, json={**cuerpo(1), "ruc": "20100070971"})).status_code == 422
    assert (await api.req("POST", "/clientes", adm, json={**cuerpo(1), "activo": False})).status_code == 422
    assert (await api.req("POST", "/clientes", adm, json=cuerpo(1))).status_code == 201
    dup = await api.req("POST", "/clientes", adm, json={**cuerpo(1), "razon_social": "Otra razon SA"})
    assert dup.status_code == 409 and dup.json()["codigo"] == "RUC_EXISTENTE"
    assert (await api.sql("SELECT count(*) AS n FROM cliente"))[0]["n"] == 1


async def test_el_rol_cliente_no_gestiona_clientes(api):
    emp = await api.empresa()
    tok = await api.usuario_cliente("c@x.pe", emp)
    assert (await api.req("POST", "/clientes", tok, json=cuerpo(1))).status_code == 403
    assert (await api.req("PATCH", f"/clientes/{emp}", tok, json={"contacto": "x"})).status_code == 403
    assert await api.acciones("acceso_denegado") == 2


async def test_listado_aislado_por_cliente(api):
    _, adm = await api.admin()
    a, b, c = await api.empresa("Empresa A"), await api.empresa("Empresa B"), await api.empresa("Empresa C")
    tok_a = await api.usuario_cliente("ua@x.pe", a)
    todos = (await api.req("GET", "/clientes", adm)).json()["items"]
    assert {i["id_cliente"] for i in todos} == {str(a), str(b), str(c)}
    propios = (await api.req("GET", "/clientes", tok_a)).json()["items"]
    assert [i["id_cliente"] for i in propios] == [str(a)]
    # filtros que intentan ampliar el alcance no lo logran
    assert [
        i["id_cliente"] for i in (await api.req("GET", "/clientes", tok_a, params={"q": "Empresa"})).json()["items"]
    ] == [str(a)]
    assert (await api.req("GET", f"/clientes/{a}", tok_a)).status_code == 200
    ajeno = await api.req("GET", f"/clientes/{b}", tok_a)
    inexistente = await api.req("GET", f"/clientes/{uuid.uuid4()}", tok_a)
    assert ajeno.status_code == inexistente.status_code == 404
    assert ajeno.json() == inexistente.json()  # no se revela si existe


async def test_busqueda_escapa_comodines_y_pagina_por_cursor(api):
    _, adm = await api.admin()
    for i, nombre in enumerate(["100% Peru SAC", "Alfa SAC", "Beta SAC", "Gamma_SAC", "Delta SAC", "Epsilon SAC"]):
        await api.req("POST", "/clientes", adm, json={"razon_social": nombre, "ruc": ruc(i + 10)})
    r = (await api.req("GET", "/clientes", adm, params={"q": "100%"})).json()["items"]
    assert [i["razon_social"] for i in r] == ["100% Peru SAC"]  # '%' no actua como comodin
    r = (await api.req("GET", "/clientes", adm, params={"q": "a_s"})).json()["items"]
    assert [i["razon_social"] for i in r] == ["Gamma_SAC"]  # '_' tampoco
    vistos, cursor = [], None
    while True:
        d = (
            await api.req("GET", "/clientes", adm, params={"limite": 2, **({"cursor": cursor} if cursor else {})})
        ).json()
        vistos += [i["razon_social"] for i in d["items"]]
        cursor = d["siguiente_cursor"]
        if not cursor:
            break
    assert vistos == sorted(vistos) and len(vistos) == len(set(vistos)) == 6
    assert (await api.req("GET", "/clientes", adm, params={"cursor": "basura"})).status_code == 422
    assert (await api.req("GET", "/clientes", adm, params={"limite": 101})).status_code == 422


async def test_actualizar_cliente(api):
    _, adm = await api.admin()
    _, rec, _ = await api.rec("r@tawa.pe")
    idc = (await api.req("POST", "/clientes", adm, json=cuerpo(1))).json()["id_cliente"]
    r = await api.req("PATCH", f"/clientes/{idc}", rec, json={"razon_social": "Nuevo Nombre SA", "contacto": "otro"})
    assert r.status_code == 200 and r.json()["razon_social"] == "Nuevo Nombre SA"
    # reclutador no puede activar/desactivar
    assert (await api.req("PATCH", f"/clientes/{idc}", rec, json={"activo": False})).status_code == 403
    d = await api.req("PATCH", f"/clientes/{idc}", adm, json={"activo": False})
    assert d.status_code == 200 and d.json()["activo"] is False
    assert (await api.req("PATCH", f"/clientes/{idc}", adm, json={"razon_social": None})).status_code == 422
    assert (await api.req("PATCH", f"/clientes/{idc}", adm, json={})).status_code == 422
    assert (await api.req("PATCH", f"/clientes/{idc}", adm, json={"ruc": ruc(2)})).status_code == 422  # RUC inmutable
    assert (await api.req("PATCH", f"/clientes/{uuid.uuid4()}", adm, json={"contacto": "x"})).status_code == 404
    ev = await api.sql("SELECT detalle FROM auditoria WHERE accion='cliente_actualizado' ORDER BY id_evento")
    assert json.loads(ev[0]["detalle"]) == {"campos": ["contacto", "razon_social"]}  # solo nombres de campos
