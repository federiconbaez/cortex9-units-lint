"""Composición: cargar, inferir, filtrar por código."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from unitslint.domain.model import Finding
from unitslint.ports import Inferer, SourceLoader


@dataclass(frozen=True)
class Result:
    findings: list[Finding]
    files: int


def lint(
    paths: Sequence[str], loader: SourceLoader, inferer: Inferer, select: Collection[str] = ()
) -> Result:
    modules = loader.load(paths)
    findings = inferer.infer(modules)
    if select:
        findings = [f for f in findings if f.code in select]
    return Result(findings, len(modules))
