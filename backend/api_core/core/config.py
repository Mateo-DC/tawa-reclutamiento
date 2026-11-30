"""Configuracion por entorno. Los secretos llegan solo por variables de entorno (PA-04)."""

import base64
import binascii
from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TAWA_", env_file=None, extra="ignore")

    entorno: str = Field(default="desarrollo", pattern="^(desarrollo|pruebas|produccion)$")
    nombre_servicio: str = "api-core"
    version: str = "1.0.0"
    soap_demo_url: str = ""
    nivel_log: str = "INFO"

    # Sin valor por defecto: la aplicacion no arranca si falta (sin credenciales en el repositorio).
    base_datos_url: str
    redis_url: str = "redis://redis:6379/0"

    # Origenes CORS separados por coma. Vacio = ningun origen cruzado permitido.
    cors_origenes: str = ""

    # --- SV-07 Identidad y acceso (sin valores por defecto: los secretos solo por entorno) ---
    jwt_secreto: str = Field(min_length=32)
    jwt_emisor: str = "tawa-reclutamiento"
    jwt_acceso_minutos: int = Field(default=15, ge=1, le=60)  # RNF-03: 15 min
    jwt_preauth_minutos: int = Field(default=5, ge=1, le=15)
    refresco_dias: int = Field(default=7, ge=1, le=30)
    max_intentos: int = Field(default=5, ge=1)  # RNF-03: bloqueo tras 5 intentos
    bloqueo_minutos: int = Field(default=15, ge=1)
    clave_cifrado: str  # AES-256-GCM: 32 bytes en base64 (openssl rand -base64 32)
    # Clave del indice ciego (HMAC) para unicidad y busqueda exacta de DNI/correo cifrados. DISTINTA de clave_cifrado.
    clave_indice: str
    # Redes (CIDR, separadas por coma) cuyo X-Forwarded-For se acepta para registrar la IP de origen.
    proxies_confiables: str = ""
    # Archivo opcional (una clave por linea) que amplia la lista local de claves prohibidas.
    claves_prohibidas_archivo: str | None = None

    # Pool de conexiones
    bd_pool_tamano: int = 10
    bd_pool_desborde: int = 5

    @field_validator("clave_cifrado", "clave_indice")
    @classmethod
    def _validar_clave_32_bytes(cls, v: str) -> str:
        try:
            if len(base64.b64decode(v, validate=True)) != 32:
                raise ValueError
        except (binascii.Error, ValueError):
            raise ValueError("las claves de cifrado/indice deben ser base64 de exactamente 32 bytes") from None
        return v

    @model_validator(mode="after")
    def _claves_distintas(self) -> "Configuracion":
        if self.clave_cifrado == self.clave_indice:
            raise ValueError("clave_indice debe ser distinta de clave_cifrado")
        return self

    @property
    def clave_indice_bytes(self) -> bytes:
        return base64.b64decode(self.clave_indice)

    @property
    def clave_cifrado_bytes(self) -> bytes:
        return base64.b64decode(self.clave_cifrado)

    @property
    def lista_cors(self) -> list[str]:
        return [o.strip() for o in self.cors_origenes.split(",") if o.strip()]

    @property
    def es_produccion(self) -> bool:
        return self.entorno == "produccion"


@lru_cache
def obtener_configuracion() -> Configuracion:
    return Configuracion()
