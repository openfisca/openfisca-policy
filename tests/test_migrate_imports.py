"""Tests of the ``migrate-imports`` codemod (openfisca_survey_manager -> data manager / policy)."""

import importlib
import json
import textwrap
from pathlib import Path

import pytest

from openfisca_policy.scripts import migrate_imports as mi
from openfisca_policy.scripts.migrate_imports import RULES, main, mapping_table_markdown, resolve, rewrite_source


def rewrite(code: str):
    return rewrite_source(textwrap.dedent(code))


def new(code: str) -> str:
    return rewrite(code).source


def unresolved(result) -> list:
    return [issue.message for issue in result.issues if issue.kind == "unresolved"]


# -- from ... import ... ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "expected"),
    [
        (
            "from openfisca_survey_manager.surveys import Survey\n",
            "from openfisca_data_manager.core.survey import Survey\n",
        ),
        (
            "from openfisca_survey_manager.survey_collections import SurveyCollection\n",
            "from openfisca_data_manager.core.dataset import SurveyCollection\n",
        ),
        (
            "from openfisca_survey_manager.tables import Table\n",
            "from openfisca_data_manager.core.table import Table\n",
        ),
        (
            "from openfisca_survey_manager.read_sas import read_sas\n",
            "from openfisca_data_manager.io.readers import read_sas\n",
        ),
        (
            "from openfisca_survey_manager.temporary import temporary_store_decorator, get_store\n",
            "from openfisca_data_manager.temporary import temporary_store_decorator, get_store\n",
        ),
        (
            "from openfisca_survey_manager.paths import default_config_files_directory\n",
            "from openfisca_data_manager.config.paths import default_config_files_directory\n",
        ),
        (
            "from openfisca_survey_manager.calibration import Calibration\n",
            "from openfisca_policy.calibration import Calibration\n",
        ),
        (
            "from openfisca_survey_manager.statshelpers import mark_weighted_percentiles, weighted_quantiles\n",
            "from openfisca_policy.statshelpers import mark_weighted_percentiles, weighted_quantiles\n",
        ),
        (
            "from openfisca_survey_manager.scenarios.reform_scenario import ReformScenario\n",
            "from openfisca_policy.scenarios.reform_scenario import ReformScenario\n",
        ),
        (
            "from openfisca_survey_manager.policy.scenarios import AbstractSurveyScenario\n",
            "from openfisca_policy.scenarios import AbstractSurveyScenario\n",
        ),
        (
            "from openfisca_survey_manager.policy import Simulation, SimulationBuilder\n",
            "from openfisca_policy import Simulation, SimulationBuilder\n",
        ),
        (
            "from openfisca_survey_manager.core.input_data import set_table_in_survey\n",
            "from openfisca_data_manager.core.input_data import set_table_in_survey\n",
        ),
        (
            "from openfisca_survey_manager.input_dataframe_generator import set_table_in_survey\n",
            "from openfisca_data_manager.core.input_data import set_table_in_survey\n",
        ),
        (
            "from openfisca_survey_manager.tests.input_dataframe_generator import set_table_in_survey\n",
            "from openfisca_data_manager.core.input_data import set_table_in_survey\n",
        ),
        (
            "from openfisca_survey_manager.processing.weights import calmar\n",
            "from openfisca_policy.calmar import calmar\n",
        ),
        # Legacy symbol re-exported by surveys in older releases.
        (
            "from openfisca_survey_manager.surveys import SurveyCollection\n",
            "from openfisca_data_manager.core.dataset import SurveyCollection\n",
        ),
    ],
)
def test_from_import(old, expected):
    result = rewrite_source(old)
    assert result.source == expected
    assert result.imports_rewritten == 1
    assert not unresolved(result)


@pytest.mark.parametrize("spelling", ["configuration", "config"])
def test_configuration_and_config_spellings(spelling):
    assert new(f"from openfisca_survey_manager.{spelling} import Config\n") == (
        "from openfisca_data_manager.config import Config\n"
    )
    assert new(f"from openfisca_survey_manager.{spelling}.models import Config\n") == (
        "from openfisca_data_manager.config.models import Config\n"
    )
    assert new(f"from openfisca_survey_manager.{spelling}.paths import is_in_ci\n") == (
        "from openfisca_data_manager.config.paths import is_in_ci\n"
    )


@pytest.mark.parametrize("spelling", ["common", "common.misc", "utils.misc", "policy.legislation_asof"])
def test_common_and_utils_spellings(spelling):
    assert new(f"from openfisca_survey_manager.{spelling} import parameters_asof, variables_asof\n") == (
        "from openfisca_policy.legislation_asof import parameters_asof, variables_asof\n"
    )


