import base64

import pytest

from api_core.identidad import totp

# RFC 6238, apendice B (SHA-1, secreto ASCII "12345678901234567890", 8 digitos)
SECRETO_RFC = base64.b32encode(b"12345678901234567890").decode()
VECTORES = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]


@pytest.mark.parametrize(("t", "esperado"), VECTORES)
def test_vectores_rfc6238(t, esperado):
    assert totp.codigo_para(SECRETO_RFC, t, digitos=8) == esperado
    assert totp.codigo_para(SECRETO_RFC, t) == esperado[-6:]


def test_verificar_ventana_y_desfase():
    s = totp.generar_secreto()
    t = 1_700_000_000
    c = totp.codigo_para(s, t)
    assert totp.verificar(s, c, ahora=t) == t // 30
    assert totp.verificar(s, c, ahora=t + 30) == t // 30  # un paso de desfase
    assert totp.verificar(s, c, ahora=t - 30) == t // 30
    assert totp.verificar(s, c, ahora=t + 90) is None  # fuera de ventana


def test_anti_repeticion():
    s = totp.generar_secreto()
    t = 1_700_000_000
    c = totp.codigo_para(s, t)
    paso = totp.verificar(s, c, ahora=t)
    assert paso is not None
    assert totp.verificar(s, c, ahora=t, ultimo_paso=paso) is None
    assert totp.verificar(s, totp.codigo_para(s, t + 30), ahora=t, ultimo_paso=paso) == paso + 1


@pytest.mark.parametrize("malo", ["", "12345", "1234567", "abcdef", "12 456", "١٢٣٤٥٦"])
def test_formato_invalido_rechazado(malo):
    assert totp.verificar(totp.generar_secreto(), malo) is None


def test_secreto_y_uri():
    s = totp.generar_secreto()
    assert len(s) == 32 and s.isalnum() and "=" not in s
    uri = totp.uri_aprovisionamiento(s, "a@tawa.pe", "Tawa Reclutamiento")
    assert uri.startswith("otpauth://totp/") and f"secret={s}" in uri and "digits=6" in uri


def test_codigos_recuperacion():
    c = totp.generar_codigo_recuperacion()
    assert len(c) == 19 and c.count("-") == 3
    assert totp.normalizar_codigo_recuperacion(c.lower().replace("-", " ")) == c
    assert totp.normalizar_codigo_recuperacion("corto") is None
    assert totp.normalizar_codigo_recuperacion("0000-0000-0000-0000") is None  # '0' no esta en Base32
    assert len({totp.generar_codigo_recuperacion() for _ in range(200)}) == 200
