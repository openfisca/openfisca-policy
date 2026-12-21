"""Report of what the injection of input data into a simulation does to the data.

``Simulation.init_simulation`` drops, overrides or converts columns of the input data frames: unknown columns are
dropped, calculated variables are dropped or override their formula depending on the data source type, missing
values become the default value, categorical columns are converted through their category codes, values are cast to
the variable dtype, monthly values of a yearly variable are summed. These decisions used to be logged at debug level
only. The injection code now records each of them as an :class:`InjectionEvent` in an :class:`InjectionReport`,
attached to the simulation as ``simulation.injection_report``.

The report is written by the injection code itself, so it describes what actually happened, for every source type.
:func:`inspect_injection` is the dry run: it injects the data and returns the report, without computing anything.
"""

from __future__ import annotations

import contextlib
import contextvars
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

ERROR = "error"
WARNING = "warning"
INFO = "info"

#: kind -> (severity, description)
KINDS: dict[str, tuple[str, str]] = {
    "unknown_column": (INFO, "Column is not a variable of the tax-benefit system: dropped."),
    "computed_dropped": (
        WARNING,
        "Variable has a formula and is not in used_as_input_variables: dropped, the formula is used.",
    ),
    "computed_injected": (WARNING, "Variable has a formula: the data overrides the formula for this period."),
    "other_entity": (ERROR, "Variable belongs to another entity than its table: ignored."),
    "missing_input": (
        WARNING,
        "Variable listed in used_as_input_variables is absent from the data: its default value is used.",
    ),
    "nan_to_default": (WARNING, "Missing values replaced by the default value of the variable."),
    "categorical_mismatch": (
        ERROR,
        "Categorical column whose categories are neither enum item names nor enum indices: converted through its "
        "category codes, which do not match the enum indices, so values may be assigned to the wrong items.",
    ),
    "categorical_by_name": (
        INFO,
        "Categorical column whose category order differs from the enum: converted by category name.",
    ),
    "lossy_cast": (WARNING, "Conversion to the dtype of the variable changes values."),
    "months_summed": (WARNING, "Monthly values of a yearly variable summed into the year."),
}


@dataclass(frozen=True)
class InjectionEvent:
    """One decision taken by the injection code about one column."""

    kind: str
    column: str
    entity: Optional[str] = None
    period: Optional[str] = None
    count: Optional[int] = None
    detail: str = ""

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"Unknown injection event kind {self.kind!r}, expected one of {sorted(KINDS)}")

    @property
    def severity(self) -> str:
        return KINDS[self.kind][0]

    @property
    def description(self) -> str:
        return KINDS[self.kind][1]


@dataclass
class InjectionReport:
    """Events recorded while injecting input data, without duplicates (same kind, column, entity and period)."""

    events: list[InjectionEvent] = field(default_factory=list)

    def add(
        self,
        kind: str,
        column: str,
        entity: Optional[str] = None,
        period: Any = None,
        count: Optional[int] = None,
        detail: str = "",
    ) -> None:
        event = InjectionEvent(
            kind,
            column,
            entity,
            None if period is None else str(period),
            None if count is None else int(count),
            detail,
        )
        key = (event.kind, event.column, event.entity, event.period)
        if all((e.kind, e.column, e.entity, e.period) != key for e in self.events):
            self.events.append(event)

    def by_kind(self, kind: str) -> list[InjectionEvent]:
        return [e for e in self.events if e.kind == kind]

    def columns(self, kind: str) -> set[str]:
        return {e.column for e in self.by_kind(kind)}

    def summary(self) -> dict[str, int]:
        """Number of distinct columns by kind."""
        return dict(Counter(e.kind for e in {(e.kind, e.column): e for e in self.events}.values()))

    def to_records(self) -> list[dict[str, Any]]:
        return [{**asdict(e), "severity": e.severity} for e in self.events]

    def to_frame(self) -> Any:
        import pandas as pd

        columns = ["severity", "kind", "column", "entity", "period", "count", "detail"]
        return pd.DataFrame(self.to_records(), columns=columns)


_current: contextvars.ContextVar[Optional[InjectionReport]] = contextvars.ContextVar(
    "openfisca_policy_injection_report", default=None
)


@contextlib.contextmanager
def recording(report: Optional[InjectionReport] = None) -> Iterator[InjectionReport]:
    """Record injection events in ``report`` (a new one by default); nested calls share the outer report."""
    outer = _current.get()
    if outer is not None:
        yield outer
        return
    report = report if report is not None else InjectionReport()
    token = _current.set(report)
    try:
        yield report
    finally:
        _current.reset(token)


def record(kind: str, column: str, **kwargs: Any) -> None:
    """Add an event to the report being recorded, if any."""
    report = _current.get()
    if report is not None:
        report.add(kind, column, **kwargs)


def inspect_injection(tax_benefit_system: Any, data: dict[str, Any], period: Any = None) -> InjectionReport:
    """Dry run: inject ``data`` (same format as ``init_simulation``) and return what the injection did.

    Nothing is computed; the simulation is discarded. ``custom_input_data_frame`` in ``data`` is applied as usual.
    """
    from openfisca_policy.simulations import Simulation

    simulation = Simulation.init_simulation(tax_benefit_system, period, data)
    return simulation.injection_report
