"""Rewrite ``openfisca_survey_manager`` imports to OpenFisca-Data-Manager / OpenFisca-Policy.

OpenFisca-Survey-Manager is split into two packages:

- ``openfisca_data_manager``: configuration, survey collections, tables, readers/writers, processing,
  temporary stores and the ``build-collection`` script;
- ``openfisca_policy``: simulations, scenarios, aggregates, calibration, CALMAR, COICOP, matching,
  statistics helpers, variables helpers and legislation "as of" helpers.

This codemod rewrites, in Python files and Jupyter notebooks (code cells):

- ``import openfisca_survey_manager.x.y [as z]``;
- ``from openfisca_survey_manager.x import a, b as c`` (including parenthesised multi-line imports),
  split into several statements when the names now live in different modules;
- ``from openfisca_survey_manager import x`` (submodule imports);
- dotted attribute usages such as ``openfisca_survey_manager.surveys.Survey``.

It only reports (never edits) dependency declarations and string references (``mock.patch`` targets,
logger names...). Unknown or unmappable names are left untouched and listed.

Only the standard library is used: ``ast`` locates the nodes, replacements are applied to the exact
source ranges so that formatting and comments elsewhere are preserved.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import re
import sys
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

OLD = "openfisca_survey_manager"
DM = "openfisca_data_manager"
POL = "openfisca_policy"

DISTRIBUTION_BY_PACKAGE = {DM: "OpenFisca-Data-Manager", POL: "OpenFisca-Policy"}
SUGGESTED_PIN = ">=7.0.0, <8.0.0"

# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------


@dataclass
class Rule:
    """How names of one old module are migrated.

    target: new module equivalent to the whole old module (used for ``import old.module`` and for names
        not listed in ``symbols``); ``None`` when the old module has no single equivalent.
    symbols: explicit mapping ``name -> (new_module, new_name)``.
    passthrough: when True, names not in ``symbols`` keep their name in ``target``; when False they are
        reported as unresolved.
    note: shown in the mapping table and in unresolved reports.
    """

    target: Optional[str]
    symbols: dict = field(default_factory=dict)
    passthrough: bool = True
    note: str = ""


_LEGISLATION_NAMES = (
    "asof",
    "do_nothing",
    "inflate_parameter_leaf",
    "inflate_parameters",
    "parameters_asof",
    "variables_asof",
)
_PATHS_NAMES = (
    "config_ini",
    "default_config_files_directory",
    "is_in_ci",
    "private_run_with_data",
    "test_config_files_directory",
)
_PATHS_RENAMES = {"openfisca_survey_manager_location": "openfisca_data_manager_location"}
_EXCEPTIONS = ("SurveyConfigError", "SurveyIOError", "SurveyManagerError")


def _renames(module: str) -> dict:
    return {old: (module, new) for old, new in _PATHS_RENAMES.items()}


def _same(module: str, names) -> dict:
    return {name: (module, name) for name in names}


def _build_rules() -> dict:
    rules = {}

    # Package root: exceptions (6.x) and the configuration globals of old versions (<= 5.x).
    rules[""] = Rule(
        target=None,
        symbols={
            **_same(DM, _EXCEPTIONS),
            **_same(f"{DM}.config.paths", _PATHS_NAMES),
            **_renames(f"{DM}.config.paths"),
        },
        passthrough=False,
        note="package root: exceptions and legacy configuration globals",
    )

    # Data side: canonical modules (same layout in openfisca_data_manager).
    for rel in (
        "core",
        "core.dataset",
        "core.survey",
        "core.table",
        "io",
        "io.hdf",
        "io.readers",
        "io.writers",
        "processing.cleaning",
        "processing.harmonization",
        "exceptions",
        "config_files_templates",
        "scripts",
        "scripts.build_collection",
        "temporary",
    ):
        rules[rel] = Rule(target=f"{DM}.{rel}")
    rules["core.input_data"] = Rule(
        target=f"{DM}.core.input_data",
        symbols={
            "set_table_in_survey": (f"{DM}.core.input_data", "set_table_in_survey"),
            "load_table": (f"{DM}.core.dataset", "load_table"),
        },
        passthrough=False,
    )
    rules["processing"] = Rule(
        target=f"{DM}.processing",
        symbols={
            "Calibration": (f"{POL}.calibration", "Calibration"),
            "calmar": (f"{POL}.calmar", "calmar"),
            "check_calmar": (f"{POL}.calmar", "check_calmar"),
        },
        note="calibration helpers moved to openfisca_policy",
    )
    # configuration/ (6.x master) and config/ (release/1.0 rename, and the old config.py shim).
    for prefix in ("configuration", "config"):
        rules[prefix] = Rule(target=f"{DM}.config", symbols=_renames(f"{DM}.config"))
        rules[f"{prefix}.models"] = Rule(target=f"{DM}.config.models")
        rules[f"{prefix}.paths"] = Rule(target=f"{DM}.config.paths", symbols=_renames(f"{DM}.config.paths"))

    # Deprecated root shims of the data side.
    rules["paths"] = Rule(target=f"{DM}.config.paths", symbols=_renames(f"{DM}.config.paths"))
    rules["surveys"] = Rule(
        target=f"{DM}.core.survey",
        symbols={
            **_same(f"{DM}.core.survey", ("NoMoreDataError", "Survey")),
            # Older releases re-exported SurveyCollection from surveys.
            "SurveyCollection": (f"{DM}.core.dataset", "SurveyCollection"),
        },
        passthrough=False,
    )
    rules["survey_collections"] = Rule(
        target=f"{DM}.core.dataset", symbols=_same(f"{DM}.core.dataset", ("SurveyCollection",)), passthrough=False
    )
    rules["tables"] = Rule(target=f"{DM}.core.table", symbols=_same(f"{DM}.core.table", ("Table",)), passthrough=False)
    for reader in ("read_sas", "read_spss", "read_dbf"):
        rules[reader] = Rule(
            target=f"{DM}.io.readers", symbols=_same(f"{DM}.io.readers", (reader,)), passthrough=False
        )

    # Policy side: policy/* (6.x canonical) and the deprecated root shims.
    policy_modules = (
        "aggregates",
        "calibration",
        "calmar",
        "coicop",
        "legislation_asof",
        "matching",
        "simulation_builder",
        "simulations",
        "statshelpers",
        "variables",
        "scenarios",
        "scenarios.abstract_scenario",
        "scenarios.reform_scenario",
    )
    rules["policy"] = Rule(target=POL)
    for rel in policy_modules:
        rules[f"policy.{rel}"] = Rule(target=f"{POL}.{rel}")
        if rel != "legislation_asof":
            rules[rel] = Rule(target=f"{POL}.{rel}")
    rules["processing.weights"] = Rule(
        target=None,
        symbols={
            "Calibration": (f"{POL}.calibration", "Calibration"),
            "calmar": (f"{POL}.calmar", "calmar"),
            "check_calmar": (f"{POL}.calmar", "check_calmar"),
        },
        passthrough=False,
        note="split between openfisca_policy.calibration and openfisca_policy.calmar",
    )
    rules["processing.weights.calibration"] = Rule(target=f"{POL}.calibration")
    rules["processing.weights.calmar"] = Rule(target=f"{POL}.calmar")

    # Legislation helpers: common/ (6.x), utils/ (release/1.0 rename), utils.py shim (with load_table).
    for rel in ("common", "common.misc", "utils.misc"):
        rules[rel] = Rule(target=f"{POL}.legislation_asof")
    rules["utils"] = Rule(
        target=None,
        symbols={
            **_same(f"{POL}.legislation_asof", _LEGISLATION_NAMES),
            "load_table": (f"{DM}.core.dataset", "load_table"),
        },
        passthrough=False,
        note="split: legislation helpers -> openfisca_policy.legislation_asof, load_table -> data manager",
    )

    # Test helpers: only set_table_in_survey has a public home.
    for rel in ("input_dataframe_generator", "tests.input_dataframe_generator"):
        rules[rel] = Rule(
            target=None,
            symbols={"set_table_in_survey": (f"{DM}.core.input_data", "set_table_in_survey")},
            passthrough=False,
            note=(
                "make_input_dataframe_by_entity, random_data_generator, randomly_init_variable and "
                "build_input_dataframe_from_test_case have no public equivalent (test helpers)"
            ),
        )
    rules["google_colab"] = Rule(
        target=None, passthrough=False, note="no equivalent (create_raw_data_ini was not ported)"
    )
    return rules


RULES = _build_rules()


def resolve(rel: str, name: str) -> Optional[tuple]:
    """Return ``(new_module, new_name)`` for ``from openfisca_survey_manager[.rel] import name``.

    ``new_module`` is ``""`` when the result is a top-level package (``import new_name``).
    Returns ``None`` when the name cannot be mapped.
    """
    rule = RULES.get(rel)
    if rule is None:
        return None
    if name in rule.symbols:
        return rule.symbols[name]
    sub_rule = RULES.get(f"{rel}.{name}" if rel else name)
    if sub_rule is not None:
        if sub_rule.target is None:
            return None
        parent, _, last = sub_rule.target.rpartition(".")
        return parent, last
    if rule.passthrough and rule.target is not None:
        return rule.target, name
    return None


def _old(rel: str) -> str:
    return f"{OLD}.{rel}" if rel else OLD


def mapping_rows() -> list:
    """Rows ``(old module, name, new location, note)`` describing the complete mapping.

    ``name`` is ``"all names"`` (every name keeps its name in the new module), ``"other names"`` (names not
    listed in the following rows), ``"module import"`` (``import old.module`` only) or a symbol name.
    """
    rows = []
    for rel in sorted(RULES, key=lambda r: (r.split(".")[0] in ("policy",), r)):
        rule = RULES[rel]
        rule_rows = []
        if rule.target is not None:
            names = ("other names" if rule.symbols else "all names") if rule.passthrough else "module import"
            rule_rows.append([_old(rel), names, rule.target, ""])
        elif not rule.symbols:
            rule_rows.append([_old(rel), "module import", "(none)", ""])
        for name, (module, new_name) in sorted(rule.symbols.items()):
            rule_rows.append([_old(rel), name, f"{module}.{new_name}" if module else new_name, ""])
        rule_rows[0][3] = rule.note
        rows.extend(tuple(row) for row in rule_rows)
    return rows


def mapping_table_markdown() -> str:
    """Markdown table of the mapping (pasted in docs/migrate-from-survey-manager.md)."""
    lines = ["| Old module | Name | New location | Note |", "| --- | --- | --- | --- |"]
    for old, name, new, note in mapping_rows():
        lines.append(f"| `{old}` | {name if ' ' in name else f'`{name}`'} | `{new}` | {note} |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Source rewriting
# ---------------------------------------------------------------------------


@dataclass
class Issue:
    path: str
    line: int
    kind: str  # "unresolved", "string", "dependency"
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


@dataclass
class RewriteResult:
    source: str
    imports_rewritten: int = 0
    usages_rewritten: int = 0
    issues: list = field(default_factory=list)
    packages: set = field(default_factory=set)

    @property
    def changed(self) -> bool:
        return self.imports_rewritten + self.usages_rewritten > 0


_NEWLINE_RE = re.compile(r"\r\n|\r|\n")
_STRING_REF_RE = re.compile(r"(?<![\w.])openfisca_survey_manager(?:\.\w+)+")
_MAX_LINE = 100


class _Source:
    """Map ast (line, byte column) positions to string offsets."""

    def __init__(self, text: str):
        self.text = text
        self.line_starts = [0]
        for match in _NEWLINE_RE.finditer(text):
            self.line_starts.append(match.end())
        self.lines = [text[start:end] for start, end in zip(self.line_starts, [*self.line_starts[1:], len(text)])]
        nl = _NEWLINE_RE.search(text)
        self.newline = nl.group(0) if nl else "\n"

    def offset(self, lineno: int, col: int) -> int:
        line = self.lines[lineno - 1]
        return self.line_starts[lineno - 1] + len(line.encode("utf-8")[:col].decode("utf-8", errors="replace"))

    def span(self, node) -> tuple:
        return self.offset(node.lineno, node.col_offset), self.offset(node.end_lineno, node.end_col_offset)

    def prefix(self, node) -> str:
        line = self.lines[node.lineno - 1]
        return line[: len(line.encode("utf-8")[: node.col_offset].decode("utf-8", errors="replace"))]


def _is_old(module: Optional[str]) -> bool:
    return module is not None and (module == OLD or module.startswith(OLD + "."))


def _rel(module: str) -> str:
    return module[len(OLD) + 1 :] if module != OLD else ""


def _alias_text(name: str, asname: Optional[str]) -> str:
    return f"{name} as {asname}" if asname and asname != name else name


def _from_statement(module: str, names: list, indent: str, inline: bool) -> str:
    single = f"from {module} import {', '.join(names)}"
    if inline or len(indent) + len(single) <= _MAX_LINE:
        return single
    inner = "".join(f"{indent}    {name},\n" for name in names)
    return f"from {module} import (\n{inner}{indent})"


def _package(module: str) -> str:
    return module.split(".")[0]


def _dotted_parts(node) -> Optional[list]:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return parts[::-1]
    return None


class _Rewriter:
    def __init__(self, text: str, path: str, line_offset: int = 0):
        self.src = _Source(text)
        self.path = path
        self.line_offset = line_offset
        self.result = RewriteResult(source=text)
        self.replacements = []  # (start, end, text)

    def issue(self, line: int, kind: str, message: str) -> None:
        self.result.issues.append(Issue(self.path, line + self.line_offset, kind, message))

    def join(self, node, lines: list) -> str:
        prefix = self.src.prefix(node)
        if prefix.strip():
            return "; ".join(lines)
        # Comments inside a parenthesised import (imports contain no strings, so "#" starts a comment)
        # are kept above the rewritten statements.
        start, end = self.src.span(node)
        comments = re.findall(r"#[^\r\n]*", self.src.text[start:end])
        return (self.src.newline + prefix).join([*comments, *lines])

    def inline(self, node) -> bool:
        return bool(self.src.prefix(node).strip())

    # -- from ... import ... ------------------------------------------------
    def visit_import_from(self, node: ast.ImportFrom) -> None:
        if node.level or not _is_old(node.module):
            return
        rel = _rel(node.module)
        if rel not in RULES:
            self.issue(node.lineno, "unresolved", f"unknown module {node.module}")
            return
        rule = RULES[rel]
        groups = {}
        plain = []
        unresolved = []
        for alias in node.names:
            if alias.name == "*":
                movable = (
                    rule.target is not None
                    and rule.passthrough
                    and all(module == rule.target and new == name for name, (module, new) in rule.symbols.items())
                )
                if movable:
                    groups.setdefault(rule.target, []).append("*")
                else:
                    unresolved.append(alias)
                    self.issue(node.lineno, "unresolved", f"from {node.module} import *: no single target module")
                continue
            target = resolve(rel, alias.name)
            if target is None:
                unresolved.append(alias)
                note = RULES.get(f"{rel}.{alias.name}" if rel else alias.name, rule).note
                hint = f" ({note})" if note else ""
                self.issue(node.lineno, "unresolved", f"cannot map {node.module}.{alias.name}{hint}")
                continue
            module, new_name = target
            bound = alias.asname or alias.name
            if module == "":
                plain.append(_alias_text(new_name, bound))
            else:
                groups.setdefault(module, []).append(_alias_text(new_name, bound))
            self.result.packages.add(_package(module or new_name))
        if not groups and not plain:
            return
        indent = self.src.prefix(node)
        inline = self.inline(node)
        statements = [_from_statement(module, names, indent, inline) for module, names in groups.items()]
        statements += [f"import {text}" for text in plain]
        if unresolved:
            kept = [_alias_text(a.name, a.asname) for a in unresolved]
            statements.append(_from_statement(node.module, kept, indent, inline))
        start, end = self.src.span(node)
        self.replacements.append((start, end, self.join(node, statements)))
        self.result.imports_rewritten += 1

    # -- dotted usages --------------------------------------------------------
    def visit_usage(self, node: ast.Attribute) -> Optional[tuple]:
        """Rewrite ``openfisca_survey_manager.x.y`` chains. Returns (old rel, new module, line) or None."""
        parts = _dotted_parts(node)
        if parts is None or parts[0] != OLD:
            return None
        for i in range(len(parts), 0, -1):
            rel = ".".join(parts[1:i])
            if rel in RULES:
                break
        rule = RULES[rel]
        nxt = parts[i] if i < len(parts) else None
        if nxt is not None and nxt in rule.symbols:
            module, new_name = rule.symbols[nxt]
            covered, new_text, needed = i + 1, f"{module}.{new_name}" if module else new_name, module or new_name
        elif rule.target is not None and (nxt is None or rule.passthrough):
            covered, new_text, needed = i, rule.target, rule.target
        else:
            self.issue(node.lineno, "unresolved", f"cannot map usage {'.'.join(parts)}")
            return None
        sub = node
        for _ in range(len(parts) - covered):
            sub = sub.value
        start, end = self.src.span(sub)
        self.replacements.append((start, end, new_text))
        self.result.usages_rewritten += 1
        self.result.packages.add(_package(needed))
        return rel, needed, node.lineno

    # -- import ... -----------------------------------------------------------
    def rewrite_imports(self, nodes: list, usages: list) -> None:
        """``usages``: list of (old rel, new module, line) collected from dotted usages."""
        bare = [(node, alias) for node in nodes for alias in node.names if _is_old(alias.name) and not alias.asname]
        assigned = {}
        for rel_u, module, line in usages:
            owner = None
            for _node, alias in bare:
                rel = _rel(alias.name)
                if rel and (rel == rel_u or rel.startswith(rel_u + ".") or rel_u.startswith(rel + ".")):
                    owner = id(alias)
                    break
            if owner is None:
                for _node, alias in bare:
                    if _rel(alias.name) == "":
                        owner = id(alias)
                        break
            if owner is None and bare:
                owner = id(bare[0][1])
            if owner is None:
                self.issue(
                    line,
                    "unresolved",
                    f"usage rewritten to {module} but no `import {OLD}...` found: add `import {module}`",
                )
                continue
            assigned.setdefault(owner, [])
            if module not in assigned[owner]:
                assigned[owner].append(module)

        for node in nodes:
            if not any(_is_old(alias.name) for alias in node.names):
                continue
            statements = []
            changed = False
            for alias in node.names:
                if not _is_old(alias.name):
                    statements.append(f"import {_alias_text(alias.name, alias.asname)}")
                    continue
                rel = _rel(alias.name)
                rule = RULES.get(rel)
                if alias.asname:
                    if rule is not None and rule.target is not None:
                        statements.append(f"import {rule.target} as {alias.asname}")
                        self.result.packages.add(_package(rule.target))
                        changed = True
                    else:
                        statements.append(f"import {alias.name} as {alias.asname}")
                        self.issue(node.lineno, "unresolved", f"cannot map import {alias.name} as {alias.asname}")
                    continue
                modules = assigned.get(id(alias), [])
                if not modules and rule is not None and rule.target is not None:
                    modules = [rule.target]
                if modules:
                    statements.extend(f"import {module}" for module in sorted(modules))
                    self.result.packages.update(_package(module) for module in modules)
                    changed = True
                else:
                    statements.append(f"import {alias.name}")
                    what = "unknown module" if rule is None and rel else "no attribute usage to map"
                    self.issue(node.lineno, "unresolved", f"cannot map import {alias.name} ({what})")
            if changed:
                start, end = self.src.span(node)
                self.replacements.append((start, end, self.join(node, statements)))
                self.result.imports_rewritten += 1

    def run(self, tree: ast.AST) -> RewriteResult:
        parents = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent
        imports = []
        usages = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                self.visit_import_from(node)
            elif isinstance(node, ast.Import):
                imports.append(node)
            elif isinstance(node, ast.Attribute):
                parent = parents.get(node)
                if isinstance(parent, ast.Attribute) and parent.value is node:
                    continue
                usage = self.visit_usage(node)
                if usage is not None:
                    usages.append(usage)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                for match in _STRING_REF_RE.finditer(node.value):
                    self.issue(node.lineno, "string", f"string reference {match.group(0)!r} not rewritten")
        imports.sort(key=lambda n: (n.lineno, n.col_offset))
        self.rewrite_imports(imports, usages)

        text = self.src.text
        for start, end, new in sorted(self.replacements, reverse=True):
            text = text[:start] + new + text[end:]
        self.result.source = text
        self.result.issues.sort(key=lambda issue: issue.line)
        return self.result


def rewrite_source(
    text: str, path: str = "<string>", line_offset: int = 0, parse_text: Optional[str] = None
) -> RewriteResult:
    """Rewrite the ``openfisca_survey_manager`` imports of a Python source string.

    ``parse_text`` (same length and line structure as ``text``) is parsed instead of ``text`` when given.
    """
    if OLD not in text:
        return RewriteResult(source=text)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # SyntaxWarning (invalid escapes...) of the parsed code
            tree = ast.parse(parse_text if parse_text is not None else text)
    except SyntaxError as error:
        result = RewriteResult(source=text)
        result.issues.append(
            Issue(path, (error.lineno or 0) + line_offset, "unresolved", f"syntax error, file skipped: {error.msg}")
        )
        return result
    return _Rewriter(text, path, line_offset).run(tree)


_MAGIC_RE = re.compile(r"^(\s*)[%!?]", re.MULTILINE)


def _rewrite_cell(text: str, path: str) -> RewriteResult:
    # IPython magics / shell escapes are masked with "#" for parsing only: same length, so the ast
    # positions are valid on the original text, which is the one rewritten.
    masked = _MAGIC_RE.sub(lambda m: m.group(1) + "#", text)
    return rewrite_source(text, path, parse_text=masked)


def rewrite_notebook(text: str, path: str = "<notebook>") -> tuple:
    """Return (new text, list of (cell index, RewriteResult)) for a notebook's code cells."""
    notebook = json.loads(text)
    results = []
    changed = False
    for index, cell in enumerate(notebook.get("cells", [])):
        if cell.get("cell_type") != "code":
            continue
        source = cell.get("source", "")
        source_text = "".join(source) if isinstance(source, list) else source
        if OLD not in source_text:
            continue
        result = _rewrite_cell(source_text, f"{path}[cell {index}]")
        results.append((index, source_text, result))
        if result.changed:
            changed = True
            cell["source"] = result.source.splitlines(keepends=True) if isinstance(source, list) else result.source
    if not changed:
        return text, results
    indent = 1
    match = re.search(r"\n( +)\"", text)
    if match:
        indent = len(match.group(1))
    new_text = json.dumps(notebook, indent=indent, ensure_ascii=False)
    if text.endswith("\n"):
        new_text += "\n"
    return new_text, results


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

