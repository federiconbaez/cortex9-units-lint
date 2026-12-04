import json

import pytest

from unitslint.adapters.catalog import AstInferer, build_catalog
from unitslint.adapters.loader import FileLoader, LoadError
from unitslint.adapters.report import GithubReporter, JsonReporter, RuffReporter
from unitslint.domain.model import Finding, Module


def test_loader_nombres_de_modulo_y_exclusiones(tmp_path):
    (tmp_path / "src" / "pkg" / "sub").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "__init__.py").write_text("")
    (tmp_path / "src" / "pkg" / "sub" / "__init__.py").write_text("")
    (tmp_path / "src" / "pkg" / "sub" / "m.py").write_text("x = 1\n")
    (tmp_path / ".venv" / "lib").mkdir(parents=True)
    (tmp_path / ".venv" / "lib" / "z.py").write_text("y = 2\n")
    mods = FileLoader().load([str(tmp_path)])
    assert sorted(m.name for m in mods) == ["pkg", "pkg.sub", "pkg.sub.m"]


def test_loader_archivo_suelto_dentro_de_paquete(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "a.py").write_text("")
    (mod,) = FileLoader().load([str(tmp_path / "pkg" / "a.py")])
    assert mod.name == "pkg.a"


def test_loader_ruta_inexistente_y_duplicados(tmp_path):
    with pytest.raises(LoadError, match="no existe"):
        FileLoader().load([str(tmp_path / "nada")])
    f = tmp_path / "a.py"
    f.write_text("")
    assert len(FileLoader().load([str(f), str(tmp_path)])) == 1


def test_catalogo_tiene_las_apis_basicas():
    cat = build_catalog()
    assert cat.functions["time.sleep"].params[0].unit.name == "s"
    assert cat.functions["time.perf_counter_ns"].returns.name == "ns"
    assert cat.functions["requests.get"].params[1].kw_only
    assert cat.methods["total_seconds"].returns.name == "s"


def test_inferer_sobre_modulos():
    found = AstInferer().infer([Module("m", "m.py", "import time\ndef f(x_ms):\n    time.sleep(x_ms)\n")])
    assert [(f.line, f.code) for f in found] == [(3, "UL004")]


F = [Finding("a.py", 3, 5, "UL001", "suma con escalas distintas")]


def test_reportes():
    assert (
        RuffReporter().render(F, 2)
        == "a.py:3:5: UL001 suma con escalas distintas\n1 hallazgo en 2 archivos\n"
    )
    assert RuffReporter().render([], 2) == "sin hallazgos en 2 archivos\n"
    data = json.loads(JsonReporter().render(F, 2))
    assert data == {"files": 2, "findings": [{"path": "a.py", "line": 3, "col": 5, "code": "UL001",
                                              "message": "suma con escalas distintas"}]}  # fmt: skip
    assert (
        GithubReporter().render(F, 2)
        == "::error file=a.py,line=3,col=5,title=UL001::suma con escalas distintas\n"
    )
    assert GithubReporter().render([], 2) == ""
