import json
import subprocess
import sys

from unitslint.cli import main

BAD = "import time\n\ndef f(espera_ms):\n    time.sleep(espera_ms)\n"


def test_exit_codes_y_formatos(tmp_path, capsys):
    f = tmp_path / "a.py"
    f.write_text(BAD)
    assert main(["check", str(f)]) == 1
    assert "UL004" in capsys.readouterr().out
    assert main(["check", str(f), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["findings"][0]["code"] == "UL004"
    assert main(["check", str(f), "--exit-zero"]) == 0
    capsys.readouterr()
    assert main(["check", str(f), "--select", "UL001"]) == 0
    assert "sin hallazgos" in capsys.readouterr().out
    assert main(["check", str(f), "--format", "github"]) == 1
    assert capsys.readouterr().out.startswith("::error file=")


def test_errores(tmp_path, capsys):
    assert main(["check", str(tmp_path / "nada.py")]) == 2
    bad = tmp_path / "b.py"
    bad.write_text("def (:\n")
    assert main(["check", str(bad)]) == 2
    assert "sintaxis inválida" in capsys.readouterr().err
    assert main(["check", str(bad), "--select", "UL999"]) == 2
    assert main(["nada"]) == 2


def test_units_rules_y_help(capsys):
    assert main(["units"]) == 0
    assert "_ms" in capsys.readouterr().out
    assert main(["rules"]) == 0
    assert "UL005" in capsys.readouterr().out
    assert main(["--help"]) == 0


def test_entry_point_instalado(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("def f(a_s):\n    return a_s\n")
    r = subprocess.run(
        [sys.executable, "-m", "unitslint.cli", "check", str(f)], capture_output=True, text=True
    )
    assert r.returncode == 0, r.stderr
