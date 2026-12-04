import pytest

from tests.helpers import codes, run
from unitslint.domain.model import SourceError


def test_suma_comparacion_y_dimensiones():
    assert codes("""
    def f(a_ms, b_s, n_bytes):
        x = a_ms + b_s
        y = a_ms < b_s
        z = n_bytes - b_s
    """) == [(3, "UL001"), (4, "UL001"), (5, "UL002")]


def test_literales_son_compatibles():
    assert (
        codes("""
    def f(a_ms):
        if a_ms > 0:
            return a_ms + 5
        return -a_ms
    """)
        == []
    )


def test_propagacion_por_variable_sin_sufijo():
    assert codes("""
    import time
    def f(budget_ms):
        t0 = time.monotonic()
        dt = time.monotonic() - t0
        return dt > budget_ms
    """) == [(6, "UL001")]


def test_conversiones_correctas_e_inversas():
    assert codes("""
    def f(t_s, t_ms):
        a_ms = t_s * 1000
        b_s = t_ms / 1000
        c_ms = 1000 * t_s
        d_ms = t_s / 1000
    """) == [(6, "UL003")]


def test_constante_de_modulo_como_factor():
    assert (
        codes("""
    MS_PER_S = 1000
    K = MS_PER_S * 60
    def f(t_s, t_mins):
        a_ms = t_s * MS_PER_S
        b_ms = t_mins * K
    """)
        == []
    )


def test_escalado_conserva_la_unidad():
    assert (
        codes("""
    def f(espera_s, factor):
        doble_s = espera_s * 2
        mitad_s = espera_s / 2
        x_s = espera_s * factor
    """)
        == []
    )


def test_ramas_distintas_dan_top_no_error():
    assert (
        codes("""
    def f(flag, a_ms, b_s):
        if flag:
            v = a_ms
        else:
            v = b_s
        return v + a_ms
    """)
        == []
    )


def test_ramas_iguales_conservan_la_unidad():
    assert codes("""
    def f(flag, a_ms, b_s):
        if flag:
            v = a_ms
        else:
            v = a_ms * 2
        return v + b_s
    """) == [(7, "UL001")]


def test_bucle_hasta_punto_fijo():
    assert codes("""
    def f(xs, limite_s):
        total = 0
        for x_ms in xs:
            total = total + x_ms
        return total > limite_s
    """) == [(6, "UL001")]


def test_while_y_try_y_match():
    assert codes("""
    def f(a_ms, b_s, cmd):
        v = a_ms
        while v < 10:
            v = v + 1
        try:
            w = b_s
        except ValueError:
            w = b_s
        match cmd:
            case 1:
                z = a_ms
            case _:
                z = a_ms
        return v + w, z + a_ms
    """) == [(15, "UL001")]


def test_aug_assign():
    assert codes("""
    def f(xs, d_ms):
        total_s = 0
        total_s += d_ms
        cuenta = 0
        cuenta += 1
    """) == [(4, "UL001")]


def test_asignacion_a_atributo_y_declaracion_en_init():
    assert codes("""
    class C:
        def __init__(self, t_s, t):
            self.limite_ms = t_s
            self.espera = t  # unit: ms
        def g(self, x_s):
            self.espera = x_s
            return self.espera + x_s
    """) == [(4, "UL003"), (7, "UL003"), (8, "UL001")]


def test_retorno_declarado_por_nombre_anotacion_y_comentario():
    assert codes("""
    import time
    from typing import Annotated
    def elapsed_ms(t0_s):
        return time.monotonic() - t0_s
    def g(t0) -> Annotated[float, "unit:ms"]:
        return time.time()
    def h(t_ms):  # unit: return=s
        return t_ms
    """) == [(5, "UL005"), (7, "UL005"), (9, "UL005")]


def test_retorno_inferido_se_usa_en_el_llamador():
    assert codes("""
    import time
    def ahora():
        return time.time()
    def doble():
        return ahora() * 2
    def f(t_ms):
        return doble() - t_ms
    """) == [(8, "UL001")]


def test_argumentos_posicionales_keyword_y_por_defecto():
    assert codes("""
    def esperar(delay_s, *, tope_ms=0):
        return delay_s
    def f(x_ms, y_s):
        esperar(x_ms)
        esperar(y_s, tope_ms=y_s)
    def g(timeout_s=5_000.0, limite_ms=None, otro_s=10):
        return timeout_s
    """) == [(5, "UL004"), (6, "UL004")]


