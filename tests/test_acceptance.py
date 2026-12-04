"""Aceptación: 15 de 15 bugs sembrados con el código y la línea esperados, 0 falsos positivos en el proyecto
limpio. Lo esperado sale de los comentarios `# esperado: ULxxx` de los propios archivos."""

import re
from pathlib import Path

from unitslint.adapters.catalog import AstInferer
from unitslint.adapters.loader import FileLoader
from unitslint.app import lint

ROOT = Path(__file__).resolve().parent.parent / "examples"
MARK = re.compile(r"#\s*esperado:\s*(UL\d{3})")


def _expected(base: Path) -> set[tuple[str, int, str]]:
    out = set()
    for f in sorted(base.rglob("*.py")):
        for i, line in enumerate(f.read_text().splitlines(), start=1):
            m = MARK.search(line)
            if m:
                out.add((str(f), i, m.group(1)))
    return out


def test_sembrados_15_de_15():
    base = ROOT / "sembrados"
    expected = _expected(base)
    result = lint([str(base)], FileLoader(), AstInferer())
    got = {(f.path, f.line, f.code) for f in result.findings}
    hits = expected & got
    print(f"RESULTADO sembrados: {len(hits)}/{len(expected)} detectados, {len(got - expected)} de más")
    for f in result.findings:
        print(f"SEMBRADO {Path(f.path).name}:{f.line} {f.code} {f.message}")
    assert len(expected) == 15
    assert got == expected


def test_limpio_sin_falsos_positivos():
    base = ROOT / "limpio"
    result = lint([str(base)], FileLoader(), AstInferer())
    print(f"RESULTADO limpio: {len(result.findings)} hallazgos en {result.files} archivos")
    assert result.findings == []
    assert not _expected(base)
