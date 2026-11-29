from api_core.modelos import Base


def test_tablas_etapa_1():
    assert {"usuario", "reclutador", "auditoria"} <= set(Base.metadata.tables)


def test_usuario_campos_y_restricciones():
    t = Base.metadata.tables["usuario"]
    for col in (
        "id_usuario",
        "correo",
        "hash_clave",
        "rol",
        "activo",
        "intentos_fallidos",
        "bloqueado_hasta",
        "mfa_activo",
        "secreto_mfa",
        "id_cliente",
        "creado_en",
    ):
        assert col in t.c
    assert t.c.correo.unique
    assert not t.c.hash_clave.nullable


def test_reclutador_relacion_1_a_1():
    t = Base.metadata.tables["reclutador"]
    assert t.c.id_usuario.unique and not t.c.id_usuario.nullable


def test_auditoria_campos_minimos():
    t = Base.metadata.tables["auditoria"]
    for col in ("id_evento", "id_usuario", "accion", "entidad", "fecha_hora"):
        assert col in t.c
