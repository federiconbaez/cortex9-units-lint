"""Carga de archivos `.py` y nombres de módulo con puntos relativos a la raíz del proyecto."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from unitslint.domain.model import Module

SKIP = {".git", ".venv", "venv", "__pycache__", "node_modules", ".tox", ".mypy_cache", ".ruff_cache", "build",
        "dist", "site-packages"}  # fmt: skip


class LoadError(Exception):
    pass


def _root_of(path: Path) -> Path:
    """Primer directorio hacia arriba que no es un paquete (no tiene `__init__.py`)."""
    d = path.parent if path.is_file() else path
    while (d / "__init__.py").exists() and d.parent != d:
        d = d.parent
    return d


def _module_name(file: Path, root: Path) -> str:
    rel = file.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if parts and parts[0] == "src" and len(parts) > 1:
        parts = parts[1:]
    return ".".join(parts) or file.stem


class FileLoader:
    def load(self, paths: Sequence[str]) -> list[Module]:
        out: list[Module] = []
        seen: set[Path] = set()
        for raw in paths:
            p = Path(raw)
            if not p.exists():
                raise LoadError(f"no existe: {raw}")
            files = (
                [p]
                if p.is_file()
                else sorted(
                    f for f in p.rglob("*.py") if not any(part in SKIP for part in f.relative_to(p).parts)
                )
            )
            root = _root_of(p) if p.is_file() else p
            for f in files:
                rf = f.resolve()
                if rf in seen:
                    continue
                seen.add(rf)
                base = _root_of(f) if p.is_file() else root
                try:
                    text = f.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError) as e:
                    raise LoadError(f"{f}: no se pudo leer ({e})") from e
                out.append(Module(_module_name(f, base), str(f), text))
        return out