SKIP_DIRS = {
    ".git",
    ".hg",
    ".venv",
    "venv",
    ".tox",
    ".nox",
    "build",
    "dist",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    ".ipynb_checkpoints",
    ".eggs",
    "node_modules",
    "site-packages",
}
_DEPENDENCY_RE = re.compile(r"openfisca[-_.]survey[-_.]manager", re.IGNORECASE)


def _is_dependency_file(path: Path) -> bool:
    name = path.name.lower()
    return (
        name in {"pyproject.toml", "setup.py", "setup.cfg", "pipfile"}
        or (name.startswith("requirements") and name.endswith((".txt", ".in")))
        or (name.startswith("environment") and name.endswith((".yml", ".yaml")))
    )


def iter_files(paths: list, notebooks: bool = True):
    """Yield Python files, notebooks and dependency files under ``paths``."""
    seen = set()
    for root in paths:
        root = Path(root)
        if root.is_file():
            candidates = [root]
        else:
            candidates = sorted(
                p
                for p in root.rglob("*")
                if p.is_file()
                and not any(part in SKIP_DIRS or part.endswith(".egg-info") for part in p.relative_to(root).parts[:-1])
            )
        for path in candidates:
            if path in seen:
                continue
            keep = path.suffix == ".py" or (notebooks and path.suffix == ".ipynb") or _is_dependency_file(path)
            if keep:
                seen.add(path)
                yield path


