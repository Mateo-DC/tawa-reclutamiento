import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from argon2 import PasswordHasher

from api_core.core import cifrado, seguridad
from api_core.core.config import obtener_configuracion
from api_core.core.errores import ErrorNegocio
from api_core.identidad.politica_clave import validar_clave


def test_argon2id_con_parametros_de_produccion():
    h = PasswordHasher()
    hash_ = h.hash("una clave suficientemente larga")
    assert hash_.startswith("$argon2id$")


def test_hash_y_verificacion():
    h = seguridad.hashear_clave("clave-correcta-123")
    assert seguridad.verificar_clave(h, "clave-correcta-123")
    assert not seguridad.verificar_clave(h, "otra")
    assert not seguridad.verificar_clave("no-es-un-hash", "x")


def test_jwt_ida_y_vuelta():
    uid = uuid.uuid4()
    t = seguridad.crear_jwt(uid, "admin", seguridad.TIPO_ACCESO, 15)
    c = seguridad.decodificar_jwt(t, seguridad.TIPO_ACCESO)
    assert c["sub"] == str(uid) and c["rol"] == "admin"
    assert 14 * 60 <= c["exp"] - c["iat"] <= 15 * 60  # RNF-03: 15 min


def test_jwt_tipo_incorrecto_expirado_y_manipulado():
    uid = uuid.uuid4()
    pre = seguridad.crear_jwt(uid, "admin", seguridad.TIPO_PREAUTH_MFA, 5)
    with pytest.raises(ErrorNegocio) as e:
        seguridad.decodificar_jwt(pre, seguridad.TIPO_ACCESO)  # un token de preautenticacion no sirve como acceso
    assert e.value.codigo == "TOKEN_INVALIDO"
    vencido = seguridad.crear_jwt(uid, "admin", seguridad.TIPO_ACCESO, -1)
    with pytest.raises(ErrorNegocio) as e:
        seguridad.decodificar_jwt(vencido, seguridad.TIPO_ACCESO)
    assert e.value.codigo == "TOKEN_EXPIRADO"
    bueno = seguridad.crear_jwt(uid, "cliente", seguridad.TIPO_ACCESO, 15)
    with pytest.raises(ErrorNegocio):
        seguridad.decodificar_jwt(bueno[:-3] + "AAA", seguridad.TIPO_ACCESO)


def test_jwt_rechaza_alg_none_y_otro_secreto():
    ts = datetime.now(UTC)
    carga = {
        "sub": str(uuid.uuid4()),
        "tipo": "acceso",
        "jti": "x",
        "iss": obtener_configuracion().jwt_emisor,
        "iat": ts,
        "exp": ts + timedelta(minutes=5),
    }
    for tok in (jwt.encode(carga, key="", algorithm="none"), jwt.encode(carga, "otro-secreto-distinto-" * 3, "HS256")):
        with pytest.raises(ErrorNegocio):
            seguridad.decodificar_jwt(tok, "acceso")


def test_jwt_exige_emisor_y_claims():
    ts = datetime.now(UTC)
    sin_emisor = jwt.encode(
        {"sub": "1", "tipo": "acceso", "jti": "x", "iat": ts, "exp": ts + timedelta(minutes=5)},
        obtener_configuracion().jwt_secreto,
        "HS256",
    )
    with pytest.raises(ErrorNegocio):
        seguridad.decodificar_jwt(sin_emisor, "acceso")


def test_cifrado_ida_vuelta_y_aad():
    blob = cifrado.cifrar(b"JBSWY3DPEHPK3PXP", b"usuario-1")
    assert b"JBSWY3DP" not in blob
    assert cifrado.descifrar(blob, b"usuario-1") == b"JBSWY3DPEHPK3PXP"
    with pytest.raises(cifrado.ErrorDescifrado):
        cifrado.descifrar(blob, b"usuario-2")  # ligado a su propietario
    with pytest.raises(cifrado.ErrorDescifrado):
        cifrado.descifrar(blob[:-1] + bytes([blob[-1] ^ 1]), b"usuario-1")  # alterado
    with pytest.raises(cifrado.ErrorDescifrado):
        cifrado.descifrar(b"corto", b"x")
    assert cifrado.cifrar(b"a", b"x") != cifrado.cifrar(b"a", b"x")  # nonce distinto


def test_tokens_opacos_y_hmac():
    assert seguridad.generar_token_opaco() != seguridad.generar_token_opaco()
    assert len(seguridad.sha256_hex("x")) == 64
    assert seguridad.hmac_codigo("AAAA-BBBB-CCCC-DDDD") == seguridad.hmac_codigo("AAAA-BBBB-CCCC-DDDD")
    assert seguridad.hmac_codigo("AAAA-BBBB-CCCC-DDDD") != seguridad.hmac_codigo("AAAA-BBBB-CCCC-DDDE")


@pytest.mark.parametrize(
    ("clave", "correo", "fragmento"),
    [
        ("corta1!", None, "al menos 12"),
        ("Password1234", None, "comun"),
        ("aaaaaaaaaaaaaaaa", None, "comun"),
        ("juanperez-2024-xyz", "juanperez@empresa.pe", "correo"),
        ("MiTawaSegura-2024", None, "organizacion"),
        ("x" * 129, None, "superar"),
    ],
)
def test_politica_rechaza(clave, correo, fragmento):
    assert any(fragmento in p for p in validar_clave(clave, correo))


def test_politica_acepta_frase_larga_sin_composicion_forzada():
    assert validar_clave("caballo bateria grapa correcta") == []  # NIST: sin mayusculas/simbolos obligatorios
    assert validar_clave("solominusculasdelargo") == []
