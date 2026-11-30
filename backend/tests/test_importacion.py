"""Importacion de postulaciones, candidatos y portales (RF-03 parcial, RNF-04). Integracion con PostgreSQL real."""

import asyncio
import io
import json
import time
import uuid

import pytest
from openpyxl import Workbook

from tests.pg_util import URL_ADMIN

pytestmark = [pytest.mark.integracion, pytest.mark.skipif(not URL_ADMIN, reason="sin TAWA_TEST_PG_URL")]
CABECERA = "dni,nombre_completo,correo,telefono,fecha_postulacion,ciudad,observaciones\n"


def fila(i: int, **kw) -> str:
    d = {
        "dni": f"{40000000 + i:08d}",
        "nombre": f"Candidato Sintetico {i}",
        "correo": f"c{i}@correo.pe",
        "tel": f"9{10000000 + i}",
        "fecha": "2026-01-15",
        "ciudad": "Lima",
        "obs": "dato libre que no se guarda",
        **kw,
    }
    return f"{d['dni']},{d['nombre']},{d['correo']},{d['tel']},{d['fecha']},{d['ciudad']},{d['obs']}\n"


def csv(n: int, desde: int = 0) -> bytes:
    return (CABECERA + "".join(fila(i) for i in range(desde, desde + n))).encode()


async def importar(api, token, id_vacante, contenido: bytes, nombre="postulaciones.csv", portal=1, simular=False):
    return await api.c.post(
        "/api/v1/postulaciones/importar",
        headers={"Authorization": f"Bearer {token}"},
        files={"archivo": (nombre, contenido, "application/octet-stream")},
        data={"id_vacante": str(id_vacante), "id_portal": str(portal), "simular": str(simular).lower()},
    )


async def contar(api, tabla: str) -> int:
    return (await api.sql(f"SELECT count(*) AS n FROM {tabla}"))[0]["n"]  # noqa: S608


async def montar(api):
    _, adm = await api.admin()
    ra, ta, _ = await api.rec("a@tawa.pe")
    rb, tb, _ = await api.rec("b@tawa.pe")
    x = await api.empresa("Empresa X")
    v = await api.vacante_publicada(ta, x)
    return {
        "adm": adm,
        "ra": ra,
        "ta": ta,
        "rb": rb,
        "tb": tb,
        "x": x,
        "vid": v["id_vacante"],
        "cx": await api.usuario_cliente("cx@x.pe", x),
    }


# ------------------------------------------------------------------ camino feliz y privacidad


async def test_importa_cifra_y_no_filtra_datos_personales(api):
    m = await montar(api)
    r = await importar(api, m["ta"], m["vid"], csv(3))
    assert r.status_code == 200, r.text
    d = r.json()
    assert (d["filas_leidas"], d["candidatos_nuevos"], d["postulaciones_creadas"], d["filas_con_error"]) == (3, 3, 3, 0)
    assert (
        d["estado_vacante"] == "en_proceso"
        and d["simulacion"] is False
        and d["columnas_ignoradas"] == ["observaciones"]
    )
    assert (await api.req("GET", f"/vacantes/{m['vid']}", m["ta"])).json()["estado"] == "en_proceso"

    cands = await api.sql("SELECT * FROM candidato ORDER BY nombre_completo")
    assert len(cands) == 3
    for c in cands:
        assert len(c["dni_indice"]) == 64 and len(c["correo_indice"]) == 64
        assert c["nombre_completo"].startswith("Candidato Sintetico")
        # el dato personal NO esta en claro en ninguna columna binaria ni de indice
        crudo = (
            bytes(c["dni_cifrado"])
            + bytes(c["correo_cifrado"])
            + c["dni_indice"].encode()
            + c["correo_indice"].encode()
        )
        assert b"4000000" not in crudo and b"correo.pe" not in crudo
    # payload_origen: solo lista blanca + metadatos; nunca dni, correo, telefono ni nombre
    pl = await api.sql("SELECT payload_origen::text AS p FROM postulacion")
    for p in pl:
        cuerpo = json.loads(p["p"])
        assert set(cuerpo) == {"origen", "archivo_sha256", "fila", "campos"} and cuerpo["campos"] == {"ciudad": "Lima"}
        assert not any(x in p["p"] for x in ("4000000", "correo.pe", "Sintetico", "dato libre"))
    # auditoria: conteos y huella del archivo, sin datos personales
    ev = (await api.sql("SELECT detalle::text AS d FROM auditoria WHERE accion='postulaciones_importadas'"))[0]["d"]
    assert json.loads(ev)["candidatos_nuevos"] == 3 and json.loads(ev)["archivo_sha256"] == d["archivo_sha256"]
    assert not any(x in ev for x in ("4000000", "correo.pe", "Sintetico"))
    assert await api.acciones("vacante_en_proceso") == 1


