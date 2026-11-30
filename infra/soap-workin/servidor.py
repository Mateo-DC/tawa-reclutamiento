"""Simulador SOAP 1.1 de Workin para la demostración local."""

import json
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.etree.ElementTree import Element, ParseError, SubElement, tostring

from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException

SOAP = "{http://schemas.xmlsoap.org/soap/envelope/}"
TAWA = "{urn:tawa:workin:demo:v1}"
ACCION = '"urn:tawa:workin:demo:v1#PublicarVacante"'


def publicar(datos: bytes) -> uuid.UUID:
    sobre = fromstring(datos, forbid_dtd=True)
    operacion = sobre.find(f"{SOAP}Body/{TAWA}PublicarVacante")
    if sobre.tag != SOAP + "Envelope" or operacion is None:
        raise ValueError("Operación inválida")
    id_vacante = uuid.UUID(operacion.findtext(TAWA + "idVacante", ""))
    version = int(operacion.findtext(TAWA + "version", "0"))
    cargo = operacion.findtext(TAWA + "cargo", "").strip()
    if version < 1 or not 3 <= len(cargo) <= 150:
        raise ValueError("Campos inválidos")
    return uuid.uuid5(id_vacante, f"tawa-workin-demo:v1:{version}")


class WorkinDemo(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def do_GET(self):
        if self.path == "/salud":
            self.send_response(204)
            self.end_headers()
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/soap":
            self.send_error(404)
            return

        sobre = Element(SOAP + "Envelope")
        cuerpo = SubElement(sobre, SOAP + "Body")
        try:
            longitud = int(self.headers.get("Content-Length", "0"))
            if not 0 < longitud <= 4096 or self.headers.get("SOAPAction") != ACCION:
                raise ValueError("Cabeceras inválidas")
            referencia = publicar(self.rfile.read(longitud))
        except (OSError, ParseError, DefusedXmlException, ValueError):
            fallo = SubElement(cuerpo, SOAP + "Fault")
            fallo.set("xmlns:soap", SOAP[1:-1])
            SubElement(fallo, "faultcode").text = "soap:Client"
            SubElement(fallo, "faultstring").text = "Solicitud SOAP inválida"
            self.responder(500, sobre)
            return

        respuesta = SubElement(cuerpo, TAWA + "PublicarVacanteResponse")
        SubElement(respuesta, TAWA + "referencia").text = str(referencia)
        cid = self.headers.get("X-Correlation-ID", "")
        print(json.dumps({
            "servicio": "soap-workin",
            "evento": "difusion_simulada",
            "correlacion_id": cid if re.fullmatch(r"[A-Za-z0-9._-]{8,64}", cid) else None,
            "referencia": str(referencia),
        }))
        self.responder(200, sobre)

    def responder(self, estado: int, sobre: Element):
        datos = tostring(sobre, encoding="utf-8", xml_declaration=True)
        self.send_response(estado)
        self.send_header("Content-Type", "text/xml; charset=utf-8")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    with ThreadingHTTPServer(("0.0.0.0", 8090), WorkinDemo) as servidor:
        servidor.serve_forever()