def test_default_con_unidad_y_closure():
    assert codes("""
    DEFAULT_MS = 500
    def g(timeout_s=DEFAULT_MS):
        return timeout_s
    def h(x_ms, y_s=None):
        def k(z_s=x_ms):
            return z_s
        return k
    """) == [(3, "UL003"), (6, "UL003")]


def test_retorno_desconocido_no_reporta():
    assert (
        codes("""
    import time
    def elapsed_ms(t0):
        return time.monotonic() - t0
    """)
        == []
    )


def test_parametro_por_comentario_de_def_y_annotated():
    assert codes("""
    from typing import Annotated
    def f(espera, tope):  # unit: espera=ms, tope=s
        return espera + tope
    def g(x: Annotated[float, "KiB"], n_bytes):
        return x < n_bytes
    """) == [(4, "UL001"), (6, "UL001")]


def test_llamada_entre_modulos_e_imports_relativos():
    lib = ("pkg.lib", "def wait(delay_s):\n    return delay_s\n")
    init = ("pkg.__init__", "")
    use = (
        "pkg.use",
        "from .lib import wait\nfrom . import lib\n\ndef f(x_ms):\n    wait(x_ms)\n    lib.wait(x_ms)\n",
    )
    findings = run("", lib, init, use)
    assert [(f.path, f.line, f.code) for f in findings] == [
        ("pkg/use.py", 5, "UL004"),
        ("pkg/use.py", 6, "UL004"),
    ]


def test_constructor_y_metodo_por_self():
    assert codes("""
    class Pool:
        def __init__(self, idle_s):
            self.idle_s = idle_s
        def sleep(self, pausa_ms):
            return pausa_ms
        def tick(self, t_s):
            return self.sleep(t_s)
    def f(t_ms):
        return Pool(t_ms)
    """) == [(8, "UL004"), (10, "UL004")]


def test_catalogo_stdlib_y_keywords_desconocidos():
    assert codes("""
    import math, time, asyncio
    from datetime import timedelta as td
    import requests as rq
    async def f(a_deg, t_ms, cfg, otro):
        math.cos(a_deg)
        time.sleep(t_ms / 1000)
        await asyncio.sleep(t_ms)
        td(seconds=t_ms)
        rq.post("u", timeout=t_ms)
        cfg.configure(delay_ms=t_ms, timeout=t_ms, retry_seconds=t_ms)
        otro.settimeout(t_ms)
    """) == [(6, "UL004"), (8, "UL004"), (9, "UL004"), (10, "UL004"), (11, "UL004"), (12, "UL004")]


def test_min_max_abs_round_len():
    assert codes("""
    def f(a_ms, b_s, xs):
        x = min(a_ms, b_s)
        y = max(a_ms, 0, a_ms * 2)
        z = round(abs(a_ms)) + b_s
        w = len(xs) * b_s + b_s
        q = max(xs)
    """) == [(3, "UL001"), (5, "UL001")]


def test_cociente_de_escalas_distintas():
    assert codes("""
    def f(hecho_ms, total_s, a_bytes, b_bytes, d_s):
        p = hecho_ms / total_s
        q = a_bytes / b_bytes
        r = a_bytes / d_s
        return 1 / d_s
    """) == [(3, "UL001")]


def test_supresion_noqa():
    assert codes("""
    def f(a_ms, b_s):
        x = a_ms + b_s  # noqa: UL001
        y = a_ms + b_s  # noqa
        z = a_ms + b_s  # unitslint: ignore
        w = a_ms + b_s  # noqa: UL002
    """) == [(6, "UL001")]


def test_tuplas_comprensiones_y_walrus():
    assert codes("""
    def f(a_ms, b_s, xs):
        x_ms, y_s = b_s, a_ms
        p, q = xs
        r = [v + b_s for v in xs if a_ms < b_s]
        if (n := a_ms) > b_s:
            pass
    """) == [(3, "UL003"), (3, "UL003"), (5, "UL001"), (6, "UL001")]


def test_sintaxis_invalida():
    with pytest.raises(SourceError, match="sintaxis inválida"):
        run("def f(:\n")


def test_mensaje_con_factor_y_columna():
    (f,) = run("def f(a_ms, b_s):\n    return a_ms + b_s\n")
    assert (f.line, f.col) == (2, 12)
    assert f.message == "suma con escalas distintas de tiempo: ms y s (multiplicá por 1000 el lado en s)"
    (g,) = run("def f(a_ms, b_s):\n    b_s = a_ms\n")
    assert g.message == "`b_s` se declara en s y recibe ms (dividí por 1000)"