def test_renamed_location_symbol():
    assert new("from openfisca_survey_manager.paths import openfisca_survey_manager_location as loc\n") == (
        "from openfisca_data_manager.config.paths import openfisca_data_manager_location as loc\n"
    )
    # Long statements are wrapped in parentheses.
    assert new("from openfisca_survey_manager.paths import openfisca_survey_manager_location\n") == (
        "from openfisca_data_manager.config.paths import (\n"
        "    openfisca_data_manager_location as openfisca_survey_manager_location,\n"
        ")\n"
    )


def test_split_into_several_statements():
    result = rewrite("from openfisca_survey_manager.utils import asof, load_table, do_nothing as nothing\n")
    assert result.source == (
        "from openfisca_policy.legislation_asof import asof, do_nothing as nothing\n"
        "from openfisca_data_manager.core.dataset import load_table\n"
    )
    assert result.packages == {"openfisca_policy", "openfisca_data_manager"}


def test_split_processing_between_packages():
    assert new("from openfisca_survey_manager.processing import Calibration, clean_data_frame\n") == (
        "from openfisca_policy.calibration import Calibration\n"
        "from openfisca_data_manager.processing import clean_data_frame\n"
    )


def test_multiline_parenthesised_import_with_comments():
    code = """\
    import os
    from openfisca_survey_manager.utils import (  # legislation
        asof,
        load_table as lt,  # data
    )
    print(os)
    """
    assert new(code) == textwrap.dedent(
        """\
        import os
        # legislation
        # data
        from openfisca_policy.legislation_asof import asof
        from openfisca_data_manager.core.dataset import load_table as lt
        print(os)
        """
    )


def test_indentation_is_preserved():
    code = """\
    def f():
        if True:
            from openfisca_survey_manager.utils import asof, load_table
        return asof
    """
    assert new(code) == textwrap.dedent(
        """\
        def f():
            if True:
                from openfisca_policy.legislation_asof import asof
                from openfisca_data_manager.core.dataset import load_table
            return asof
        """
    )


def test_semicolon_statement_stays_inline():
    assert new("import os; from openfisca_survey_manager.utils import asof, load_table; print(os)\n") == (
        "import os; from openfisca_policy.legislation_asof import asof; "
        "from openfisca_data_manager.core.dataset import load_table; print(os)\n"
    )


def test_long_statement_is_wrapped():
    code = (
        "from openfisca_survey_manager.simulations import compute_aggregate, compute_pivot_table, "
        "compute_quantiles, compute_winners_losers\n"
    )
    assert new(code) == (
        "from openfisca_policy.simulations import (\n"
        "    compute_aggregate,\n"
        "    compute_pivot_table,\n"
        "    compute_quantiles,\n"
        "    compute_winners_losers,\n"
        ")\n"
    )


def test_star_import():
    assert new("from openfisca_survey_manager.coicop import *\n") == "from openfisca_policy.coicop import *\n"
    result = rewrite("from openfisca_survey_manager.utils import *\n")
    assert result.source == "from openfisca_survey_manager.utils import *\n"
    assert unresolved(result)


# -- from openfisca_survey_manager import <submodule or root name> ----------------------------------


def test_submodule_imports():
    code = "from openfisca_survey_manager import matching, read_sas, surveys, policy, temporary\n"
    assert new(code) == (
        "from openfisca_policy import matching\n"
        "from openfisca_data_manager.io import readers as read_sas\n"
        "from openfisca_data_manager.core import survey as surveys\n"
        "from openfisca_data_manager import temporary\n"
        "import openfisca_policy as policy\n"
    )


def test_submodule_import_from_subpackage():
    assert new("from openfisca_survey_manager.policy import calmar\n") == "from openfisca_policy import calmar\n"
    assert new("from openfisca_survey_manager.core import survey as s\n") == (
        "from openfisca_data_manager.core import survey as s\n"
    )


def test_root_names():
    code = (
        "from openfisca_survey_manager import SurveyManagerError, "
        "default_config_files_directory as config_files_directory\n"
    )
    assert new(code) == (
        "from openfisca_data_manager import SurveyManagerError\n"
        "from openfisca_data_manager.config.paths import (\n"
        "    default_config_files_directory as config_files_directory,\n"
        ")\n"
    )


# -- import ... --------------------------------------------------------------------------------------


