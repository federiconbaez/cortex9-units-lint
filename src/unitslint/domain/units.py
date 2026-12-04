"""Retículo de unidades: ⊤, NUM (literal) y unidades concretas con dimensiones y escala."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

Dims = tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class Unit:
    """Unidad concreta: el número n representa la cantidad n·scale en la base de `dims`."""

    dims: Dims
    scale: float
    name: str

    def same_dims(self, other: Unit) -> bool:
        return self.dims == other.dims

    def same(self, other: Unit) -> bool:
        return self.dims == other.dims and math.isclose(self.scale, other.scale, rel_tol=1e-9)


@dataclass(frozen=True)
class Num:
    """Literal o expresión de literales: compatible con cualquier unidad."""

    value: float | None = None


@dataclass(frozen=True)
class Top:
    """Sin información."""


TOP = Top()
NUM = Num()
Value = Unit | Num | Top


def _u(dim: str, scale: float, name: str) -> Unit:
    return Unit(((dim, 1),), scale, name)


# Unidades con nombre. La primera es el nombre canónico que se muestra.
_TABLE: list[tuple[Unit, tuple[str, ...]]] = [
    (_u("tiempo", 1e-9, "ns"), ("ns", "nanos", "nanoseconds", "nsec")),
    (_u("tiempo", 1e-6, "µs"), ("us", "µs", "micros", "microseconds", "usec")),
    (_u("tiempo", 1e-3, "ms"), ("ms", "millis", "milliseconds", "msec", "msecs")),
    (_u("tiempo", 1.0, "s"), ("s", "sec", "secs", "seconds")),
    (_u("tiempo", 60.0, "min"), ("mins", "minutes")),
    (_u("tiempo", 3600.0, "h"), ("hr", "hrs", "hours")),
    (_u("tiempo", 86400.0, "días"), ("days",)),
    (_u("datos", 0.125, "bits"), ("bits",)),
    (_u("datos", 1.0, "bytes"), ("bytes",)),
    (_u("datos", 1e3, "kB"), ("kb",)),
    (_u("datos", 1024.0, "KiB"), ("kib",)),
    (_u("datos", 1e6, "MB"), ("mb",)),
    (_u("datos", 1024.0**2, "MiB"), ("mib",)),
    (_u("datos", 1e9, "GB"), ("gb",)),
    (_u("datos", 1024.0**3, "GiB"), ("gib",)),
    (_u("ángulo", 1.0, "rad"), ("rad", "rads", "radians")),
    (_u("ángulo", math.pi / 180, "°"), ("deg", "degs", "degrees")),
    (_u("longitud", 1e-3, "mm"), ("mm", "millimeters", "millimetres")),
    (_u("longitud", 1e-2, "cm"), ("cm", "centimeters", "centimetres")),
    (_u("longitud", 1.0, "m"), ("meters", "metres")),
    (_u("longitud", 1e3, "km"), ("km", "kilometers", "kilometres")),
    (Unit((("tiempo", -1),), 1.0, "Hz"), ("hz",)),
    (Unit((("tiempo", -1),), 1e3, "kHz"), ("khz",)),
]

SUFFIXES: dict[str, Unit] = {alias: unit for unit, aliases in _TABLE for alias in aliases}
# `_min`, `_h` y `_m` como sufijo son casi siempre "mínimo", "alto" o "mes": solo valen en anotaciones explícitas.
ANNOTATION_ONLY: dict[str, Unit] = {"min": SUFFIXES["mins"], "h": SUFFIXES["hours"], "m": SUFFIXES["meters"],
                                    "°": SUFFIXES["deg"]}  # fmt: skip
NAMED: tuple[Unit, ...] = tuple(unit for unit, _ in _TABLE)
# Nombres completos que también declaran unidad (además de `algo_<sufijo>`). Solo los inequívocos.
WHOLE = {"seconds", "millis", "milliseconds", "nanoseconds", "microseconds", "minutes", "hours", "days",
         "radians", "degrees", "msec", "usec", "nsec"}  # fmt: skip
_SPLIT = re.compile(r"_+")


def parse(text: str) -> Unit | None:
    """Unidad por su nombre o alias (`ms`, `KiB`, `bytes/s`); None si no se conoce."""
    t = text.strip()
    if "/" in t:
        num, _, den = t.partition("/")
        a, b = parse(num), parse(den)
        return divide(a, b) if a is not None and b is not None else None
    return SUFFIXES.get(t.lower()) or SUFFIXES.get(t) or ANNOTATION_ONLY.get(t.lower())


def from_name(name: str) -> Unit | None:
    """Unidad declarada por un identificador: `timeout_ms`, `sizeBytes` no; `seconds` sí; `ms` solo no."""
    low = name.lower()
    if low in WHOLE:
        return SUFFIXES[low]
    parts = [p for p in _SPLIT.split(low) if p]
    if len(parts) < 2:
        return None
    last = parts[-1]
    # `bytes_per_s`, `bytes_por_s`: tasa. `MS_PER_S` es un factor de conversión: sin dimensión, no es unidad.
    if len(parts) >= 3 and parts[-2] in ("per", "por") and last in SUFFIXES:
        top = SUFFIXES.get(parts[-3])
        rate = divide(top, SUFFIXES[last]) if top is not None else None
        return rate if rate is not None and rate.dims else None
    return SUFFIXES.get(last)


def _combine(a: Dims, b: Dims, sign: int) -> Dims:
    acc: dict[str, int] = dict(a)
    for d, e in b:
        acc[d] = acc.get(d, 0) + sign * e
    return tuple(sorted((d, e) for d, e in acc.items() if e != 0))


def _named(dims: Dims, scale: float) -> str:
    for u in NAMED:
        if u.dims == dims and math.isclose(u.scale, scale, rel_tol=1e-9):
            return u.name
    if not dims:
        return "1"
    parts = []
    for d, e in dims:
        base = {"tiempo": "s", "datos": "bytes", "ángulo": "rad", "longitud": "m"}[d]
        parts.append(base if e == 1 else f"{base}^{e}")
    prefix = "" if math.isclose(scale, 1.0) else f"{scale:g}·"
    return prefix + "·".join(parts)


def multiply(a: Unit, b: Unit) -> Unit:
    return _product(a, b, 1, "·")


def divide(a: Unit, b: Unit) -> Unit:
    return _product(a, b, -1, "/")


def _product(a: Unit, b: Unit, sign: int, op: str) -> Unit:
    dims = _combine(a.dims, b.dims, sign)
    scale = a.scale * b.scale if sign > 0 else a.scale / b.scale
    name = _named(dims, scale)
    if dims and not any(u.name == name for u in NAMED):
        name = f"{a.name}{op}{b.name}"
    return Unit(dims, scale, name)


def convert_by(unit: Unit, factor: float) -> Unit:
    """`unit * factor`: si el resultado es otra unidad con nombre de la misma dimensión es una conversión
    (`s * 1000` → ms); si no, un escalado que conserva la unidad (`s * 2` → s)."""
    if factor == 0 or factor in (1.0, -1.0):
        return unit
    target = unit.scale / abs(factor)
    for u in NAMED:
        if u.dims == unit.dims and math.isclose(u.scale, target, rel_tol=1e-9):
            return u
    return unit


def is_dimensionless(u: Unit) -> bool:
    return not u.dims


def join(a: Value, b: Value) -> Value:
    """Join del retículo: NUM ⊔ u = u (un acumulador que arranca en 0), u ⊔ v = ⊤ si difieren."""
    if isinstance(a, Top) or isinstance(b, Top):
        return TOP
    if isinstance(a, Num):
        return b if isinstance(b, Unit) else (a if a == b else NUM)
    if isinstance(b, Num):
        return a
    return a if a.same(b) else TOP


def factor_between(src: Unit, dst: Unit) -> float:
    """Por cuánto multiplicar un número en `src` para expresarlo en `dst` (misma dimensión)."""
    return src.scale / dst.scale


def describe_factor(src: Unit, dst: Unit) -> str:
    f = factor_between(src, dst)
    if f >= 1 or math.isclose(f, math.pi / 180, rel_tol=1e-9):
        return f"multiplicá por {_fmt(f)}"
    return f"dividí por {_fmt(1 / f)}"


def _fmt(x: float) -> str:
    r = round(x)
    if math.isclose(x, r, rel_tol=1e-9):
        return str(r)
    if math.isclose(x, math.pi / 180, rel_tol=1e-9):
        return "π/180"
    if math.isclose(x, 180 / math.pi, rel_tol=1e-9):
        return "180/π"
    return f"{x:.6g}"