async def test_simulacion_no_escribe_nada(api):
    m = await montar(api)
    r = await importar(api, m["ta"], m["vid"], csv(4) + fila(1).encode(), simular=True)  # la ultima repite el DNI 1
    d = r.json()
    assert d["simulacion"] is True and d["candidatos_nuevos"] == 4 and d["duplicados_en_archivo"] == 1
    assert d["estado_vacante"] == "publicada"
    assert (await contar(api, "candidato"), await contar(api, "postulacion")) == (0, 0)
    assert (await api.req("GET", f"/vacantes/{m['vid']}", m["ta"])).json()["estado"] == "publicada"
    assert await api.acciones("postulaciones_simuladas") == 1 and await api.acciones("postulaciones_importadas") == 0
    real = (await importar(api, m["ta"], m["vid"], csv(4))).json()  # lo simulado coincide con lo real
    assert (real["candidatos_nuevos"], real["postulaciones_creadas"]) == (4, 4)


async def test_reimportar_el_mismo_archivo_es_idempotente(api):
    m = await montar(api)
    await importar(api, m["ta"], m["vid"], csv(3))
    d = (await importar(api, m["ta"], m["vid"], csv(3))).json()
    assert (d["candidatos_nuevos"], d["candidatos_existentes"], d["ya_postulados"], d["postulaciones_creadas"]) == (
        0,
        3,
        3,
        0,
    )
    assert (await contar(api, "candidato"), await contar(api, "postulacion")) == (3, 3)


async def test_candidato_existente_se_reutiliza_sin_modificarlo_ni_fusionar(api):
    m = await montar(api)
    await importar(api, m["ta"], m["vid"], csv(1))
    v2 = (await api.vacante_publicada(m["ta"], m["x"], cargo="Otra vacante"))["id_vacante"]
    distinto = (
        CABECERA + fila(0, nombre="Nombre Completamente Distinto", correo="otro@correo.pe", tel="900000000")
    ).encode()
    d = (await importar(api, m["ta"], v2, distinto)).json()
    assert (d["candidatos_nuevos"], d["candidatos_existentes"], d["postulaciones_creadas"]) == (0, 1, 1)
    c = await api.sql("SELECT nombre_completo, telefono, correo_indice FROM candidato")
    assert len(c) == 1 and c[0]["nombre_completo"] == "Candidato Sintetico 0"  # NO se pisan datos existentes
    assert c[0]["telefono"] == "910000000"
    assert await contar(api, "postulacion") == 2


async def test_correo_de_otro_candidato_no_se_resuelve_solo(api):
    m = await montar(api)
    await importar(api, m["ta"], m["vid"], csv(1))  # candidato 0 con c0@correo.pe
    nuevo = (
        CABECERA + fila(5, correo="c0@correo.pe") + fila(6, correo="rep@correo.pe") + fila(7, correo="rep@correo.pe")
    ).encode()
    v2 = (await api.vacante_publicada(m["ta"], m["x"], cargo="Otra"))["id_vacante"]
    d = (await importar(api, m["ta"], v2, nuevo)).json()
    codigos = sorted((e["codigo"], e["fila"]) for e in d["errores"])
    assert codigos == [
        ("CORREO_DE_OTRO_CANDIDATO", 2),
        ("CORREO_DE_OTRO_CANDIDATO", 4),
    ]  # contra la BD y dentro del archivo
    assert (d["candidatos_nuevos"], d["filas_con_error"]) == (1, 2)
    assert await contar(api, "candidato") == 2  # el 0 y el de la fila 3; los conflictivos NO se crearon


