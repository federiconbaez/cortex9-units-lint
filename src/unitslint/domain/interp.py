"""Intérprete abstracto sobre el AST de Python con el retículo de unidades.

Tres fases sobre el proyecto entero: (1) índice de módulos, imports, funciones y declaraciones; (2) punto fijo
de los retornos no declarados, sin reportar; (3) interpretación de cada cuerpo, reportando.
"""

from __future__ import annotations

import ast
import re
import tokenize
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from unitslint.domain.model import Catalog, Finding, Module, Param, Signature, SourceError
from unitslint.domain.units import (
    NUM,
    TOP,
    Num,
    Top,
    Unit,
    Value,
    convert_by,
    describe_factor,
    divide,
    from_name,
    join,
    multiply,
    parse,
)

Env = dict[str, Value]
FuncNode = ast.FunctionDef | ast.AsyncFunctionDef
_UNIT_COMMENT = re.compile(r"#\s*units?:\s*(.+)$")
_NOQA = re.compile(r"#\s*(noqa(?::\s*(?P<codes>[A-Z0-9, ]+))?|unitslint:\s*ignore)", re.IGNORECASE)
_ONE = Unit((), 1.0, "1")


@dataclass
class _Func:
    qual: str
    module: _Mod
    node: FuncNode
    cls: str | None
    params: tuple[Param, ...]
    declared_return: Unit | None
    method: bool
    inferred: Value = TOP


@dataclass
class _Mod:
    mod: Module
    tree: ast.Module
    imports: dict[str, str] = field(default_factory=dict)
    comments: dict[int, str] = field(default_factory=dict)
    noqa: dict[int, frozenset[str] | None] = field(default_factory=dict)
    globals: Env = field(default_factory=dict)
    attr_decl: dict[tuple[str, str], Unit] = field(default_factory=dict)  # (clase, atributo) → unidad


def analyze(modules: Sequence[Module], catalog: Catalog, rounds: int = 4) -> list[Finding]:
    return _Project(modules, catalog).run(rounds)


def _annotation_unit(node: ast.expr | None) -> Unit | None:
    """`Annotated[float, "unit:ms"]` o `Annotated[float, "ms"]`."""
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Tuple):
        base = node.value
        name = base.attr if isinstance(base, ast.Attribute) else base.id if isinstance(base, ast.Name) else ""
        if name == "Annotated":
            for meta in node.slice.elts[1:]:
                if isinstance(meta, ast.Constant) and isinstance(meta.value, str):
                    text = meta.value.removeprefix("unit:").strip()
                    unit = parse(text)
                    if unit is not None:
                        return unit
    return None


def _module_package(name: str, path: str) -> str:
    return name if path.endswith("__init__.py") else name.rpartition(".")[0]


