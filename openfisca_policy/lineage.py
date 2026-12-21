"""Join of a column lineage with a tax-benefit system: which columns feed which variables, and what does not fit.

The lineage (``openfisca_data_manager.lineage``) says, for each column of the prepared data, the model variables it
feeds (``targets``, ``"model:variable"``). :func:`join` checks these targets against the tax-benefit system and,
optionally, against the variables actually injected (``injected``, e.g. the columns of the input data frames or the
``computed_injected`` events of :mod:`openfisca_policy.injection_report`):

- ``unknown_target``: the target is not a variable of the system (renamed or removed variable, stale lineage);
- ``target_other_entity``: the table of the column belongs to another entity than the variable;
- ``target_computed``: the variable has a formula, the column overrides it (wanted or not: the lineage says it);
- ``injected_without_lineage``: a variable injected in the simulation that no column of the lineage declares;
- ``declared_not_injected``: a variable declared by the lineage that is not injected.

The lineage is read by duck typing (``columns`` with ``file``, ``name``, ``targets``, ``phase``, ``nature``), so that
this module does not need a given version of OpenFisca-Data-Manager.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

from openfisca_policy.injection_report import ERROR, INFO, WARNING

#: kind -> (severity, description)
KINDS: dict[str, tuple[str, str]] = {
    "unknown_target": (ERROR, "Target of a column is not a variable of the tax-benefit system."),
    "target_other_entity": (ERROR, "Table of the column belongs to another entity than its target variable."),
    "target_computed": (WARNING, "Target variable has a formula: the column overrides it."),
    "injected_without_lineage": (WARNING, "Variable injected in the simulation without any column in the lineage."),
    "declared_not_injected": (INFO, "Variable declared by the lineage but not injected in the simulation."),
}


@dataclass(frozen=True)
class JoinFinding:
    kind: str
    variable: str
    column: str = ""
    detail: str = ""

    @property
    def severity(self) -> str:
        return KINDS[self.kind][0]


@dataclass
class LineageJoin:
    columns_by_variable: dict[str, list[str]] = field(default_factory=dict)
    """variable → column keys ``"file:name"``."""
    variables_by_column: dict[str, list[str]] = field(default_factory=dict)
    findings: list[JoinFinding] = field(default_factory=list)

    def by_kind(self, kind: str) -> list[JoinFinding]:
        return [f for f in self.findings if f.kind == kind]

    def summary(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for f in self.findings:
            counts[f.kind] += 1
        return dict(counts)

    def to_frame(self):
        import pandas as pd

        rows = [
            {"severity": f.severity, "kind": f.kind, "variable": f.variable, "column": f.column, "detail": f.detail}
            for f in self.findings
        ]
        return pd.DataFrame(rows, columns=["severity", "kind", "variable", "column", "detail"])


def table_entity(table: str, tax_benefit_system) -> Optional[str]:
    """Entity key of a table name: ``"individu"``, ``"entrees.individu"``, ``"persons"`` (plural) → entity key; None
    when the name says no entity (consumption files, intermediate tables)."""
    name = table.rsplit(".", 1)[-1]
    for entity in tax_benefit_system.entities:
        if name in (entity.key, entity.plural):
            return entity.key
    return None


def join(
    lineage: Any,
    tax_benefit_system,
    *,
    model: Optional[str] = None,
    injected: Optional[Iterable[str]] = None,
) -> LineageJoin:
    """Join ``lineage`` with ``tax_benefit_system``.

    ``model``: keep only the targets ``"<model>:variable"`` (all by default). ``injected``: names of the variables
    injected in the simulation, to check them against the lineage (both directions).
    """
    variables = tax_benefit_system.variables
    result = LineageJoin()
    columns_by_variable: dict[str, list[str]] = defaultdict(list)
    for column in lineage.columns:
        key = f"{column.file}:{column.name}"
        for target in column.targets:
            prefix, _, variable_name = target.rpartition(":")
            if model is not None and prefix != model:
                continue
            variable = variables.get(variable_name)
            if variable is None:
                result.findings.append(JoinFinding("unknown_target", variable_name, key, target))
                continue
            columns_by_variable[variable_name].append(key)
            result.variables_by_column.setdefault(key, []).append(variable_name)
            entity = table_entity(column.file, tax_benefit_system)
            if entity is not None and entity != variable.entity.key:
                result.findings.append(
                    JoinFinding(
                        "target_other_entity",
                        variable_name,
                        key,
                        f"table {column.file} ({entity}), variable of {variable.entity.key}",
                    )
                )
            if variable.formulas:
                phase = getattr(column, "phase", "")
                nature = getattr(column, "nature", "")
                detail = ", ".join(x for x in (phase, nature) if x)
                result.findings.append(JoinFinding("target_computed", variable_name, key, detail))
    result.columns_by_variable = dict(columns_by_variable)
    if injected is not None:
        injected = {name for name in injected if name in variables}
        for name in sorted(injected - set(columns_by_variable)):
            result.findings.append(JoinFinding("injected_without_lineage", name))
        for name in sorted(set(columns_by_variable) - injected):
            result.findings.append(
                JoinFinding("declared_not_injected", name, ", ".join(columns_by_variable[name][:3]))
            )
    return result