async def test_errores_parciales_no_filtran_valores_y_no_detienen_la_importacion(api):
    m = await montar(api)
    c = (
        CABECERA
        + fila(1)
        + fila(2, dni="SECRETO99")
        + fila(3, nombre="1234")
        + fila(4, correo="malo", tel="xx", fecha="manana")
        + fila(5, dni="40000001")
    ).encode()
    r = await importar(api, m["ta"], m["vid"], c)
    d = r.json()
    assert (d["filas_leidas"], d["candidatos_nuevos"], d["filas_con_error"], d["duplicados_en_archivo"]) == (5, 2, 2, 1)
    assert sorted(e["fila"] for e in d["errores"]) == [3, 4, 6]  # 3 y 4 con error; 6 = DNI repetido
    assert d["advertencias"] == {
        "CORREO_INVALIDO_OMITIDO": 1,
        "TELEFONO_INVALIDO_OMITIDO": 1,
        "FECHA_INVALIDA_OMITIDA": 1,
    }
    assert "SECRETO99" not in r.text and "1234" not in json.dumps(d["errores"])
    malo = (
        await api.sql("SELECT correo_cifrado, telefono FROM candidato WHERE nombre_completo = 'Candidato Sintetico 4'")
    )[0]
    assert malo["correo_cifrado"] is None and malo["telefono"] is None  # lo invalido se omitio, el resto se importo


async def test_columnas_faltantes_y_formatos(api):
    m = await montar(api)
    r = await importar(api, m["ta"], m["vid"], b"correo,telefono\na@b.pe,999\n")
    assert r.status_code == 422 and r.json()["codigo"] == "COLUMNAS_FALTANTES"
    assert r.json()["detalle"]["faltantes"] == ["dni", "nombre_completo (o nombres + apellidos)"]
    assert (await importar(api, m["ta"], m["vid"], b"x", nombre="datos.xls")).status_code == 415
    assert (await importar(api, m["ta"], m["vid"], b"{}", nombre="datos.json")).status_code == 415
    assert (await importar(api, m["ta"], m["vid"], b"x" * (5 * 1024 * 1024 + 1))).status_code == 413
    assert (await importar(api, m["ta"], m["vid"], csv(5000 + 1))).status_code == 413
    assert await contar(api, "candidato") == 0


async def test_importa_excel_con_dni_numerico_y_ceros_perdidos(api):
    m = await montar(api)
    wb = Workbook()
    ws = wb.active
    ws.append(["Documento", "Nombres", "Apellidos", "E-mail", "Años de experiencia"])
    ws.append([1234567, "Ana", "Perez Soto", "ana@correo.pe", 4])  # DNI 01234567 sin su cero inicial
    ws.append([40000009.0, "Luis", "Rojas", None, 2])
    b = io.BytesIO()
    wb.save(b)
    d = (await importar(api, m["ta"], m["vid"], b.getvalue(), nombre="export.xlsx")).json()
    assert (d["candidatos_nuevos"], d["filas_con_error"]) == (2, 0)
    assert (await api.sql("SELECT count(*) AS n FROM candidato WHERE nombre_completo='Ana Perez Soto'"))[0]["n"] == 1
    campos = await api.sql("SELECT payload_origen->'campos' AS c FROM postulacion")
    assert {json.loads(c["c"])["experiencia_anios"] for c in campos} == {"4", "2"}


async def test_la_plantilla_se_importa_sin_errores(api):
    m = await montar(api)
    r = await api.req("GET", "/postulaciones/plantilla", m["ta"])
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and r.text.startswith("dni,")
    d = (await importar(api, m["ta"], m["vid"], r.content)).json()
    assert (d["candidatos_nuevos"], d["filas_con_error"], d["advertencias"]) == (1, 0, {})


# ------------------------------------------------------------------ autorizacion y estados


