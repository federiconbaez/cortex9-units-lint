"""Reportes: texto compatible con ruff, JSON y anotaciones de GitHub Actions."""

from __future__ import annotations

import json
from collections.abc import Sequence

from unitslint.domain.model import Finding


class RuffReporter:
    def render(self, findings: Sequence[Finding], files: int) -> str:
        lines = [f"{f.path}:{f.line}:{f.col}: {f.code} {f.message}" for f in findings]
        noun = "hallazgo" if len(findings) == 1 else "hallazgos"
        lines.append(
            f"{len(findings)} {noun} en {files} archivos"
            if findings
            else f"sin hallazgos en {files} archivos"
        )
        return "\n".join(lines) + "\n"


class JsonReporter:
    def render(self, findings: Sequence[Finding], files: int) -> str:
        data = {
            "files": files,
            "findings": [
                {"path": f.path, "line": f.line, "col": f.col, "code": f.code, "message": f.message}
                for f in findings
            ],
        }
        return json.dumps(data, ensure_ascii=False) + "\n"


class GithubReporter:
    def render(self, findings: Sequence[Finding], files: int) -> str:
        out = [
            f"::error file={f.path},line={f.line},col={f.col},title={f.code}::{f.message}" for f in findings
        ]
        return "\n".join(out) + ("\n" if out else "")