class _Project:
    def __init__(self, modules: Sequence[Module], catalog: Catalog) -> None:
        self.catalog = catalog
        self.mods: list[_Mod] = []
        self.funcs: dict[str, _Func] = {}
        self.findings: set[Finding] = set()
        for m in modules:
            try:
                tree = ast.parse(m.text, m.path)
            except SyntaxError as e:
                raise SourceError(f"{m.path}:{e.lineno}: sintaxis inválida ({e.msg})") from e
            pm = _Mod(m, tree)
            self._comments(pm)
            self._imports(pm)
            self.mods.append(pm)
        for pm in self.mods:
            self._collect(pm, pm.tree.body, pm.mod.name, None)

    # ---- fase 1: índice
    def _comments(self, pm: _Mod) -> None:
        lines = iter(pm.mod.text.splitlines(keepends=True))
        try:
            for tok in tokenize.generate_tokens(lambda: next(lines, "")):
                if tok.type == tokenize.COMMENT:
                    line = tok.start[0]
                    pm.comments[line] = tok.string
                    m = _NOQA.search(tok.string)
                    if m:
                        codes = m.group("codes")
                        pm.noqa[line] = (
                            frozenset(c.strip() for c in codes.split(",") if c.strip()) if codes else None
                        )
        except (tokenize.TokenError, IndentationError):
            return

    def _imports(self, pm: _Mod) -> None:
        pkg = _module_package(pm.mod.name, pm.mod.path)
        for node in ast.walk(pm.tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.asname:
                        pm.imports[a.asname] = a.name
                    else:
                        top = a.name.split(".")[0]
                        pm.imports[top] = top
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    parts = pkg.split(".") if pkg else []
                    parts = parts[: len(parts) - (node.level - 1)] if node.level > 1 else parts
                    base = ".".join([*parts, base] if base else parts)
                for a in node.names:
                    if a.name != "*":
                        pm.imports[a.asname or a.name] = f"{base}.{a.name}" if base else a.name

    def _def_comment(self, pm: _Mod, node: FuncNode) -> dict[str, Unit]:
        """`# unit: x=ms, return=s` en la línea del `def` (o en la del `:` si la firma ocupa varias líneas)."""
        out: dict[str, Unit] = {}
        end = node.body[0].lineno if node.body else node.lineno
        for line in range(node.lineno, max(end, node.lineno + 1)):
            m = _UNIT_COMMENT.search(pm.comments.get(line, ""))
            if not m:
                continue
            for part in m.group(1).split(","):
                key, eq, val = part.partition("=")
                unit = parse(val) if eq else None
                if unit is not None:
                    out[key.strip()] = unit
        return out

    def _collect(self, pm: _Mod, body: Iterable[ast.stmt], prefix: str, cls: str | None) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = f"{prefix}.{node.name}"
                decl = self._def_comment(pm, node)
                a = node.args
                is_static = any(
                    isinstance(d, ast.Name) and d.id == "staticmethod" for d in node.decorator_list
                )
                method = cls is not None and not is_static
                params: list[Param] = []
                for arg in [*a.posonlyargs, *a.args]:
                    params.append(Param(arg.arg, self._param_unit(arg, decl)))
                for arg in a.kwonlyargs:
                    params.append(Param(arg.arg, self._param_unit(arg, decl), kw_only=True))
                ret = decl.get("return") or _annotation_unit(node.returns) or from_name(node.name)
                self.funcs[qual] = _Func(qual, pm, node, cls, tuple(params), ret, method)
                self._collect(pm, node.body, f"{qual}.<locals>", None)
                self._self_decls(pm, node, cls)
            elif isinstance(node, ast.ClassDef):
                self._collect(pm, node.body, f"{prefix}.{node.name}", node.name)

    def _param_unit(self, arg: ast.arg, decl: dict[str, Unit]) -> Unit | None:
        return decl.get(arg.arg) or _annotation_unit(arg.annotation) or from_name(arg.arg)

    def _self_decls(self, pm: _Mod, node: FuncNode, cls: str | None) -> None:
        if cls is None:
            return
        for st in ast.walk(node):
            if isinstance(st, (ast.Assign, ast.AnnAssign)):
                targets = st.targets if isinstance(st, ast.Assign) else [st.target]
                unit = self._line_unit(pm, st)
                if unit is None and isinstance(st, ast.AnnAssign):
                    unit = _annotation_unit(st.annotation)
                for t in targets:
                    if (unit is not None and isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name)
                            and t.value.id == "self"):  # fmt: skip
                        pm.attr_decl[(cls, t.attr)] = unit

    def _line_unit(self, pm: _Mod, node: ast.stmt) -> Unit | None:
        m = _UNIT_COMMENT.search(pm.comments.get(node.end_lineno or node.lineno, ""))
        if m and "=" not in m.group(1):
            return parse(m.group(1))
        return None

    # ---- fases 2 y 3
    def run(self, rounds: int) -> list[Finding]:
        for pm in self.mods:
            _Body(self, pm, None, report=False).module()
        for _ in range(rounds):
            changed = False
            for f in self.funcs.values():
                if f.declared_return is not None:
                    continue
                b = _Body(self, f.module, f, report=False)
                b.function()
                new = b.returned if b.returned is not None else TOP
                if new != f.inferred:
                    f.inferred, changed = new, True
            if not changed:
                break
        for pm in self.mods:
            _Body(self, pm, None, report=True).module()
        for f in self.funcs.values():
            _Body(self, f.module, f, report=True).function()
        return sorted(self.findings)

    def report(self, pm: _Mod, node: ast.AST, code: str, msg: str) -> None:
        line = getattr(node, "lineno", 1)
        end = getattr(node, "end_lineno", line) or line
        for ln in range(line, end + 1):
            if ln in pm.noqa:
                codes = pm.noqa[ln]
                if codes is None or code in codes:
                    return
        self.findings.add(Finding(pm.mod.path, line, getattr(node, "col_offset", 0) + 1, code, msg))


