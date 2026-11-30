"""Adaptador SOAP de demostración. Solo se envían atributos de la vacante."""

import asyncio
import http.client
import logging
import uuid
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, ParseError, SubElement, tostring  # noqa: S405

from defusedxml.common import DefusedXmlException  # type: ignore[import-untyped]
from defusedxml.ElementTree import fromstring  # type: ignore[import-untyped]
from pydantic import BaseModel

from api_core.core.errores import ErrorNegocio
from api_core.core.logging import correlacion_id
from api_core.vacantes.esquemas import VacanteSalida

SOAP = "{http://schemas.xmlsoap.org/soap/envelope/}"
TAWA = "{urn:tawa:workin:demo:v1}"
LIMITE_RESPUESTA = 4096
logger = logging.getLogger(__name__)


class ReciboDifusion(BaseModel):
    referencia: uuid.UUID


def _intercambiar(url: str, vacante: VacanteSalida) -> ReciboDifusion:
    destino = urlsplit(url)
    if destino.scheme != "http" or not destino.hostname:
        raise ValueError("Se requiere una URL HTTP interna")
    sobre = Element(SOAP + "Envelope")
    operacion = SubElement(SubElement(sobre, SOAP + "Body"), TAWA + "PublicarVacante")
    for nombre, valor in (
        ("idVacante", str(vacante.id_vacante)),
        ("version", str(vacante.version)),
        ("cargo", vacante.cargo),
    ):
        SubElement(operacion, TAWA + nombre).text = valor
    conn = http.client.HTTPConnection(destino.hostname, destino.port, timeout=2)
    try:
        conn.request(
            "POST",
            destino.path or "/",
            tostring(sobre, encoding="utf-8", xml_declaration=True),
            {
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction": '"urn:tawa:workin:demo:v1#PublicarVacante"',
                "X-Correlation-ID": correlacion_id.get(),
            },
        )
        respuesta = conn.getresponse()
        if respuesta.status != 200:
            raise ValueError("Estado SOAP inesperado")
        cuerpo = respuesta.read(LIMITE_RESPUESTA + 1)
    finally:
        conn.close()
    if len(cuerpo) > LIMITE_RESPUESTA:
        raise ValueError("Respuesta SOAP demasiado grande")
    sobre_respuesta: Element = fromstring(cuerpo, forbid_dtd=True)
    if sobre_respuesta.tag != SOAP + "Envelope":
        raise ValueError("Sobre SOAP inválido")
    referencia = sobre_respuesta.findtext(f"{SOAP}Body/{TAWA}PublicarVacanteResponse/{TAWA}referencia")
    return ReciboDifusion(referencia=uuid.UUID(referencia or ""))


async def enviar(url: str, vacante: VacanteSalida) -> ReciboDifusion:
    try:
        recibo = await asyncio.wait_for(asyncio.to_thread(_intercambiar, url, vacante), timeout=3)
    except (OSError, http.client.HTTPException, DefusedXmlException, ParseError, ValueError):
        logger.warning("El adaptador SOAP de demostración no respondió correctamente")
        raise ErrorNegocio(
            "SOAP_DEMO_NO_DISPONIBLE", "El adaptador SOAP de demostración no está disponible.", 502
        ) from None
    logger.info(
        "Difusión SOAP simulada", extra={"id_vacante": str(vacante.id_vacante), "referencia": str(recibo.referencia)}
    )
    return recibo