def test_import_module_as_alias():
    assert (
        new("import openfisca_survey_manager.simulations as sims\n") == "import openfisca_policy.simulations as sims\n"
    )
    assert new("import openfisca_survey_manager.surveys as s, os\n") == (
        "import openfisca_data_manager.core.survey as s\nimport os\n"
    )


def test_import_module_without_usage():
    assert new("import openfisca_survey_manager.temporary\n") == "import openfisca_data_manager.temporary\n"


def test_import_split_module_with_alias_is_unresolved():
    result = rewrite("import openfisca_survey_manager.utils as u\n")
    assert result.source == "import openfisca_survey_manager.utils as u\n"
    assert unresolved(result)


# -- dotted usages -----------------------------------------------------------------------------------


def test_dotted_usage_with_module_import():
    code = """\
    import openfisca_survey_manager.surveys

    survey = openfisca_survey_manager.surveys.Survey(name="x")
    """
    result = rewrite(code)
    assert result.source == textwrap.dedent(
        """\
        import openfisca_data_manager.core.survey

        survey = openfisca_data_manager.core.survey.Survey(name="x")
        """
    )
    assert result.usages_rewritten == 1


def test_dotted_usage_monkeypatch_and_split_module():
    code = """\
    import openfisca_survey_manager.utils
    import openfisca_survey_manager.simulations

    openfisca_survey_manager.simulations.Simulation.foo = 1
    table = openfisca_survey_manager.utils.load_table(None)
    nothing = openfisca_survey_manager.utils.do_nothing
    """
    assert new(code) == textwrap.dedent(
        """\
        import openfisca_data_manager.core.dataset
        import openfisca_policy.legislation_asof
        import openfisca_policy.simulations

        openfisca_policy.simulations.Simulation.foo = 1
        table = openfisca_data_manager.core.dataset.load_table(None)
        nothing = openfisca_policy.legislation_asof.do_nothing
        """
    )


def test_dotted_usage_with_root_import():
    code = """\
    import openfisca_survey_manager

    error = openfisca_survey_manager.SurveyManagerError
    scenario = openfisca_survey_manager.policy.scenarios.ReformScenario
    """
    assert new(code) == textwrap.dedent(
        """\
        import openfisca_data_manager
        import openfisca_policy.scenarios

        error = openfisca_data_manager.SurveyManagerError
        scenario = openfisca_policy.scenarios.ReformScenario
        """
    )


def test_dotted_usage_unmappable_is_reported():
    code = "import openfisca_survey_manager\nprint(openfisca_survey_manager.__version__)\n"
    result = rewrite_source(code)
    assert result.source == code
    assert len(unresolved(result)) == 2


def test_bare_root_import_without_usage_is_reported():
    result = rewrite_source("import openfisca_survey_manager\n")
    assert result.source == "import openfisca_survey_manager\n"
    assert unresolved(result)


# -- unresolved, strings, misc -----------------------------------------------------------------------


def test_unknown_names_are_kept_and_listed():
    code = (
        "from openfisca_survey_manager.input_dataframe_generator import "
        "set_table_in_survey, make_input_dataframe_by_entity\n"
    )
    result = rewrite_source(code)
    assert result.source == (
        "from openfisca_data_manager.core.input_data import set_table_in_survey\n"
        "from openfisca_survey_manager.input_dataframe_generator import make_input_dataframe_by_entity\n"
    )
    messages = unresolved(result)
    assert len(messages) == 1
    assert "make_input_dataframe_by_entity" in messages[0]
    assert result.issues[0].line == 1


def test_unknown_module_and_google_colab_are_untouched():
    code = "from openfisca_survey_manager.foo import bar\nfrom openfisca_survey_manager import google_colab\n"
    result = rewrite_source(code)
    assert result.source == code
    assert not result.changed
    assert len(unresolved(result)) == 2


def test_string_references_are_reported_not_rewritten():
    code = 'patch("openfisca_survey_manager.surveys.Survey")\nname = "version_openfisca_survey_manager"\n'
    result = rewrite_source(code)
    assert result.source == code
    assert [issue.kind for issue in result.issues] == ["string"]


def test_other_code_is_untouched_and_idempotent():
    code = """\
    import os  # keep
    from openfisca_core import periods
    from openfisca_survey_manager.surveys import Survey  # trailing
    x = 'é'; from openfisca_survey_manager.tables import Table
    """
    once = new(code)
    assert once == textwrap.dedent(
        """\
        import os  # keep
        from openfisca_core import periods
        from openfisca_data_manager.core.survey import Survey  # trailing
        x = 'é'; from openfisca_data_manager.core.table import Table
        """
    )
    again = rewrite_source(once)
    assert again.source == once
    assert not again.changed


