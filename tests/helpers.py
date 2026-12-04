import textwrap

from unitslint.adapters.catalog import build_catalog
from unitslint.domain.interp import analyze
from unitslint.domain.model import Module


def run(src: str, *extra: tuple[str, str]):
    mods = [Module("m", "m.py", textwrap.dedent(src))]
    mods += [Module(name, name.replace(".", "/") + ".py", textwrap.dedent(text)) for name, text in extra]
    return analyze(mods, build_catalog())


def codes(src: str, *extra: tuple[str, str]):
    return [(f.line, f.code) for f in run(src, *extra)]