async def test_quien_puede_importar_y_a_que_vacantes(api):
    m = await montar(api)
    assert (await importar(api, m["tb"], m["vid"], csv(1))).status_code == 404  # reclutador ajeno: no existe para el
    assert (await importar(api, m["cx"], m["vid"], csv(1))).status_code == 403  # cliente nunca importa
    assert (await importar(api, m["adm"], m["vid"], csv(1))).status_code == 200
    assert (await importar(api, m["ta"], uuid.uuid4(), csv(1))).status_code == 404
    assert (
        await api.c.post(
            "/api/v1/postulaciones/importar",
            files={"archivo": ("a.csv", csv(1))},
            data={"id_vacante": m["vid"], "id_portal": "1"},
        )
    ).status_code == 401


async def test_solo_vacantes_publicadas_o_en_proceso_reciben_postulaciones(api):
    m = await montar(api)
    borrador = (await api.vacante(m["ta"], m["x"]))["id_vacante"]
    r = await importar(api, m["ta"], borrador, csv(1))
    assert r.status_code == 409 and r.json()["codigo"] == "VACANTE_NO_ACEPTA_POSTULACIONES"
    await api.req("POST", f"/vacantes/{m['vid']}/cerrar", m["ta"], json={"motivo": "Cerrada para la prueba"})
    assert (await importar(api, m["ta"], m["vid"], csv(1))).status_code == 409
    assert await contar(api, "candidato") == 0


async def test_portal_inexistente_o_inactivo(api):
    m = await montar(api)
    assert (await importar(api, m["ta"], m["vid"], csv(1), portal=999)).json()["codigo"] == "PORTAL_NO_VALIDO"
    await api.sql("UPDATE portal_origen SET activo = false WHERE id_portal = 2")
    assert (await importar(api, m["ta"], m["vid"], csv(1), portal=2)).status_code == 422
    assert (await importar(api, m["ta"], m["vid"], csv(1), portal=1)).status_code == 200


# ------------------------------------------------------------------ rendimiento y concurrencia


async def test_rendimiento_1000_postulaciones_en_menos_de_2_minutos(api):
    """Umbral de la seccion 10: importar 1 000 postulaciones en <= 2 min."""
    m = await montar(api)
    t0 = time.perf_counter()
    r = await importar(api, m["ta"], m["vid"], csv(1000))
    seg = time.perf_counter() - t0
    assert r.status_code == 200 and r.json()["postulaciones_creadas"] == 1000
    print(f"\nRENDIMIENTO importar 1000 filas: {seg:.2f} s")
    assert seg <= 120
    assert await contar(api, "postulacion") == 1000


async def test_importaciones_simultaneas_con_dni_comunes_no_corrompen_datos(api):
    m = await montar(api)
    v2 = (await api.vacante_publicada(m["ta"], m["x"], cargo="Otra"))["id_vacante"]
    r1, r2 = await asyncio.gather(importar(api, m["ta"], m["vid"], csv(30)), importar(api, m["ta"], v2, csv(30)))
    assert {r1.status_code, r2.status_code} <= {200, 409}
    assert 200 in {r1.status_code, r2.status_code}
    if 409 in {r1.status_code, r2.status_code}:
        perdedora = r1 if r1.status_code == 409 else r2
        assert perdedora.json()["codigo"] == "IMPORTACION_CONCURRENTE"
        assert (
            await importar(api, m["ta"], m["vid"] if perdedora is r1 else v2, csv(30))
        ).status_code == 200  # reintento
    assert (await contar(api, "candidato"), await contar(api, "postulacion")) == (30, 60)
    dup = await api.sql("SELECT dni_indice FROM candidato GROUP BY dni_indice HAVING count(*) > 1")
    assert dup == []


# ------------------------------------------------------------------ lectura de postulaciones y DNI