def test_relative_imports_and_similar_names_are_ignored():
    code = "from . import openfisca_survey_manager\nimport openfisca_survey_manager_extra\n"
    result = rewrite_source(code)
    assert result.source == code


def test_crlf_newlines_are_preserved():
    code = "import os\r\nfrom openfisca_survey_manager.utils import asof, load_table\r\n"
    assert rewrite_source(code).source == (
        "import os\r\nfrom openfisca_policy.legislation_asof import asof\r\n"
        "from openfisca_data_manager.core.dataset import load_table\r\n"
    )


def test_syntax_error_is_reported():
    result = rewrite_source("from openfisca_survey_manager.surveys import (\n")
    assert not result.changed
    assert "syntax error" in unresolved(result)[0]


# -- notebooks ---------------------------------------------------------------------------------------


def _notebook(*sources) -> str:
    cells = [{"cell_type": "markdown", "metadata": {}, "source": ["openfisca_survey_manager.surveys doc"]}]
    cells += [
        {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": source}
        for source in sources
    ]
    notebook = {"cells": cells, "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
    return json.dumps(notebook, indent=1, ensure_ascii=False) + "\n"


def test_notebook_code_cells_with_magics():
    text = _notebook(
        ["%matplotlib inline\n", "!pip list\n", "from openfisca_survey_manager.utils import asof\n", "asof"],
        "import pandas",
    )
    new_text, results = mi.rewrite_notebook(text, "nb.ipynb")
    notebook = json.loads(new_text)
    assert notebook["cells"][1]["source"] == [
        "%matplotlib inline\n",
        "!pip list\n",
        "from openfisca_policy.legislation_asof import asof\n",
        "asof",
    ]
    assert notebook["cells"][0]["source"] == ["openfisca_survey_manager.surveys doc"]
    assert len(results) == 1
    # Only the code line differs from the original JSON.
    assert new_text == text.replace(
        "openfisca_survey_manager.utils import asof", "openfisca_policy.legislation_asof import asof"
    )


# -- CLI ---------------------------------------------------------------------------------------------


@pytest.fixture
def project(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("from openfisca_survey_manager.surveys import Survey\n")
    (tmp_path / "pkg" / "b.py").write_text(
        "from openfisca_survey_manager.input_dataframe_generator import randomly_init_variable\n"
    )
    (tmp_path / "pkg" / "clean.py").write_text("import os\n")
    (tmp_path / ".venv" / "lib").mkdir(parents=True)
    (tmp_path / ".venv" / "lib" / "dep.py").write_text("from openfisca_survey_manager.surveys import Survey\n")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "old.py").write_text("from openfisca_survey_manager.surveys import Survey\n")
    (tmp_path / "nb.ipynb").write_text(_notebook("from openfisca_survey_manager.tables import Table\n"))
    (tmp_path / "pyproject.toml").write_text('dependencies = [\n  "OpenFisca-Survey-Manager >=6.7, <7",\n]\n')
    (tmp_path / "requirements-dev.txt").write_text("openfisca-survey-manager\n")
    return tmp_path


def test_cli_check_does_not_write(project, capsys):
    before = (project / "pkg" / "a.py").read_text()
    assert main(["--check", str(project)]) == 1
    assert (project / "pkg" / "a.py").read_text() == before
    out = capsys.readouterr().out
    assert "2 would be changed" in out
    assert "b.py:1: cannot map openfisca_survey_manager.input_dataframe_generator.randomly_init_variable" in out
    assert "pyproject.toml:2" in out
    assert "requirements-dev.txt:1" in out
    assert "OpenFisca-Data-Manager >=7.0.0, <8.0.0" in out
    assert ".venv" not in out
    assert "old.py" not in out


def test_cli_diff(project, capsys):
    assert main(["--diff", str(project / "pkg")]) == 0
    out = capsys.readouterr().out
    assert "-from openfisca_survey_manager.surveys import Survey" in out
    assert "+from openfisca_data_manager.core.survey import Survey" in out
    assert (project / "pkg" / "a.py").read_text() == "from openfisca_survey_manager.surveys import Survey\n"


def test_cli_writes_in_place(project, capsys):
    assert main([str(project)]) == 0
    assert (project / "pkg" / "a.py").read_text() == "from openfisca_data_manager.core.survey import Survey\n"
    assert "openfisca_data_manager.core.table import Table" in (project / "nb.ipynb").read_text()
    assert (project / ".venv" / "lib" / "dep.py").read_text().startswith("from openfisca_survey_manager")
    assert (project / "pyproject.toml").read_text().count("OpenFisca-Survey-Manager") == 1
    capsys.readouterr()
    assert main(["--check", str(project)]) == 0


def test_cli_no_notebooks_and_strict(project, capsys):
    assert main(["--no-notebooks", "--strict", "--diff", str(project)]) == 2
    out = capsys.readouterr().out
    assert "nb.ipynb" not in out


def test_cli_print_mapping(capsys):
    assert main(["--print-mapping"]) == 0
    assert capsys.readouterr().out == mapping_table_markdown()


# -- mapping consistency -----------------------------------------------------------------------------


def _targets():
    for rel, rule in RULES.items():
        if rule.target is not None:
            yield rel, rule.target, None
        for name, (module, new_name) in rule.symbols.items():
            yield f"{rel}:{name}", module, new_name


@pytest.mark.parametrize(("old", "module", "name"), list(_targets()), ids=lambda value: str(value))
def test_every_target_exists(old, module, name):
    imported = importlib.import_module(module)
    if name is not None:
        assert hasattr(imported, name), f"{module}.{name} missing (for {old})"


# Public names of the Survey-Manager 6.7.1 re-export modules (``__all__``), which must all resolve.
SURVEY_MANAGER_6_7_NAMES = {
    "": ["SurveyConfigError", "SurveyIOError", "SurveyManagerError"],
    "aggregates": ["AbstractAggregates"],
    "calibration": ["Calibration"],
    "calmar": ["calmar", "check_calmar"],
    "common": list(mi._LEGISLATION_NAMES),
    "config": ["Config"],
    "configuration": [
        "Config",
        "config_ini",
        "default_config_files_directory",
        "is_in_ci",
        "openfisca_survey_manager_location",
        "private_run_with_data",
        "test_config_files_directory",
    ],
    "core": ["NoMoreDataError", "Survey", "SurveyCollection", "Table"],
    "core.input_data": ["set_table_in_survey", "load_table"],
    "io": ["read_sas", "read_spss", "read_dbf"],
    "paths": [
        "config_ini",
        "default_config_files_directory",
        "is_in_ci",
        "openfisca_survey_manager_location",
        "private_run_with_data",
        "test_config_files_directory",
    ],
    "policy.scenarios": ["AbstractSurveyScenario", "ReformScenario"],
    "processing": ["Calibration", "calmar", "check_calmar", "clean_data_frame", "harmonize_data_frame_columns"],
    "processing.weights": ["Calibration", "calmar", "check_calmar"],
    "read_dbf": ["read_dbf"],
    "read_sas": ["read_sas"],
    "read_spss": ["read_spss"],
    "scenarios": ["AbstractSurveyScenario", "ReformScenario"],
    "scenarios.abstract_scenario": ["AbstractSurveyScenario"],
    "scenarios.reform_scenario": ["ReformScenario"],
    "simulation_builder": ["SimulationBuilder", "diagnose_variable_mismatch"],
    "survey_collections": ["SurveyCollection"],
    "surveys": ["NoMoreDataError", "Survey"],
    "tables": ["Table"],
    "temporary": ["temporary_store_decorator", "get_store", "save_hdf_r_readable"],
    "utils": [*mi._LEGISLATION_NAMES, "load_table"],
    "statshelpers": ["mark_weighted_percentiles", "weighted_quantiles"],
    "coicop": ["build_raw_coicop_nomenclature"],
}


def _names():
    import openfisca_policy

    names = dict(SURVEY_MANAGER_6_7_NAMES)
    names["policy"] = list(openfisca_policy.__all__)
    names["simulations"] = [
        name
        for name in openfisca_policy.__all__
        if name not in ("AbstractAggregates", "SimulationBuilder", "diagnose_variable_mismatch")
    ]
    return [(rel, name) for rel, values in names.items() for name in values]


@pytest.mark.parametrize(("rel", "name"), _names())
def test_survey_manager_public_names_resolve(rel, name):
    target = resolve(rel, name)
    assert target is not None, f"{rel}.{name} is not mapped"
    module, new_name = target
    imported = importlib.import_module(module or new_name)
    if module:
        assert hasattr(imported, new_name)


def test_guide_contains_generated_mapping_table():
    guide = Path(__file__).resolve().parent.parent / "docs" / "migrate-from-survey-manager.md"
    assert mapping_table_markdown() in guide.read_text(encoding="utf-8")
