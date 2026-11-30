"""SV-01: vacantes (RF-01, PN-01). Integracion con PostgreSQL real."""

import asyncio
import json
import uuid

import asyncpg
import pytest

from tests.pg_util import URL_ADMIN

pytestmark = [pytest.mark.integracion, pytest.mark.skipif(not URL_ADMIN, reason="sin TAWA_TEST_PG_URL")]
DESC = "Descripcion suficientemente larga para publicar la vacante."


async def escenario(api):
    """Admin, dos reclutadores (A y B), dos empresas (X, Y) y un usuario cliente por empresa."""
    _, adm = await api.admin()
    ra, ta, _ = await api.rec("a@tawa.pe", "Reclutadora A")
    rb, tb, _ = await api.rec("b@tawa.pe", "Reclutador B")
    x, y = await api.empresa("Empresa X"), await api.empresa("Empresa Y")
    return {
        "adm": adm,
        "ra": ra,
        "ta": ta,
        "rb": rb,
        "tb": tb,
        "x": x,
        "y": y,
        "cx": await api.usuario_cliente("cx@x.pe", x),
        "cy": await api.usuario_cliente("cy@y.pe", y),
    }


# ------------------------------------------------------------------ crear


async def test_reclutador_crea_vacante_asignada_a_si_mismo(api):
    e = await escenario(api)
    v = await api.vacante(e["ta"], e["x"], descripcion=DESC, ubicacion="Lima", numero_posiciones=3)
    assert v["estado"] == "borrador" and v["version"] == 1 and v["total_postulaciones"] == 0
    assert v["id_reclutador"] == str(e["ra"]) and v["reclutador"] == "Reclutadora A" and v["cliente"] == "Empresa X"
    assert v["numero_posiciones"] == 3 and v["fecha_publicacion"] is None and v["fecha_cierre"] is None
    assert await api.acciones("vacante_creada") == 1


async def test_admin_debe_indicar_reclutador_y_solo_el_admin_asigna_a_otro(api):
    e = await escenario(api)
    base = {"id_cliente": str(e["x"]), "cargo": "Contador"}
    r = await api.req("POST", "/vacantes", e["adm"], json=base)
    assert r.status_code == 422 and r.json()["codigo"] == "RECLUTADOR_REQUERIDO"
    r = await api.req("POST", "/vacantes", e["adm"], json={**base, "id_reclutador": str(e["rb"])})
    assert r.status_code == 201 and r.json()["id_reclutador"] == str(e["rb"])
    # un reclutador no puede asignarsela a otro; indicar el propio id si esta permitido
    assert (
        await api.req("POST", "/vacantes", e["ta"], json={**base, "id_reclutador": str(e["rb"])})
    ).status_code == 403
    assert (
        await api.req("POST", "/vacantes", e["ta"], json={**base, "id_reclutador": str(e["ra"])})
    ).status_code == 201


async def test_crear_valida_cliente_y_reclutador(api):
    e = await escenario(api)
    ok = {"id_cliente": str(e["x"]), "cargo": "Contador", "id_reclutador": str(e["ra"])}
    r = await api.req("POST", "/vacantes", e["adm"], json={**ok, "id_cliente": str(uuid.uuid4())})
    assert r.status_code == 404 and r.json()["codigo"] == "CLIENTE_NO_ENCONTRADO"
    await api.sql("UPDATE cliente SET activo = false WHERE id_cliente = $1", e["x"])
    r = await api.req("POST", "/vacantes", e["adm"], json=ok)
    assert r.status_code == 409 and r.json()["codigo"] == "CLIENTE_INACTIVO"
    r = await api.req(
        "POST", "/vacantes", e["adm"], json={**ok, "id_cliente": str(e["y"]), "id_reclutador": str(uuid.uuid4())}
    )
    assert r.status_code == 422 and r.json()["codigo"] == "RECLUTADOR_NO_ENCONTRADO"
    await api.sql("UPDATE usuario SET activo = false WHERE correo = 'b@tawa.pe'")
    r = await api.req(
        "POST", "/vacantes", e["adm"], json={**ok, "id_cliente": str(e["y"]), "id_reclutador": str(e["rb"])}
    )
    assert r.status_code == 409 and r.json()["codigo"] == "RECLUTADOR_INACTIVO"
    assert (await api.sql("SELECT count(*) AS n FROM vacante"))[0]["n"] == 0


