"""Catálogo de APIs con unidades fijas (stdlib, requests, httpx, numpy) y el inferidor que lo usa."""

from __future__ import annotations

from collections.abc import Sequence

from unitslint.domain.interp import analyze
from unitslint.domain.model import Catalog, Finding, Module, Param, Signature
from unitslint.domain.units import SUFFIXES, Unit, Value

S, NS, RAD, DEG, BYTES = SUFFIXES["s"], SUFFIXES["ns"], SUFFIXES["rad"], SUFFIXES["deg"], SUFFIXES["bytes"]


def _sig(
    *params: tuple[str, Unit | None], returns: Value | None = None, kw: Sequence[tuple[str, Unit]] = ()
) -> Signature:
    return Signature(
        tuple(Param(n, u) for n, u in params) + tuple(Param(n, u, kw_only=True) for n, u in kw), returns
    )


def _timedelta() -> Signature:
    units = [("days", SUFFIXES["days"]), ("seconds", S), ("microseconds", SUFFIXES["us"]),
             ("milliseconds", SUFFIXES["ms"]), ("minutes", SUFFIXES["mins"]), ("hours", SUFFIXES["hours"]),
             ("weeks", Unit((("tiempo", 1),), 604800.0, "semanas"))]  # fmt: skip
    return _sig(*units)


def build_catalog() -> Catalog:
    f: dict[str, Signature] = {}
    for name in ("time", "monotonic", "perf_counter", "process_time", "thread_time"):
        f[f"time.{name}"] = _sig(returns=S)
        f[f"time.{name}_ns"] = _sig(returns=NS)
    f["time.sleep"] = _sig(("secs", S))
    f["asyncio.sleep"] = _sig(("delay", S))
    f["asyncio.wait_for"] = _sig(("fut", None), ("timeout", S))
    f["asyncio.wait"] = _sig(("fs", None), kw=[("timeout", S)])
    f["asyncio.timeout"] = _sig(("delay", S))
    f["signal.alarm"] = _sig(("seconds", S))
    f["signal.setitimer"] = _sig(("which", None), ("seconds", S), ("interval", S))
    f["select.select"] = _sig(("rlist", None), ("wlist", None), ("xlist", None), ("timeout", S))
    f["socket.setdefaulttimeout"] = _sig(("timeout", S))
    f["socket.create_connection"] = _sig(("address", None), ("timeout", S))
    f["urllib.request.urlopen"] = _sig(("url", None), ("data", None), ("timeout", S))
    for name in ("run", "call", "check_call", "check_output"):
        f[f"subprocess.{name}"] = _sig(("args", None), kw=[("timeout", S)])
    for lib in ("requests", "httpx"):
        for verb in ("get", "post", "put", "patch", "delete", "head", "options"):
            f[f"{lib}.{verb}"] = _sig(("url", None), kw=[("timeout", S)])
        f[f"{lib}.request"] = _sig(("method", None), ("url", None), kw=[("timeout", S)])
    for mod in ("math", "numpy", "cmath"):
        for name in ("sin", "cos", "tan"):
            f[f"{mod}.{name}"] = _sig(("x", RAD))
        for name in ("asin", "acos", "atan", "arcsin", "arccos", "arctan"):
            f[f"{mod}.{name}"] = _sig(("x", None), returns=RAD)
        f[f"{mod}.atan2"] = _sig(("y", None), ("x", None), returns=RAD)
        f[f"{mod}.arctan2"] = _sig(("y", None), ("x", None), returns=RAD)
        f[f"{mod}.degrees"] = _sig(("x", RAD), returns=DEG)
        f[f"{mod}.radians"] = _sig(("x", DEG), returns=RAD)
    f["numpy.deg2rad"] = _sig(("x", DEG), returns=RAD)
    f["numpy.rad2deg"] = _sig(("x", RAD), returns=DEG)
    f["os.path.getsize"] = _sig(("path", None), returns=BYTES)
    f["os.urandom"] = _sig(("size", BYTES))
    f["datetime.timedelta"] = _timedelta()
    m: dict[str, Signature] = {
        "settimeout": _sig(("timeout", S)),
        "total_seconds": _sig(returns=S),
        "st_size": _sig(returns=BYTES),
    }
    return Catalog(functions=f, methods=m)


class AstInferer:
    """Inferer: el intérprete abstracto del dominio con el catálogo de APIs conocidas."""

    def __init__(self, catalog: Catalog | None = None) -> None:
        self.catalog = catalog or build_catalog()

    def infer(self, modules: Sequence[Module]) -> list[Finding]:
        return analyze(modules, self.catalog)