@dataclass
class Report:
    files_scanned: int = 0
    files_changed: list = field(default_factory=list)
    imports_rewritten: int = 0
    usages_rewritten: int = 0
    issues: list = field(default_factory=list)
    packages: set = field(default_factory=set)
    diffs: list = field(default_factory=list)

    def of_kind(self, kind: str) -> list:
        return [issue for issue in self.issues if issue.kind == kind]


def _diff(old: str, new: str, label: str) -> str:
    label = label.lstrip("/")
    return "".join(
        difflib.unified_diff(
            old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile=f"a/{label}", tofile=f"b/{label}"
        )
    )


def _dependency_issues(path: Path, text: str) -> list:
    issues = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if _DEPENDENCY_RE.search(line):
            issues.append(Issue(str(path), lineno, "dependency", line.strip()))
    return issues


def process_paths(paths: list, write: bool = True, notebooks: bool = True, want_diff: bool = False) -> Report:
    report = Report()
    for path in iter_files(paths, notebooks=notebooks):
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as error:
            report.issues.append(Issue(str(path), 0, "unresolved", f"cannot read file: {error}"))
            continue
        if _is_dependency_file(path):
            report.issues.extend(_dependency_issues(path, text))
            if path.suffix != ".py":
                continue
        report.files_scanned += 1
        if OLD not in text:
            continue
        if path.suffix == ".ipynb":
            try:
                new_text, cells = rewrite_notebook(text, str(path))
            except json.JSONDecodeError as error:
                report.issues.append(Issue(str(path), 0, "unresolved", f"invalid notebook JSON: {error}"))
                continue
            results = [result for _, _, result in cells]
            if want_diff:
                for index, old_source, result in cells:
                    if result.changed:
                        report.diffs.append(_diff(old_source, result.source, f"{path}[cell {index}]"))
        else:
            result = rewrite_source(text, str(path))
            new_text, results = result.source, [result]
            if want_diff and result.changed:
                report.diffs.append(_diff(text, new_text, str(path)))
        for result in results:
            report.imports_rewritten += result.imports_rewritten
            report.usages_rewritten += result.usages_rewritten
            report.issues.extend(result.issues)
            report.packages.update(result.packages)
        if new_text != text:
            report.files_changed.append(path)
            if write:
                with path.open("w", encoding="utf-8", newline="") as stream:
                    stream.write(new_text)
    return report