@pytest.mark.parametrize(
    "malo", [{"numero_posiciones": 0}, {"cargo": "ab"}, {"descripcion": "x" * 10001}, {"extra": 1}]
)
async def test_crear_rechaza_datos_invalidos(api, malo):
    e = await escenario(api)
    r = await api.req("POST", "/vacantes", e["ta"], json={"id_cliente": str(e["x"]), "cargo": "Contador", **malo})
    assert r.status_code == 422


async def test_el_rol_cliente_no_puede_modificar_vacantes(api):
    e = await escenario(api)
    v = await api.vacante_publicada(e["ta"], e["x"])
    vid = v["id_vacante"]
    llamadas = [
        ("POST", "/vacantes", {"id_cliente": str(e["x"]), "cargo": "Contador"}),
        ("PATCH", f"/vacantes/{vid}", {"version": 2, "cargo": "Hackeado"}),
        ("POST", f"/vacantes/{vid}/publicar", None),
        ("POST", f"/vacantes/{vid}/retirar", None),
        ("POST", f"/vacantes/{vid}/cerrar", {"motivo": "no corresponde"}),
    ]
    for metodo, ruta, js in llamadas:
        r = await api.req(metodo, ruta, e["cx"], json=js)
        assert r.status_code == 403, (metodo, ruta)
    assert (await api.req("GET", f"/vacantes/{vid}", e["adm"])).json()["cargo"] == "Analista de Datos"


# ------------------------------------------------------------------ editar (concurrencia optimista)


