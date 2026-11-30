"""Base comun de esquemas de entrada: rechazan campos desconocidos y recortan espacios."""

from pydantic import BaseModel, ConfigDict


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
