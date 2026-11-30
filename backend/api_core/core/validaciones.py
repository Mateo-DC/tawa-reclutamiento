"""Validaciones de identificadores peruanos."""

import re

_PESOS_RUC = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
_PREFIJOS_RUC = ("10", "15", "16", "17", "20")


def ruc_valido(ruc: str) -> bool:
    """RUC de 11 digitos con prefijo valido y digito verificador (modulo 11, algoritmo SUNAT)."""
    if not re.fullmatch(r"\d{11}", ruc) or ruc[:2] not in _PREFIJOS_RUC:
        return False
    resto = sum(int(d) * p for d, p in zip(ruc[:10], _PESOS_RUC, strict=True)) % 11
    return int(ruc[10]) == (11 - resto) % 10


def digito_verificador_ruc(base10: str) -> str:
    """Solo para generar RUC sinteticos en pruebas/datos ficticios."""
    resto = sum(int(d) * p for d, p in zip(base10, _PESOS_RUC, strict=True)) % 11
    return str((11 - resto) % 10)


def normalizar_dni(valor: str) -> str | None:
    """DNI = 8 digitos. Excel suele perder ceros a la izquierda: 6-7 digitos se completan; otro largo es invalido."""
    v = valor.strip().replace(" ", "").replace("-", "")
    if v.endswith(".0") and v[:-2].isdigit():  # celda numerica leida como flotante
        v = v[:-2]
    if not v.isdigit() or not v.isascii():
        return None
    if len(v) == 8:
        return v
    if 6 <= len(v) <= 7:
        return v.zfill(8)
    return None