async def test_editar_exige_version_vigente(api):
    e = await escenario(api)
    v = await api.vacante(e["ta"], e["x"])
    vid = v["id_vacante"]
    r = await api.req(
        "PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 1, "cargo": "Contador Senior", "ubicacion": "Cusco"}
    )
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["cargo"] == "Contador Senior"
    viejo = await api.req("PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 1, "cargo": "Pisado"})
    assert viejo.status_code == 409 and viejo.json()["codigo"] == "VERSION_DESACTUALIZADA"
    assert viejo.json()["detalle"] == {"version_actual": 2}
    assert (await api.req("GET", f"/vacantes/{vid}", e["ta"])).json()["cargo"] == "Contador Senior"
    assert (
        await api.req("PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 2})
    ).status_code == 422  # nada que cambiar
    assert (await api.req("PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 2, "cargo": None})).status_code == 422
    assert (
        await api.req("PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 2, "id_cliente": str(e["y"])})
    ).status_code == 422
    ev = await api.sql("SELECT detalle FROM auditoria WHERE accion='vacante_actualizada'")
    assert json.loads(ev[0]["detalle"]) == {"campos": ["cargo", "ubicacion"]}


async def test_dos_ediciones_simultaneas_solo_una_gana(api):
    e = await escenario(api)
    vid = (await api.vacante(e["ta"], e["x"]))["id_vacante"]
    rs = await asyncio.gather(
        *[api.req("PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 1, "cargo": f"Cargo {i}"}) for i in range(2)]
    )
    assert sorted(r.status_code for r in rs) == [200, 409]
    assert (await api.req("GET", f"/vacantes/{vid}", e["ta"])).json()["version"] == 2


async def test_la_edicion_espera_al_bloqueo_y_no_pisa_cambios_ajenos(api):
    """Determinista: otra transaccion modifica la vacante mientras el PATCH (version 1) esta en curso.
    Con SELECT ... FOR UPDATE el PATCH espera, ve la version 2 y responde 409; sin el, pisaria el cambio ajeno."""
    e = await escenario(api)
    vid = uuid.UUID((await api.vacante(e["ta"], e["x"]))["id_vacante"])
    con = await asyncpg.connect(api.url)
    try:
        tx = con.transaction()
        await tx.start()
        await con.execute("UPDATE vacante SET cargo='Cambiado por otro', version=2 WHERE id_vacante=$1", vid)
        tarea = asyncio.create_task(api.req("PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 1, "cargo": "Mio"}))
        await asyncio.sleep(1.0)
        assert not tarea.done(), "el PATCH no espero al bloqueo de la fila"
        await tx.commit()
        r = await asyncio.wait_for(tarea, 10)
    finally:
        await con.close()
    assert r.status_code == 409 and r.json()["detalle"] == {"version_actual": 2}
    assert (await api.sql("SELECT cargo FROM vacante WHERE id_vacante=$1", vid))[0]["cargo"] == "Cambiado por otro"


async def test_reasignar_reclutador_solo_admin_y_cambia_la_visibilidad(api):
    e = await escenario(api)
    vid = (await api.vacante(e["ta"], e["x"]))["id_vacante"]
    r = await api.req("PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 1, "id_reclutador": str(e["rb"])})
    assert r.status_code == 403
    assert (await api.req("GET", f"/vacantes/{vid}", e["tb"])).status_code == 404  # B aun no la ve
    r = await api.req("PATCH", f"/vacantes/{vid}", e["adm"], json={"version": 1, "id_reclutador": str(e["rb"])})
    assert r.status_code == 200 and r.json()["reclutador"] == "Reclutador B"
    assert (await api.req("GET", f"/vacantes/{vid}", e["tb"])).status_code == 200
    assert (await api.req("GET", f"/vacantes/{vid}", e["ta"])).status_code == 404  # A la pierde
    assert (
        await api.req("PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 2, "cargo": "Intruso"})
    ).status_code == 404
    assert (
        await api.req("PATCH", f"/vacantes/{vid}", e["adm"], json={"version": 2, "id_reclutador": None})
    ).status_code == 422
    assert await api.acciones("vacante_reasignada") == 1


# ------------------------------------------------------------------ publicar / retirar / cerrar


async def test_publicar_valida_datos_obligatorios(api):
    e = await escenario(api)
    vid = (await api.vacante(e["ta"], e["x"]))["id_vacante"]
    r = await api.req("POST", f"/vacantes/{vid}/publicar", e["ta"])
    assert r.status_code == 422 and r.json()["codigo"] == "VACANTE_INCOMPLETA"
    assert r.json()["detalle"] == {"faltantes": ["descripcion", "ubicacion"]}
    await api.req(
        "PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 1, "descripcion": "corta", "ubicacion": "Lima"}
    )
    r = await api.req("POST", f"/vacantes/{vid}/publicar", e["ta"])
    assert r.json()["detalle"] == {"faltantes": ["descripcion"]}  # minimo de 30 caracteres
    await api.req("PATCH", f"/vacantes/{vid}", e["ta"], json={"version": 2, "descripcion": DESC})
    r = await api.req("POST", f"/vacantes/{vid}/publicar", e["ta"])
    assert r.status_code == 200 and r.json()["estado"] == "publicada" and r.json()["fecha_publicacion"] is not None
    assert r.json()["version"] == 4


async def test_publicar_rechaza_estado_cliente_inactivo_y_ajenos(api):
    e = await escenario(api)
    v = await api.vacante_publicada(e["ta"], e["x"])
    r = await api.req("POST", f"/vacantes/{v['id_vacante']}/publicar", e["ta"])  # ya publicada
    assert r.status_code == 409 and r.json()["codigo"] == "TRANSICION_INVALIDA"
    borrador = (await api.vacante(e["ta"], e["x"], descripcion=DESC, ubicacion="Lima"))["id_vacante"]
    assert (await api.req("POST", f"/vacantes/{borrador}/publicar", e["tb"])).status_code == 404  # reclutador ajeno
    await api.sql("UPDATE cliente SET activo = false WHERE id_cliente = $1", e["x"])
    r = await api.req("POST", f"/vacantes/{borrador}/publicar", e["ta"])
    assert r.status_code == 409 and r.json()["codigo"] == "CLIENTE_INACTIVO"


async def test_retirar_solo_sin_postulaciones(api):
    e = await escenario(api)
    v = await api.vacante_publicada(e["ta"], e["x"])
    vid = v["id_vacante"]
    r = await api.req("POST", f"/vacantes/{vid}/retirar", e["ta"])
    assert r.status_code == 200 and r.json()["estado"] == "borrador" and r.json()["fecha_publicacion"] is None
    assert (await api.req("POST", f"/vacantes/{vid}/retirar", e["ta"])).json()["codigo"] == "TRANSICION_INVALIDA"
    await api.req("POST", f"/vacantes/{vid}/publicar", e["ta"])
    await api.sembrar_postulacion(vid)
    r = await api.req("POST", f"/vacantes/{vid}/retirar", e["ta"])
    assert r.status_code == 409 and r.json()["codigo"] == "VACANTE_CON_POSTULACIONES"
    assert (await api.req("GET", f"/vacantes/{vid}", e["ta"])).json()["total_postulaciones"] == 1


@pytest.mark.parametrize("estado_previo", ["borrador", "publicada", "en_proceso"])
async def test_cerrar_desde_cualquier_estado_no_terminal(api, estado_previo):
    e = await escenario(api)
    vid = (
        (await api.vacante_publicada(e["ta"], e["x"]))["id_vacante"]
        if estado_previo != "borrador"
        else (await api.vacante(e["ta"], e["x"]))["id_vacante"]
    )
    if estado_previo == "en_proceso":
        await api.sql("UPDATE vacante SET estado='en_proceso' WHERE id_vacante=$1", uuid.UUID(vid))
    assert (
        await api.req("POST", f"/vacantes/{vid}/cerrar", e["ta"], json={"motivo": "ok"})
    ).status_code == 422  # motivo corto
    r = await api.req("POST", f"/vacantes/{vid}/cerrar", e["ta"], json={"motivo": "Posicion cubierta internamente"})
    d = r.json()
    assert r.status_code == 200 and d["estado"] == "cerrada" and d["motivo_cierre"] and d["fecha_cierre"]


async def test_vacante_cerrada_es_inmutable(api):
    e = await escenario(api)
    vid = (await api.vacante_publicada(e["ta"], e["x"]))["id_vacante"]
    cerrada = (await api.req("POST", f"/vacantes/{vid}/cerrar", e["ta"], json={"motivo": "Sin presupuesto"})).json()
    for metodo, ruta, js, codigo in [
        ("PATCH", f"/vacantes/{vid}", {"version": cerrada["version"], "cargo": "Nuevo"}, "VACANTE_CERRADA"),
        ("POST", f"/vacantes/{vid}/publicar", None, "TRANSICION_INVALIDA"),
        ("POST", f"/vacantes/{vid}/retirar", None, "TRANSICION_INVALIDA"),
        ("POST", f"/vacantes/{vid}/cerrar", {"motivo": "otra vez cerrada"}, "TRANSICION_INVALIDA"),
    ]:
        r = await api.req(metodo, ruta, e["ta"], json=js)
        assert r.status_code == 409 and r.json()["codigo"] == codigo, (metodo, ruta)
    # y la base de datos lo garantiza aunque se salte la API: no hay cierre sin fecha ni motivo
    con = await asyncpg.connect(api.url)
    with pytest.raises(asyncpg.CheckViolationError):
        await con.execute(
            "UPDATE vacante SET estado='cerrada' WHERE id_vacante=$1 AND estado<>'cerrada'",
            uuid.UUID((await api.vacante(e["ta"], e["x"]))["id_vacante"]),
        )
    await con.close()


async def test_auditoria_de_transiciones_sin_datos_personales(api):
    e = await escenario(api)
    vid = (await api.vacante_publicada(e["ta"], e["x"]))["id_vacante"]
    await api.req("POST", f"/vacantes/{vid}/retirar", e["ta"])
    await api.req("POST", f"/vacantes/{vid}/cerrar", e["ta"], json={"motivo": "Motivo confidencial de negocio"})
    filas = await api.sql("SELECT accion, detalle::text AS d FROM auditoria WHERE entidad='vacante' ORDER BY id_evento")
    assert [f["accion"] for f in filas] == [
        "vacante_creada",
        "vacante_publicada",
        "vacante_borrador",
        "vacante_cerrada",
    ]
    assert not any(
        "Motivo confidencial" in (f["d"] or "") for f in filas
    )  # el motivo vive en la vacante, no en la auditoria


# ------------------------------------------------------------------ visibilidad por rol


async def test_matriz_de_visibilidad(api):
    e = await escenario(api)
    a_x = await api.vacante_publicada(e["ta"], e["x"], cargo="Vacante de A para X")
    a_x_borrador = await api.vacante(e["ta"], e["x"], cargo="Borrador de A para X")
    b_y = await api.vacante_publicada(e["tb"], e["y"], cargo="Vacante de B para Y")
    ids = {k: v["id_vacante"] for k, v in {"a_x": a_x, "a_x_b": a_x_borrador, "b_y": b_y}.items()}

    async def ve(token):
        return {i["id_vacante"] for i in (await api.req("GET", "/vacantes", token)).json()["items"]}

    assert await ve(e["adm"]) == set(ids.values())
    assert await ve(e["ta"]) == {ids["a_x"], ids["a_x_b"]}
    assert await ve(e["tb"]) == {ids["b_y"]}
    assert await ve(e["cx"]) == {ids["a_x"]}  # su empresa, sin borradores
    assert await ve(e["cy"]) == {ids["b_y"]}

    esperado_404 = [("tb", "a_x"), ("ta", "b_y"), ("cx", "a_x_b"), ("cx", "b_y"), ("cy", "a_x")]
    inexistente = (await api.req("GET", f"/vacantes/{uuid.uuid4()}", e["ta"])).json()
    for quien, cual in esperado_404:
        r = await api.req("GET", f"/vacantes/{ids[cual]}", e[quien])
        assert r.status_code == 404 and r.json() == inexistente, (quien, cual)  # indistinguible de "no existe"
    for quien, cual in [("adm", "a_x_b"), ("ta", "a_x_b"), ("cx", "a_x"), ("cy", "b_y")]:
        assert (await api.req("GET", f"/vacantes/{ids[cual]}", e[quien])).status_code == 200, (quien, cual)


async def test_los_filtros_no_amplian_la_visibilidad(api):
    e = await escenario(api)
    await api.vacante_publicada(e["ta"], e["x"])
    await api.vacante_publicada(e["tb"], e["y"])
    r = await api.req("GET", "/vacantes", e["ta"], params={"id_reclutador": str(e["rb"])})
    assert r.json()["items"] == []  # A pidiendo las de B no obtiene nada
    r = await api.req("GET", "/vacantes", e["cx"], params={"id_cliente": str(e["y"])})
    assert r.json()["items"] == []  # cliente X pidiendo las de Y tampoco
    r = await api.req("GET", "/vacantes", e["cx"], params={"estado": "borrador"})
    assert r.json()["items"] == []


async def test_listado_filtros_y_cursor(api):
    e = await escenario(api)
    nombres = ["Analista A", "Analista B", "Contador 100%", "Contador_1", "Gerente"]
    for n in nombres:
        await api.vacante(e["ta"], e["x"], cargo=n)
    await api.vacante_publicada(e["ta"], e["y"], cargo="Publicada Y")
    pag = lambda **p: api.req("GET", "/vacantes", e["adm"], params=p)  # noqa: E731
    assert {i["cargo"] for i in (await pag(q="analista")).json()["items"]} == {"Analista A", "Analista B"}
    assert [i["cargo"] for i in (await pag(q="100%")).json()["items"]] == ["Contador 100%"]  # % literal
    assert [i["cargo"] for i in (await pag(q="r_1")).json()["items"]] == ["Contador_1"]  # _ literal
    assert [i["cargo"] for i in (await pag(estado="publicada")).json()["items"]] == ["Publicada Y"]
    assert len((await pag(id_cliente=str(e["x"]))).json()["items"]) == 5
    vistos, cursor = [], None
    while True:
        d = (await pag(limite=2, **({"cursor": cursor} if cursor else {}))).json()
        vistos += [i["id_vacante"] for i in d["items"]]
        cursor = d["siguiente_cursor"]
        if not cursor:
            break
    assert len(vistos) == len(set(vistos)) == 6
    assert (await pag(cursor="xx")).status_code == 422 and (await pag(limite=0)).status_code == 422
    assert (await pag(estado="inventado")).status_code == 422
