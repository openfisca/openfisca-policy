"""The injection report tells what ``init_simulation`` did to the input data."""

import numpy as np
import pandas as pd
import pytest
from openfisca_core import periods
from openfisca_country_template.variables.housing import HousingOccupancyStatus

from openfisca_policy.injection_report import (
    InjectionEvent,
    InjectionReport,
    inspect_injection,
    record,
    recording,
)
from openfisca_policy.simulations import Simulation
from tests import tax_benefit_system
from tests.input_dataframe_generator import make_input_dataframe_by_entity

MONTH = "2025-01"


def _frames():
    frames = make_input_dataframe_by_entity(tax_benefit_system, 4, 2)
    person = frames["person"]
    person["salary"] = [1000.0, np.nan, 2000.0, 0.0]
    person["age"] = [30.5, 40.0, 8.0, 12.0]
    person["not_a_variable"] = 1
    person["rent"] = 500.0
    household = frames["household"]
    # Categories in another order than the enum (owner, tenant, free_lodger, homeless)
    household["housing_occupancy_status"] = pd.Categorical(["tenant", "owner"], categories=["tenant", "owner"])
    return frames


def _data(frames, period=MONTH, used=("salary", "pension")):
    return {
        "input_data_frame_by_entity_by_period": {periods.period(period): frames},
        "used_as_input_variables": list(used),
    }


def _kinds(report):
    return {(e.kind, e.column) for e in report.events}


def test_by_entity_report():
    simulation = Simulation.init_simulation(tax_benefit_system, MONTH, _data(_frames()))
    report = simulation.injection_report
    kinds = _kinds(report)

    assert ("unknown_column", "not_a_variable") in kinds
    assert ("other_entity", "rent") in kinds
    assert ("missing_input", "pension") in kinds
    assert ("computed_injected", "age") in kinds
    assert ("nan_to_default", "salary") in kinds
    assert ("lossy_cast", "age") in kinds
    assert ("categorical_by_name", "housing_occupancy_status") in kinds
    # Structure columns are not reported
    assert not {c for k, c in kinds if k == "unknown_column"} & {"household_id", "household_role", "person_id"}

    (nan,) = report.by_kind("nan_to_default")
    assert (nan.count, nan.entity, nan.period) == (1, "person", MONTH)
    (cast,) = report.by_kind("lossy_cast")
    assert cast.count == 1
    assert "30.5" in cast.detail
    (injected,) = report.by_kind("computed_injected")
    assert injected.detail == "not in used_as_input_variables"


def test_categorical_out_of_enum_order_is_converted_by_name():
    """Categories tenant, owner (codes 0, 1) used to become owner, tenant: they are now matched by name."""
    simulation = Simulation.init_simulation(tax_benefit_system, MONTH, _data(_frames()))
    status = simulation.calculate("housing_occupancy_status", MONTH)
    assert list(status.decode_to_str()) == ["tenant", "owner"]
    report = simulation.injection_report
    assert not report.by_kind("categorical_mismatch")
    (event,) = report.by_kind("categorical_by_name")
    assert event.count == 2
    assert event.severity == "info"


def test_categorical_integer_categories_are_indices():
    frames = _frames()
    frames["household"]["housing_occupancy_status"] = pd.Categorical([3, 1], categories=[1, 3])
    simulation = Simulation.init_simulation(tax_benefit_system, MONTH, _data(frames))
    status = simulation.calculate("housing_occupancy_status", MONTH)
    assert list(status.decode_to_str()) == ["homeless", "tenant"]
    assert not simulation.injection_report.by_kind("categorical_mismatch")


def test_categorical_unknown_categories_are_reported():
    """Categories that are not enum items keep the legacy conversion through codes, reported as an error."""
    frames = _frames()
    frames["household"]["housing_occupancy_status"] = pd.Categorical(
        ["squatter", "owner"], categories=["squatter", "owner"]
    )
    simulation = Simulation.init_simulation(tax_benefit_system, MONTH, _data(frames))
    (event,) = simulation.injection_report.by_kind("categorical_mismatch")
    assert event.severity == "error"
    assert "'owner' -> tenant" in event.detail


def test_categorical_in_enum_order_is_not_reported():
    frames = _frames()
    names = [item.name for item in HousingOccupancyStatus]
    frames["household"]["housing_occupancy_status"] = pd.Categorical(["tenant", "owner"], categories=names)
    simulation = Simulation.init_simulation(tax_benefit_system, MONTH, _data(frames))
    assert not simulation.injection_report.by_kind("categorical_mismatch")
    status = simulation.calculate("housing_occupancy_status", MONTH)
    assert list(status.decode_to_str()) == ["tenant", "owner"]


def test_months_summed():
    frames = _frames()
    frames["household"]["housing_tax"] = [10.0, 20.0]
    simulation = Simulation.init_simulation(tax_benefit_system, MONTH, _data(frames))
    (event,) = simulation.injection_report.by_kind("months_summed")
    assert (event.column, event.period) == ("housing_tax", "2025")


def test_monolithic_report():
    data = {
        "input_data_frame": pd.DataFrame(
            {
                "salary": [1000.0, 2000.0],
                "income_tax": [1.0, 2.0],
                "not_a_variable": [0, 0],
                "household_id": [0, 1],
                "household_role_index": [0, 0],
            }
        ),
        "used_as_input_variables": ["salary"],
    }
    simulation = Simulation.init_simulation(tax_benefit_system, periods.period(MONTH), data)
    kinds = _kinds(simulation.injection_report)
    assert ("computed_dropped", "income_tax") in kinds
    assert ("unknown_column", "not_a_variable") in kinds
    assert not {c for k, c in kinds if k == "unknown_column"} & {"household_id", "household_role_index"}


def test_inspect_injection_is_the_dry_run():
    report = inspect_injection(tax_benefit_system, _data(_frames()), MONTH)
    assert isinstance(report, InjectionReport)
    assert report.summary()["categorical_by_name"] == 1
    frame = report.to_frame()
    assert list(frame.columns) == ["severity", "kind", "column", "entity", "period", "count", "detail"]
    assert set(frame["severity"]) <= {"error", "warning", "info"}


def test_record_outside_injection_is_a_no_op():
    record("unknown_column", "x")  # nothing raised, nothing kept
    with recording() as report:
        record("unknown_column", "x")
        record("unknown_column", "x")  # duplicate
        with recording() as inner:
            assert inner is report
    assert len(report.events) == 1


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        InjectionEvent("dropped", "x")
