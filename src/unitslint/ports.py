"""Puertos: de dónde sale el código, quién infiere y cómo se reporta."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from unitslint.domain.model import Finding, Module


class SourceLoader(Protocol):
    def load(self, paths: Sequence[str]) -> list[Module]: ...


class Inferer(Protocol):
    def infer(self, modules: Sequence[Module]) -> list[Finding]: ...


class Reporter(Protocol):
    def render(self, findings: Sequence[Finding], files: int) -> str: ...