def _mismatch(a: Unit, b: Unit) -> tuple[str, str]:
    if a.same_dims(b):
        dim = a.dims[0][0] if len(a.dims) == 1 else "la misma dimensión"
        return (
            "UL001",
            f"escalas distintas de {dim}: {a.name} y {b.name} ({describe_factor(b, a)} el lado en {b.name})",
        )
    return "UL002", f"dimensiones distintas: {a.name} y {b.name}"


def _join_env(a: Env, b: Env) -> Env:
    out = dict(a)
    for k, v in b.items():
        out[k] = join(out[k], v) if k in out else v
    return out


class _Body:
    """Interpretación de un cuerpo (módulo o función) con su entorno local."""

    def __init__(self, proj: _Project, pm: _Mod, func: _Func | None, report: bool) -> None:
        self.p = proj
        self.pm = pm
        self.f = func
        self.reporting = report
        self.env: Env = {}
        self.decl: dict[str, Unit] = {}
        self.returned: Value | None = None
        self.cls = func.cls if func else None

    # ---- entradas
    def module(self) -> None:
        self.env = {}
        self.block(self.pm.tree.body)
        if not self.reporting:
            self.pm.globals = {k: v for k, v in self.env.items() if not isinstance(v, Top)}

    def function(self) -> None:
        f = self.f
        assert f is not None
        node = f.node
        for i, prm in enumerate(f.params):
            if prm.unit is not None:
                self.decl[prm.name] = prm.unit
            elif not (i == 0 and f.method):
                self.env[prm.name] = TOP
        a = node.args
        for arg in (a.vararg, a.kwarg):
            if arg is not None:
                self.env[arg.arg] = TOP
        positional = [*a.posonlyargs, *a.args]
        for arg, default in zip(positional[len(positional) - len(a.defaults) :], a.defaults, strict=True):
            self._check_default(arg, default)
        for arg, kd in zip(a.kwonlyargs, a.kw_defaults, strict=True):
            if kd is not None:
                self._check_default(arg, kd)
        self.block(node.body)
        if self.returned is None:
            self.returned = TOP

    def _check_default(self, arg: ast.arg, default: ast.expr) -> None:
        want = self.decl.get(arg.arg)
        got = self.expr(default)
        if want is not None and isinstance(got, Unit) and not want.same(got):
            self.emit(default, "UL003", f"el valor por defecto de `{arg.arg}` está en {got.name}, "
                      f"se declara {want.name}" + self._hint(want, got))  # fmt: skip

    def emit(self, node: ast.AST, code: str, msg: str) -> None:
        if self.reporting:
            self.p.report(self.pm, node, code, msg)

    @staticmethod
    def _hint(want: Unit, got: Unit) -> str:
        return f" ({describe_factor(got, want)})" if want.same_dims(got) else ""

    # ---- sentencias
    def block(self, body: Iterable[ast.stmt]) -> None:
        for st in body:
            self.stmt(st)

    def _fork(self, body: Iterable[ast.stmt], env: Env) -> Env:
        saved = self.env
        self.env = dict(env)
        self.block(body)
        out, self.env = self.env, saved
        return out

    def _loop(self, body: list[ast.stmt], prepare: ast.expr | None = None) -> None:
        entry = dict(self.env)
        for _ in range(4):
            out = self._fork(body, entry)
            if prepare is not None:
                saved, self.env = self.env, out
                self.expr(prepare)
                out, self.env = self.env, saved
            new = _join_env(entry, out)
            if new == entry:
                break
            entry = new
        self.env = entry

    def stmt(self, st: ast.stmt) -> None:
        if isinstance(st, ast.Assign):
            value = self.expr(st.value)
            line_unit = self.p._line_unit(self.pm, st)
            for t in st.targets:
                if line_unit is not None and isinstance(t, ast.Name):
                    self.decl[t.id] = line_unit
                self.assign(t, value, st.value)
        elif isinstance(st, ast.AnnAssign):
            unit = _annotation_unit(st.annotation) or self.p._line_unit(self.pm, st)
            if unit is not None and isinstance(st.target, ast.Name):
                self.decl[st.target.id] = unit
            if st.value is not None:
                self.assign(st.target, self.expr(st.value), st.value)
        elif isinstance(st, ast.AugAssign):
            current = self.expr(_as_load(st.target))
            value = self.expr(st.value)
            self.assign(st.target, self.binop(st.op, current, value, st), st)
        elif isinstance(st, ast.Expr):
            self.expr(st.value)
        elif isinstance(st, ast.Return):
            self._return(st)
        elif isinstance(st, ast.If):
            self.expr(st.test)
            a = self._fork(st.body, self.env)
            b = self._fork(st.orelse, self.env)
            self.env = _join_env(a, b)
        elif isinstance(st, (ast.For, ast.AsyncFor)):
            self.expr(st.iter)
            self.assign(st.target, TOP, None)
            self._loop(st.body)
            self.block(st.orelse)
        elif isinstance(st, ast.While):
            self.expr(st.test)
            self._loop(st.body, st.test)
            self.block(st.orelse)
        elif isinstance(st, (ast.Try, ast.TryStar)):
            pre = dict(self.env)
            body = self._fork(st.body, self.env)
            ends = [self._fork(st.orelse, body)]
            for h in st.handlers:
                start = _join_env(pre, body)
                if h.name:
                    start[h.name] = TOP
                ends.append(self._fork(h.body, start))
            env = ends[0]
            for e in ends[1:]:
                env = _join_env(env, e)
            self.env = env
            self.block(st.finalbody)
        elif isinstance(st, (ast.With, ast.AsyncWith)):
            for item in st.items:
                self.expr(item.context_expr)
                if item.optional_vars is not None:
                    self.assign(item.optional_vars, TOP, None)
            self.block(st.body)
        elif isinstance(st, ast.Match):
            self.expr(st.subject)
            env = dict(self.env)
            for case in st.cases:
                start = dict(self.env)
                for n in ast.walk(case.pattern):
                    name = getattr(n, "name", None)
                    if isinstance(name, str):
                        start[name] = TOP
                if case.guard is not None:
                    saved, self.env = self.env, start
                    self.expr(case.guard)
                    self.env = saved
                env = _join_env(env, self._fork(case.body, start))
            self.env = env
        elif isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            self.env[st.name] = TOP
            if isinstance(st, ast.ClassDef) and self.f is None:
                saved_cls, self.cls = self.cls, st.name
                self.block(s for s in st.body if not isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)))
                self.cls = saved_cls
        elif isinstance(st, ast.Delete):
            for t in st.targets:
                if isinstance(t, ast.Name):
                    self.env.pop(t.id, None)
        elif isinstance(st, ast.Assert):
            self.expr(st.test)
        elif isinstance(st, ast.Raise) and st.exc is not None:
            self.expr(st.exc)

    def _return(self, st: ast.Return) -> None:
        if st.value is None or (isinstance(st.value, ast.Constant) and st.value.value is None):
            return
        value = self.expr(st.value)
        f = self.f
        if f is None:
            return
        want = f.declared_return
        if want is not None and isinstance(value, Unit) and not want.same(value):
            self.emit(st.value, "UL005", f"`{f.node.name}` declara devolver {want.name} y acá devuelve {value.name}"
                      + self._hint(want, value))  # fmt: skip
        self.returned = value if self.returned is None else join(self.returned, value)

    # ---- asignación
    def declared(self, name: str) -> Unit | None:
        return self.decl.get(name) or from_name(name)

    def assign(self, target: ast.expr, value: Value, src: ast.AST | None) -> None:
        if isinstance(target, ast.Name):
            want = self.declared(target.id)
            if want is not None:
                self._check_assign(target.id, want, value, src or target)
            else:
                self.env[target.id] = value
        elif isinstance(target, ast.Attribute):
            want = from_name(target.attr)
            if want is None and isinstance(target.value, ast.Name) and target.value.id == "self" and self.cls:
                want = self.pm.attr_decl.get((self.cls, target.attr))
            self.expr(target.value)
            if want is not None:
                self._check_assign(_dotted(target) or target.attr, want, value, src or target)
        elif isinstance(target, (ast.Tuple, ast.List)):
            elts = src.elts if isinstance(src, (ast.Tuple, ast.List)) else None
            if (
                elts is not None
                and len(elts) == len(target.elts)
                and not any(isinstance(e, ast.Starred) for e in target.elts)
            ):
                for t, e in zip(target.elts, elts, strict=True):
                    self.assign(t, self._cached(e), e)
            else:
                for t in target.elts:
                    self.assign(t.value if isinstance(t, ast.Starred) else t, TOP, None)
        elif isinstance(target, ast.Subscript):
            self.expr(target.value)
            self.expr(target.slice)

    def _cached(self, node: ast.expr) -> Value:
        saved, self.reporting = self.reporting, False
        try:
            return self.expr(node)
        finally:
            self.reporting = saved

    def _check_assign(self, name: str, want: Unit, value: Value, node: ast.AST) -> None:
        if isinstance(value, Unit) and not want.same(value):
            self.emit(
                node,
                "UL003",
                f"`{name}` se declara en {want.name} y recibe {value.name}" + self._hint(want, value),
            )

    # ---- expresiones
    def name(self, ident: str) -> Value:
        d = self.declared(ident)
        if d is not None:
            return d
        if ident in self.env:
            return self.env[ident]
        return self.pm.globals.get(ident, TOP)

    def expr(self, e: ast.expr) -> Value:
        if isinstance(e, ast.Constant):
            c = e.value
            if isinstance(c, bool) or not isinstance(c, (int, float)):
                return TOP
            return Num(float(c))
        if isinstance(e, ast.Name):
            return self.name(e.id)
        if isinstance(e, ast.Attribute):
            self.expr(e.value)
            unit = from_name(e.attr)
            if unit is None and isinstance(e.value, ast.Name) and e.value.id == "self" and self.cls:
                unit = self.pm.attr_decl.get((self.cls, e.attr))
            return unit if unit is not None else TOP
        if isinstance(e, ast.BinOp):
            return self.binop(e.op, self.expr(e.left), self.expr(e.right), e)
        if isinstance(e, ast.UnaryOp):
            v = self.expr(e.operand)
            if isinstance(e.op, ast.Not):
                return NUM
            if isinstance(e.op, ast.USub) and isinstance(v, Num) and v.value is not None:
                return Num(-v.value)
            return v if isinstance(e.op, (ast.USub, ast.UAdd)) else TOP
        if isinstance(e, ast.Compare):
            values = [self.expr(e.left), *(self.expr(c) for c in e.comparators)]
            ops = e.ops
            for i, op in enumerate(ops):
                if isinstance(op, (ast.Is, ast.IsNot, ast.In, ast.NotIn)):
                    continue
                self._compat(values[i], values[i + 1], e, "comparación")
            return NUM
        if isinstance(e, ast.BoolOp):
            vals = [self.expr(v) for v in e.values]
            out = vals[0]
            for v in vals[1:]:
                out = join(out, v)
            return out
        if isinstance(e, ast.IfExp):
            self.expr(e.test)
            return join(self.expr(e.body), self.expr(e.orelse))
        if isinstance(e, ast.Call):
            return self.call(e)
        if isinstance(e, ast.Await):
            return self.expr(e.value)
        if isinstance(e, ast.NamedExpr):
            v = self.expr(e.value)
            self.assign(e.target, v, e.value)
            return v
        if isinstance(e, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            saved = self.env
            self.env = dict(saved)
            for gen in e.generators:
                self.expr(gen.iter)
                self.assign(gen.target, TOP, None)
                for cond in gen.ifs:
                    self.expr(cond)
            if isinstance(e, ast.DictComp):
                self.expr(e.key)
                self.expr(e.value)
            else:
                self.expr(e.elt)
            self.env = saved
            return TOP
        if isinstance(e, ast.Lambda):
            return TOP
        for child in ast.iter_child_nodes(e):
            if isinstance(child, ast.expr):
                self.expr(child)
        return TOP

    def _compat(self, a: Value, b: Value, node: ast.AST, what: str) -> bool:
        if isinstance(a, Unit) and isinstance(b, Unit) and not a.same(b):
            code, msg = _mismatch(a, b)
            self.emit(node, code, f"{what} con {msg}")
            return False
        return True

    def binop(self, op: ast.operator, a: Value, b: Value, node: ast.AST) -> Value:
        if isinstance(op, (ast.Add, ast.Sub, ast.Mod)):
            what = {ast.Add: "suma", ast.Sub: "resta", ast.Mod: "módulo"}[type(op)]
            if not self._compat(a, b, node, what):
                return TOP
            if isinstance(a, Num) and isinstance(b, Num):
                return _fold(op, a, b)
            if isinstance(a, Unit):
                return a if not isinstance(b, Top) else TOP
            if isinstance(b, Unit):
                return b if isinstance(a, Num) else TOP
            return TOP
        if isinstance(op, ast.Mult):
            if isinstance(a, Num) and isinstance(b, Num):
                return _fold(op, a, b)
            if isinstance(a, Unit) and isinstance(b, Num):
                return convert_by(a, b.value) if b.value is not None else a
            if isinstance(a, Num) and isinstance(b, Unit):
                return convert_by(b, a.value) if a.value is not None else b
            if isinstance(a, Unit) and isinstance(b, Unit):
                return _settle(multiply(a, b))
            return TOP
        if isinstance(op, (ast.Div, ast.FloorDiv)):
            if isinstance(a, Num) and isinstance(b, Num):
                return _fold(op, a, b)
            if isinstance(a, Unit) and isinstance(b, Num):
                return convert_by(a, 1 / b.value) if b.value else a
            if isinstance(a, Num) and isinstance(b, Unit):
                return divide(_ONE, b)
            if isinstance(a, Unit) and isinstance(b, Unit):
                if a.same_dims(b) and not a.same(b):
                    self.emit(node, "UL001", f"cociente de {a.name} entre {b.name}: pasalos a la misma unidad "
                              f"({describe_factor(b, a)} el divisor)")  # fmt: skip
                    return TOP
                return _settle(divide(a, b))
            return TOP
        if isinstance(op, ast.Pow) and isinstance(a, Num) and isinstance(b, Num):
            return _fold(op, a, b)
        return TOP

    # ---- llamadas
    def call(self, e: ast.Call) -> Value:
        args = [self.expr(a.value if isinstance(a, ast.Starred) else a) for a in e.args]
        kwargs = {k.arg: self.expr(k.value) for k in e.keywords if k.arg is not None}
        for k in e.keywords:
            if k.arg is None:
                self.expr(k.value)
        func = e.func
        if isinstance(func, ast.Attribute):
            self.expr(func.value)
        builtin = self._builtin(e, args)
        if builtin is not None:
            return builtin
        sig, label = self.resolve(func)
        if sig is None:
            for k in e.keywords:
                want = from_name(k.arg) if k.arg else None
                got = kwargs.get(k.arg) if k.arg else None
                if want is not None and isinstance(got, Unit) and not want.same(got):
                    self.emit(
                        k.value,
                        "UL004",
                        f"`{k.arg}=` espera {want.name} y recibe {got.name}" + self._hint(want, got),
                    )
            return TOP
        params = list(sig.params)
        if sig.bound and params:
            params = params[1:]
        positional = [p for p in params if not p.kw_only]
        if any(isinstance(a, ast.Starred) for a in e.args):
            positional = []
        for prm, node, got in zip(positional, e.args, args, strict=False):
            self._check_arg(label, prm, got, node)
        by_name = {p.name: p for p in params}
        for k in e.keywords:
            if k.arg is not None and k.arg in by_name:
                self._check_arg(label, by_name[k.arg], kwargs[k.arg], k.value)
        return sig.returns if sig.returns is not None else TOP

    def _check_arg(self, label: str, prm: Param, got: Value, node: ast.AST) -> None:
        want = prm.unit
        if want is not None and isinstance(got, Unit) and not want.same(got):
            self.emit(
                node,
                "UL004",
                f"`{label}` espera `{prm.name}` en {want.name} y recibe {got.name}" + self._hint(want, got),
            )

    def _builtin(self, e: ast.Call, args: list[Value]) -> Value | None:
        func = e.func
        if not isinstance(func, ast.Name) or func.id in self.pm.imports or func.id in self.env:
            return None
        if f"{self.pm.mod.name}.{func.id}" in self.p.funcs:
            return None
        name = func.id
        if name in ("min", "max") and len(args) >= 2:
            out: Value = args[0]
            for i, v in enumerate(args[1:], start=1):
                if not self._compat(args[0], v, e.args[i], f"`{name}`"):
                    return TOP
                out = join(out, v)
            return out
        if name in ("abs", "round", "float", "int") and args:
            v = args[0]
            return v if not isinstance(v, Num) else NUM
        if name == "len":
            return NUM
        return None

    def resolve(self, func: ast.expr) -> tuple[Signature | None, str]:
        dotted = _dotted(func)
        if dotted is None:
            return None, ""
        head, _, rest = dotted.partition(".")
        candidates: list[str] = []
        if head == "self" and self.cls and rest and "." not in rest:
            owner = self.f.qual.rsplit(".", 1)[0] if self.f else f"{self.pm.mod.name}.{self.cls}"
            candidates.append(f"{owner}.{rest}")
        elif head in self.pm.imports:
            base = self.pm.imports[head]
            candidates.append(f"{base}.{rest}" if rest else base)
        elif not rest:
            candidates.append(f"{self.pm.mod.name}.{head}")
        else:
            candidates.append(f"{self.pm.mod.name}.{dotted}")
        for q in candidates:
            f = self.p.funcs.get(q) or self.p.funcs.get(f"{q}.__init__")
            if f is not None:
                bound = f.method
                label = f.node.name if f.node.name != "__init__" else q.rsplit(".", 1)[-1]
                ret: Value = f.declared_return or f.inferred
                if f.node.name == "__init__":
                    ret = TOP
                return Signature(f.params, ret, bound), label
            sig = self.p.catalog.functions.get(q)
            if sig is not None:
                return sig, q
        if isinstance(func, ast.Attribute) and not (head in self.pm.imports and "." not in rest and rest):
            sig = self.p.catalog.methods.get(func.attr)
            if sig is not None:
                return sig, f".{func.attr}()"
        return None, dotted


def _settle(u: Unit) -> Value:
    if not u.dims:
        return NUM if abs(u.scale - 1.0) < 1e-9 else TOP
    return u


def _fold(op: ast.operator, a: Num, b: Num) -> Num:
    x, y = a.value, b.value
    if x is None or y is None:
        return NUM
    try:
        if isinstance(op, ast.Add):
            return Num(x + y)
        if isinstance(op, ast.Sub):
            return Num(x - y)
        if isinstance(op, ast.Mult):
            return Num(x * y)
        if isinstance(op, ast.Div):
            return Num(x / y)
        if isinstance(op, ast.FloorDiv):
            return Num(x // y)
        if isinstance(op, ast.Mod):
            return Num(x % y)
        if isinstance(op, ast.Pow) and abs(y) <= 64:
            return Num(float(x**y))
    except (ZeroDivisionError, OverflowError):
        return NUM
    return NUM


def _dotted(e: ast.expr) -> str | None:
    parts: list[str] = []
    while isinstance(e, ast.Attribute):
        parts.append(e.attr)
        e = e.value
    if isinstance(e, ast.Name):
        parts.append(e.id)
        return ".".join(reversed(parts))
    return None


def _as_load(t: ast.expr) -> ast.expr:
    if isinstance(t, ast.Name):
        return ast.copy_location(ast.Name(t.id, ast.Load()), t)
    return t