async def test_listado_enmascara_y_respeta_visibilidad(api):
    m = await montar(api)
    await importar(api, m["ta"], m["vid"], csv(5))
    r = await api.req("GET", "/postulaciones", m["ta"], params={"id_vacante": m["vid"], "limite": 2})
    d = r.json()
    assert r.status_code == 200 and len(d["items"]) == 2 and d["siguiente_cursor"]
    assert all(
        i["candidato"]["dni_enmascarado"].startswith("*****") and len(i["candidato"]["dni_enmascarado"]) == 8
        for i in d["items"]
    )
    assert "4000000" not in r.text and "correo.pe" not in r.text  # ni DNI completo ni correo
    ids, cursor = [], None
    while True:
        p = (
            await api.req(
                "GET",
                "/postulaciones",
                m["ta"],
                params={"id_vacante": m["vid"], "limite": 2, **({"cursor": cursor} if cursor else {})},
            )
        ).json()
        ids += [i["id_postulacion"] for i in p["items"]]
        cursor = p["siguiente_cursor"]
        if not cursor:
            break
    assert len(ids) == len(set(ids)) == 5
    assert (
        await api.req("GET", "/postulaciones", m["ta"], params={"id_vacante": m["vid"], "estado": "finalista"})
    ).json()["items"] == []
    assert (await api.req("GET", "/postulaciones", m["tb"], params={"id_vacante": m["vid"]})).status_code == 404
    assert (await api.req("GET", "/postulaciones", m["cx"], params={"id_vacante": m["vid"]})).status_code == 403
    assert (await api.req("GET", "/postulaciones", m["adm"], params={"id_vacante": m["vid"]})).status_code == 200
    assert (await api.req("GET", "/postulaciones", m["ta"])).status_code == 422  # id_vacante obligatorio


async def test_revelar_dni_esta_restringido_y_auditado(api):
    m = await montar(api)
    await importar(api, m["ta"], m["vid"], csv(1))
    idc = (await api.sql("SELECT id_candidato FROM candidato"))[0]["id_candidato"]
    ok = await api.req("GET", f"/candidatos/{idc}/dni", m["ta"])
    assert ok.status_code == 200 and ok.json() == {"dni": "40000000"}
    assert (await api.req("GET", f"/candidatos/{idc}/dni", m["adm"])).json() == {"dni": "40000000"}
    assert (await api.req("GET", f"/candidatos/{idc}/dni", m["tb"])).status_code == 404  # reclutador sin esa vacante
    assert (await api.req("GET", f"/candidatos/{idc}/dni", m["cx"])).status_code == 403
    assert (await api.req("GET", f"/candidatos/{uuid.uuid4()}/dni", m["adm"])).status_code == 404
    assert (await api.sql("SELECT count(*) AS n FROM auditoria WHERE accion='candidato_dni_revelado'"))[0]["n"] == 2
    ev = (await api.sql("SELECT id_entidad, detalle FROM auditoria WHERE accion='candidato_dni_revelado' LIMIT 1"))[0]
    assert ev["id_entidad"] == str(idc) and ev["detalle"] is None  # queda quien y cuando, sin el DNI


# ------------------------------------------------------------------ portales


async def test_catalogo_de_portales(api):
    m = await montar(api)
    nombres = [p["nombre"] for p in (await api.req("GET", "/portales", m["ta"])).json()]
    assert nombres == ["Bumeran", "Carga manual", "Computrabajo"]
    assert (
        await api.req("POST", "/portales", m["ta"], json={"nombre": "LinkedIn", "tipo": "archivo"})
    ).status_code == 403
    r = await api.req("POST", "/portales", m["adm"], json={"nombre": "LinkedIn", "tipo": "archivo"})
    assert r.status_code == 201 and r.json()["activo"] is True
    assert (await api.req("POST", "/portales", m["adm"], json={"nombre": "LinkedIn", "tipo": "API"})).json()[
        "codigo"
    ] == "PORTAL_EXISTENTE"
    assert (await api.req("POST", "/portales", m["adm"], json={"nombre": "Otro", "tipo": "xml"})).status_code == 422
    pid = r.json()["id_portal"]
    assert (await api.req("PATCH", f"/portales/{pid}", m["adm"], json={"activo": False})).json()["activo"] is False
    assert "LinkedIn" not in [p["nombre"] for p in (await api.req("GET", "/portales", m["ta"])).json()]
    assert "LinkedIn" in [
        p["nombre"] for p in (await api.req("GET", "/portales", m["adm"], params={"incluir_inactivos": "true"})).json()
    ]
    assert (await api.req("PATCH", f"/portales/{pid}", m["adm"], json={"nombre": "Bumeran"})).status_code == 409
    assert (await api.req("PATCH", "/portales/9999", m["adm"], json={"activo": True})).status_code == 404
    assert (await api.req("PATCH", f"/portales/{pid}", m["adm"], json={"activo": None})).status_code == 422
