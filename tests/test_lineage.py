"""Join of a column lineage with the tax-benefit system."""

from dataclasses import dataclass

from openfisca_policy.lineage import join, table_entity
from tests import tax_benefit_system


@dataclass(frozen=True)
class Column:
    file: str
    name: str
    targets: tuple = ()
    phase: str = ""
    nature: str = ""


@dataclass
class Lineage:
    columns: list


LINEAGE = Lineage(
    [
        Column("person", "wage", ("model:salary",), "observed", "observed"),
        Column("entrees.person", "salary", ("model:salary",)),
        Column("household", "rent_paid", ("model:rent",)),
        Column("person", "old", ("model:renamed_variable",)),
        Column("household", "who", ("model:age",)),
        Column("person", "tax", ("model:income_tax",), "imputed", "imputed"),
        Column("person", "other", ("other_model:salary",)),
        Column("consumption", "food", ()),
    ]
)


def _kinds(result):
    return {(f.kind, f.variable) for f in result.findings}


def test_table_entity():
    assert table_entity("entrees.person", tax_benefit_system) == "person"
    assert table_entity("households", tax_benefit_system) == "household"
    assert table_entity("consumption", tax_benefit_system) is None


def test_join_maps_columns_and_checks_targets():
    result = join(LINEAGE, tax_benefit_system, model="model")
    assert result.columns_by_variable["salary"] == ["person:wage", "entrees.person:salary"]
    assert result.variables_by_column["household:rent_paid"] == ["rent"]
    assert "person:other" not in result.variables_by_column  # other model
    kinds = _kinds(result)
    assert ("unknown_target", "renamed_variable") in kinds
    assert ("target_other_entity", "age") in kinds
    (computed,) = [f for f in result.by_kind("target_computed") if f.variable == "income_tax"]
    assert (computed.variable, computed.detail) == ("income_tax", "imputed, imputed")
    assert computed.severity == "warning"


def test_join_against_injected_variables():
    result = join(LINEAGE, tax_benefit_system, injected=["salary", "pension", "not_a_variable"])
    kinds = _kinds(result)
    assert ("injected_without_lineage", "pension") in kinds
    assert ("declared_not_injected", "rent") in kinds
    assert not {v for k, v in kinds if k == "injected_without_lineage"} & {"salary", "not_a_variable"}
    assert result.summary()["declared_not_injected"] >= 1
    frame = result.to_frame()
    assert list(frame.columns) == ["severity", "kind", "variable", "column", "detail"]
