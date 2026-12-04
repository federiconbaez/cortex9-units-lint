"""Tipos del dominio: módulos, firmas, catálogo de APIs conocidas y hallazgos."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from unitslint.domain.units import Unit, Value

CODES: dict[str, str] = {
    "UL001": "escalas distintas de la misma dimensión",
    "UL002": "dimensiones distintas",
    "UL003": "asignación con unidad distinta de la declarada",
    "UL004": "argumento con unidad distinta del parámetro",
    "UL005": "return con unidad distinta de la declarada",
}


@dataclass(frozen=True)
class Module:
    name: str  # nombre con puntos (`paquete.modulo`)
    path: str
    text: str


@dataclass(frozen=True)
class Param:
    name: str
    unit: Unit | None
    kw_only: bool = False


@dataclass(frozen=True)
class Signature:
    params: tuple[Param, ...] = ()
    returns: Value | None = None
    # Los métodos llamados como `obj.m(...)` no reciben el primer parámetro explícito.
    bound: bool = False


@dataclass(frozen=True)
class Catalog:
    """APIs fuera del proyecto: por nombre calificado (`time.sleep`) y por nombre de método (`settimeout`)."""

    functions: Mapping[str, Signature] = field(default_factory=dict)
    methods: Mapping[str, Signature] = field(default_factory=dict)


@dataclass(frozen=True, order=True)
class Finding:
    path: str
    line: int
    col: int
    code: str
    message: str


class SourceError(Exception):
    """Un módulo no se pudo analizar (sintaxis inválida)."""