def suggested_dependencies(packages: set) -> list:
    used = [DISTRIBUTION_BY_PACKAGE[p] for p in (POL, DM) if p in packages]
    if not used:
        used = [DISTRIBUTION_BY_PACKAGE[DM], DISTRIBUTION_BY_PACKAGE[POL]]
    return [f"{name} {SUGGESTED_PIN}" for name in used]


def format_report(report: Report, write: bool, verbose_strings: bool = False) -> str:
    verb = "changed" if write else "would be changed"
    lines = [
        f"{report.files_scanned} files scanned, {len(report.files_changed)} {verb}, "
        f"{report.imports_rewritten} import statements and {report.usages_rewritten} dotted usages rewritten."
    ]
    unresolved = report.of_kind("unresolved")
    if unresolved:
        lines.append(f"Unresolved ({len(unresolved)}), left untouched:")
        lines.extend(f"  {issue}" for issue in unresolved)
    strings = report.of_kind("string")
    if strings:
        lines.append(f"String references to {OLD} ({len(strings)}), not rewritten (mock.patch targets, loggers...):")
        shown = strings if verbose_strings else strings[:10]
        lines.extend(f"  {issue}" for issue in shown)
        if len(shown) < len(strings):
            lines.append(f"  ... {len(strings) - len(shown)} more (use --verbose)")
    dependencies = report.of_kind("dependency")
    if dependencies:
        suggestion = " and ".join(f"'{dep}'" for dep in suggested_dependencies(report.packages))
        lines.append(f"Dependency declarations to update by hand (suggested: {suggestion}):")
        lines.extend(f"  {issue}" for issue in dependencies)
    return "\n".join(lines)


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="migrate-imports",
        description=f"Rewrite {OLD} imports to {DM} / {POL}.",
    )
    parser.add_argument("paths", nargs="*", type=Path, help="files or directories (default: current directory)")
    parser.add_argument("--check", action="store_true", help="do not write; exit 1 if files would change")
    parser.add_argument("--diff", action="store_true", help="print a unified diff (implies no write unless --write)")
    parser.add_argument("--write", action="store_true", help="write in place even with --diff")
    parser.add_argument("--no-notebooks", action="store_true", help="skip *.ipynb files")
    parser.add_argument("--strict", action="store_true", help="exit 2 when unresolved cases remain")
    parser.add_argument("--verbose", action="store_true", help="list every string reference")
    parser.add_argument("--print-mapping", action="store_true", help="print the mapping as a Markdown table")
    args = parser.parse_args(argv)

    if args.print_mapping:
        sys.stdout.write(mapping_table_markdown())
        return 0
    write = not args.check and (args.write or not args.diff)
    report = process_paths(
        args.paths or [Path.cwd()], write=write, notebooks=not args.no_notebooks, want_diff=args.diff
    )
    if args.diff:
        for diff in report.diffs:
            sys.stdout.write(diff if diff.endswith("\n") else diff + "\n")
    sys.stdout.write(format_report(report, write=write, verbose_strings=args.verbose) + "\n")
    if args.check and report.files_changed:
        return 1
    if args.strict and report.of_kind("unresolved"):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
