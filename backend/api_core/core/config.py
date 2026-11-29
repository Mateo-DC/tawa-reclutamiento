"""Configuracion por entorno. Los secretos llegan solo por variables de entorno (PA-04)."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TAWA_", env_file=None, extra="ignore")

    entorno: str = Field(
        default="desarrollo", pattern="^(desarrollo|pruebas|produccion)$"
    )
    nombre_servicio: str = "api-core"
    version: str = "0.1.0"
    nivel_log: str = "INFO"

    # Sin valor por defecto: la aplicacion no arranca si falta (sin credenciales en el repositorio).
    base_datos_url: str
    redis_url: str = "redis://redis:6379/0"

    # Origenes CORS separados por coma. Vacio = ningun origen cruzado permitido.
    cors_origenes: str = ""

    # Pool de conexiones
    bd_pool_tamano: int = 10
    bd_pool_desborde: int = 5

    @property
    def lista_cors(self) -> list[str]:
        return [o.strip() for o in self.cors_origenes.split(",") if o.strip()]

    @property
    def es_produccion(self) -> bool:
        return self.entorno == "produccion"


@lru_cache
def obtener_configuracion() -> Configuracion:
    return Configuracion()
