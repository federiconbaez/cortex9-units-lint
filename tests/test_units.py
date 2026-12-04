import math

from unitslint.domain.units import (
    NUM,
    SUFFIXES,
    TOP,
    Num,
    convert_by,
    describe_factor,
    divide,
    from_name,
    join,
    multiply,
    parse,
)

MS, S, KIB, BYTES = SUFFIXES["ms"], SUFFIXES["s"], SUFFIXES["kib"], SUFFIXES["bytes"]


def test_sufijos_de_nombres():
    assert from_name("timeout_ms") is MS
    assert from_name("self_delay__s") is S
    assert from_name("size_bytes") is BYTES
    assert from_name("seconds") is S
    assert from_name("heading_deg").name == "°"


def test_sufijos_ambiguos_no_declaran():
    for name in ("x_min", "img_h", "dist_m", "ms", "s", "timeout", "items"):
        assert from_name(name) is None, name


def test_tasas_y_factores():
    rate = from_name("tasa_bytes_per_s")
    assert rate is not None and rate.dims == (("datos", 1), ("tiempo", -1))
    assert from_name("MS_PER_S") is None
    assert from_name("ms_por_s") is None


def test_parse_con_alias_de_anotacion():
    assert parse("ms") is MS
    assert parse("min").name == "min"
    assert parse("h").name == "h"
    assert parse("bytes/s").dims == (("datos", 1), ("tiempo", -1))
    assert parse("furlongs") is None


def test_conversion_por_constante_con_nombre():
    assert convert_by(S, 1000) is MS
    assert convert_by(MS, 1 / 1000) is S
    assert convert_by(KIB, 1024) is BYTES
    assert convert_by(S, 2) is S
    assert convert_by(S, 0) is S


def test_algebra_de_dimensiones():
    rate = divide(BYTES, S)
    back = multiply(rate, S)
    assert back.dims == BYTES.dims and math.isclose(back.scale, 1.0)
    assert back.name == "bytes"


def test_join_del_reticulo():
    assert join(NUM, MS) is MS
    assert join(MS, Num(3.0)) is MS
    assert join(MS, S) is TOP
    assert join(MS, MS) is MS
    assert join(TOP, MS) is TOP
    assert join(Num(1.0), Num(1.0)) == Num(1.0)


def test_factor_legible():
    assert describe_factor(S, MS) == "multiplicá por 1000"
    assert describe_factor(MS, S) == "dividí por 1000"
    assert describe_factor(SUFFIXES["deg"], SUFFIXES["rad"]) == "multiplicá por π/180"
