"""Admin review 2026-12 #1: every audited action is registered and has an en/ky/ru label.

The source of `app/` is read with `ast`: every call to `audit.record(...)` and to the helpers that pass an action
through to it (found by following parameters named `action` / `audit_action`) must resolve to string constants that
are all in `app.lms.audit.actions.AUDIT_ACTIONS`; each registered action must have a label in all three dictionaries.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import app as app_pkg
from app.lms.audit.actions import AUDIT_ACTIONS, label_key

APP = Path(app_pkg.__file__).parent
I18N = APP.parent.parent / "frontend" / "src" / "lib" / "i18n"
ACTION_PARAMS = ("action", "audit_action")


def _func_name(call: ast.Call) -> str:
    f = call.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def _params(fn) -> list[str]:
    a = fn.args
    return [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]


class _Scan(ast.NodeVisitor):
    """Collects (call, enclosing function) pairs for one module."""

    def __init__(self):
        self.stack: list = []
        self.calls: list[tuple[ast.Call, object]] = []
        self.functions: list = []

    def visit_FunctionDef(self, node):
        self.functions.append(node)
        self.stack.append(node)
        self.generic_visit(node)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        self.calls.append((node, self.stack[-1] if self.stack else None))
        self.generic_visit(node)


def _load():
    mods, consts = [], {}
    for p in sorted(APP.rglob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in tree.body:
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        consts.setdefault(t.id, set()).add(n.value.value)
        s = _Scan()
        s.visit(tree)
        mods.append((p, s))
    return mods, consts


def _local_values(fn, name: str) -> list[ast.expr]:
    return [n.value for n in ast.walk(fn) if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]


def _action_exprs(call: ast.Call, writers: dict[str, set[int]]) -> list[ast.expr]:
    out = [k.value for k in call.keywords if k.arg in ACTION_PARAMS]
    for i in writers.get(_func_name(call), ()):
        if len(call.args) > i:
            out.append(call.args[i])
    return out


def _resolve(expr, fn, consts, found: set[str], passthrough: set[str], unresolved: list[str], where: str, depth=0):
    if depth > 5:
        unresolved.append(where)
        return
    if isinstance(expr, ast.Constant):
        if isinstance(expr.value, str):
            found.add(expr.value)
        elif expr.value is not None:
            unresolved.append(where)
    elif isinstance(expr, ast.IfExp):
        for e in (expr.body, expr.orelse):
            _resolve(e, fn, consts, found, passthrough, unresolved, where, depth + 1)
    elif isinstance(expr, ast.BoolOp):
        for e in expr.values:
            _resolve(e, fn, consts, found, passthrough, unresolved, where, depth + 1)
    elif isinstance(expr, ast.Name):
        if fn is not None and expr.id in _params(fn):
            passthrough.add(expr.id)  # a writer's own parameter: its callers are checked instead
        elif fn is not None and _local_values(fn, expr.id):
            for e in _local_values(fn, expr.id):
                _resolve(e, fn, consts, found, passthrough, unresolved, where, depth + 1)
        elif expr.id in consts:
            found.update(consts[expr.id])
        else:
            unresolved.append(where)
    elif isinstance(expr, ast.Attribute) and expr.attr in consts:
        found.update(consts[expr.attr])
    else:
        unresolved.append(where)


def collect_audit_actions() -> tuple[set[str], list[str]]:
    mods, consts = _load()
    writers: dict[str, set[int]] = {"record": set()}  # audit.service.record takes keyword arguments only
    changed = True
    while changed:  # a function is a writer when it passes its own action parameter to a writer
        changed = False
        for _, s in mods:
            for call, fn in s.calls:
                if fn is None or _func_name(call) not in writers:
                    continue
                passthrough: set[str] = set()
                for e in _action_exprs(call, writers):
                    _resolve(e, fn, consts, set(), passthrough, [], "")
                params = [x.arg for x in fn.args.posonlyargs + fn.args.args]
                for name in passthrough & set(ACTION_PARAMS):
                    idx = {params.index(name)} if name in params else set()
                    if fn.name not in writers or not idx <= writers[fn.name]:
                        writers.setdefault(fn.name, set()).update(idx)
                        changed = True
    found: set[str] = set()
    unresolved: list[str] = []
    for p, s in mods:
        rel = p.relative_to(APP)
        for call, fn in s.calls:
            if _func_name(call) in writers:
                for e in _action_exprs(call, writers):
                    _resolve(e, fn, consts, found, set(), unresolved, f"{rel}:{call.lineno}")
        for fn in s.functions:  # defaults of a writer's action parameter (invitations: "invitation_created")
            if fn.name not in writers:
                continue
            a = fn.args
            pos = a.posonlyargs + a.args
            pairs = list(zip(pos[len(pos) - len(a.defaults):], a.defaults)) + list(zip(a.kwonlyargs, a.kw_defaults))
            for arg, d in pairs:
                if arg.arg in ACTION_PARAMS and d is not None:
                    _resolve(d, fn, consts, found, set(), unresolved, f"{rel}:{fn.lineno}")
    return found, unresolved


def _labels(lang: str) -> dict:
    data = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    return data["platformAdmin"]["auditActions"]


def test_every_audit_write_uses_a_registered_action():
    found, unresolved = collect_audit_actions()
    assert not unresolved, f"audit action not a string constant (register it in audit/actions.py): {unresolved}"
    assert len(found) >= 80, sorted(found)  # the scan really sees the call sites
    missing = sorted(found - AUDIT_ACTIONS)
    assert not missing, f"add these to app/lms/audit/actions.py AUDIT_ACTIONS and label them: {missing}"


def test_every_registered_action_has_a_label_in_three_languages():
    keys = [label_key(a) for a in AUDIT_ACTIONS]
    assert len(keys) == len(set(keys)), "two actions share one label key"
    for lang in ("en", "ky", "ru"):
        labels = _labels(lang)
        missing = sorted(a for a in AUDIT_ACTIONS if not str(labels.get(label_key(a), "")).strip())
        assert not missing, f"{lang}.json platformAdmin.auditActions has no label for: {missing}"
        raw = sorted(a for a in AUDIT_ACTIONS if labels.get(label_key(a)) in (a, label_key(a)))
        assert not raw, f"{lang}.json label is the raw code: {raw}"
