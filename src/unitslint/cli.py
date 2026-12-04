"""CLI de unitslint."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from unitslint import __version__
from unitslint.adapters.catalog import AstInferer
from unitslint.adapters.loader import FileLoader, LoadError
from unitslint.adapters.report import GithubReporter, JsonReporter, RuffReporter
from unitslint.app import lint
from unitslint.domain.model import CODES, SourceError
from unitslint.domain.units import NAMED, SUFFIXES
from unitslint.ports import Reporter

EPILOG = """unidades: por sufijo del nombre (timeout_ms, size_bytes, heading_deg, rate_bytes_per_s), por anotación
(`x = f()  # unit: ms`, Annotated[float, "unit:ms"], `def f(x):  # unit: x=ms, return=s`) y por catálogo
(time.sleep espera s, math.sin espera rad, requests.get(timeout=) espera s).
supresión: `# noqa: UL001`, `# noqa` o `# unitslint: ignore` en la línea.
códigos de salida: 0 sin hallazgos, 1 hay hallazgos, 2 error."""


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="unitslint",
        description="Encuentra bugs de unidades (ms contra s, bytes contra KiB, grados contra radianes) "
        "por interpretación abstracta, sin cambiar el código.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=f"unitslint {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="analizar archivos o directorios", epilog=EPILOG,
                       formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    c.add_argument("paths", nargs="+", help="archivos .py o directorios")
    c.add_argument("--format", choices=["ruff", "json", "github"], default="ruff", help="formato de salida")
    c.add_argument("--json", action="store_true", help="atajo de --format json")
    c.add_argument("--select", default="", help="códigos a reportar, separados por coma (UL001,UL004)")
    c.add_argument("--exit-zero", action="store_true", help="salir con 0 aunque haya hallazgos")
    sub.add_parser("units", help="listar las unidades y los sufijos reconocidos")
    sub.add_parser("rules", help="listar las reglas")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = parser().parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    if args.cmd == "units":
        for unit in NAMED:
            aliases = sorted(a for a, u in SUFFIXES.items() if u is unit)
            print(f"{unit.name:8} {', '.join('_' + a for a in aliases)}")
        return 0
    if args.cmd == "rules":
        for code, text in CODES.items():
            print(f"{code}  {text}")
        return 0
    select = {s.strip().upper() for s in args.select.split(",") if s.strip()}
    unknown = select - CODES.keys()
    if unknown:
        print(f"unitslint: códigos desconocidos: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    try:
        result = lint(args.paths, FileLoader(), AstInferer(), select)
    except (LoadError, SourceError) as e:
        print(f"unitslint: {e}", file=sys.stderr)
        return 2
    fmt = "json" if args.json else args.format
    reporters: dict[str, Reporter] = {
        "ruff": RuffReporter(),
        "json": JsonReporter(),
        "github": GithubReporter(),
    }
    reporter = reporters[fmt]
    sys.stdout.write(reporter.render(result.findings, result.files))
    return 1 if result.findings and not args.exit_zero else 0


if __name__ == "__main__":
    sys.exit(main())
