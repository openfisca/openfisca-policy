# Migrate from OpenFisca-Survey-Manager

OpenFisca-Survey-Manager is split into two packages:

| Package | Python package | Contents |
| --- | --- | --- |
| [OpenFisca-Data-Manager](https://github.com/openfisca/openfisca-data-manager) | `openfisca_data_manager` | configuration (`config`), survey collections, surveys and tables (`core`), readers and writers (`io`), cleaning and harmonization (`processing`), temporary HDF stores (`temporary`), the `build-collection` script |
| [OpenFisca-Policy](https://github.com/openfisca/openfisca-policy) | `openfisca_policy` | simulations, simulation builder, survey scenarios, aggregates, calibration and CALMAR, COICOP, matching, statistics helpers, variables helpers, legislation "as of" helpers |

OpenFisca-Policy depends on OpenFisca-Data-Manager. This guide explains how to move a downstream project
(country data package, scenario project, application) to the new imports, with the `migrate-imports` codemod
shipped with OpenFisca-Policy.

## Why

Survey-Manager mixed two concerns with different users and release rhythms: data plumbing (configuration,
collections, readers) and policy simulation (scenarios, aggregates, calibration). Projects that only build
input data no longer need OpenFisca-Core simulation helpers, and the policy layer can evolve without forcing a
data-layer release. The split also removes years of deprecated root modules (`surveys`, `tables`, `paths`,
`utils`, ...).

## Guarantees

- **OpenFisca-Survey-Manager 7.0 is a compatibility release.** It depends on OpenFisca-Data-Manager and
  OpenFisca-Policy and re-exports everything, including the old root paths
  (`openfisca_survey_manager.surveys`, `openfisca_survey_manager.paths`, `openfisca_survey_manager.utils`,
  ...). Existing code keeps working, with `DeprecationWarning`s.
- **The 6.x series is maintained for 6 months** (bug fixes) for projects that pin `<7`.
- **`config.ini` / `raw_data.ini` keep working.** OpenFisca-Data-Manager still reads the INI configuration.
  Moving to the YAML configuration is optional and separate: see
  [the Data-Manager guide](https://github.com/openfisca/openfisca-data-manager/blob/main/docs/migrate-from-survey-manager.md)
  (`migrate-survey-manager-config`).
- The codemod only touches `openfisca_survey_manager` imports and dotted usages; it never edits dependency
  files and leaves anything it cannot map untouched (and lists it).

## Install

```shell
pip install "OpenFisca-Policy >=7.0.0, <8.0.0"          # also installs OpenFisca-Data-Manager
# or, for a data-only project:
pip install "OpenFisca-Data-Manager >=7.0.0, <8.0.0"
```

The codemod lives in OpenFisca-Policy. It only uses the standard library and can run from a throw-away
environment, without installing anything in the project being migrated (once OpenFisca-Policy is published on
PyPI; until then use `pip install git+https://github.com/openfisca/openfisca-policy.git`):

```shell
uvx --from OpenFisca-Policy migrate-imports --check .
# or: pipx run --spec OpenFisca-Policy migrate-imports --check .
```

## Run the codemod

```shell
migrate-imports --check --diff .   # preview: no write, unified diff, exit code 1 if something would change
migrate-imports .                  # rewrite in place
migrate-imports --check .          # in CI: fails (exit 1) as long as old imports remain
```

Options:

| Option | Effect |
| --- | --- |
| `PATH ...` | files or directories (default: current directory); `.venv`, `.git`, `build`, `dist`, `*.egg-info`, caches are skipped |
| `--check` | never write; exit 1 if files would change |
| `--diff` | print a unified diff; does not write unless `--write` is also given |
| `--no-notebooks` | skip `*.ipynb` (by default code cells are rewritten, outputs and Markdown cells are not touched) |
| `--strict` | exit 2 if unresolved cases remain |
| `--verbose` | list every string reference |
| `--print-mapping` | print the mapping table below |

What is rewritten:

- `from openfisca_survey_manager.x import a, b as c`, including parenthesised multi-line imports. When the
  names now live in different modules, the statement is split:

  ```python
  from openfisca_survey_manager.utils import asof, load_table
  # becomes
  from openfisca_policy.legislation_asof import asof
  from openfisca_data_manager.core.dataset import load_table
  ```

- `from openfisca_survey_manager import x` where `x` is a submodule (`from openfisca_survey_manager import
  matching` becomes `from openfisca_policy import matching`; `from openfisca_survey_manager import surveys`
  becomes `from openfisca_data_manager.core import survey as surveys`, so the local name is kept).
- `import openfisca_survey_manager.x.y [as z]`.
- Dotted usages such as `openfisca_survey_manager.simulations.Simulation` (the matching `import` statement
  is rewritten to import the new modules).

What is only reported (file:line):

- **Unresolved** names or modules without equivalent (see the table), `import openfisca_survey_manager`
  without mappable usage, star imports of split modules.
- **String references** such as `mock.patch("openfisca_survey_manager.surveys.Survey")` or logger names.
- **Dependency declarations** in `pyproject.toml`, `setup.py`, `setup.cfg`, `requirements*.txt`,
  `environment*.yml`, with a suggested replacement computed from the imports actually used.

Comments placed inside a rewritten parenthesised import are moved above it. The rewritten imports are not
re-sorted: run your import sorter afterwards (`ruff check --select I --fix`, `isort`).

## Pre-check on Survey-Manager 6.7.x

Before migrating, check that your code no longer relies on deprecated paths that the codemod will move, and
that the test suite is green:

```shell
python -W error::DeprecationWarning -m pytest
# if third-party libraries emit DeprecationWarnings too, restrict to Survey-Manager's own:
python -W "error:openfisca_survey_manager:DeprecationWarning" -m pytest
```

On 6.7.x, the policy shims (`aggregates`, `calibration`, `calmar`, `coicop`, `matching`, `scenarios`,
`simulation_builder`, `simulations`, `statshelpers`, `utils`, `variables`) emit a `DeprecationWarning`;
the data shims (`surveys`, `survey_collections`, `tables`, `paths`, `config`, `read_*`) do not, so run
`migrate-imports --check` as well.

## Mapping

Generated from the codemod (`migrate-imports --print-mapping`; a test keeps this table in sync).
"all names": every name keeps its name in the new module; "other names": names not listed in the following
rows; "module import": `import openfisca_survey_manager.x` (or `from openfisca_survey_manager import x`).
Both spellings of the renamed subpackages are handled: `configuration.*` (6.x) and `config.*`, `common.*`
(6.x) and `utils.*`.

<!-- mapping:start -->
| Old module | Name | New location | Note |
| --- | --- | --- | --- |
| `openfisca_survey_manager` | `SurveyConfigError` | `openfisca_data_manager.SurveyConfigError` | package root: exceptions and legacy configuration globals |
| `openfisca_survey_manager` | `SurveyIOError` | `openfisca_data_manager.SurveyIOError` |  |
| `openfisca_survey_manager` | `SurveyManagerError` | `openfisca_data_manager.SurveyManagerError` |  |
| `openfisca_survey_manager` | `config_ini` | `openfisca_data_manager.config.paths.config_ini` |  |
| `openfisca_survey_manager` | `default_config_files_directory` | `openfisca_data_manager.config.paths.default_config_files_directory` |  |
| `openfisca_survey_manager` | `is_in_ci` | `openfisca_data_manager.config.paths.is_in_ci` |  |
| `openfisca_survey_manager` | `openfisca_survey_manager_location` | `openfisca_data_manager.config.paths.openfisca_data_manager_location` |  |
| `openfisca_survey_manager` | `private_run_with_data` | `openfisca_data_manager.config.paths.private_run_with_data` |  |
| `openfisca_survey_manager` | `test_config_files_directory` | `openfisca_data_manager.config.paths.test_config_files_directory` |  |
| `openfisca_survey_manager.aggregates` | all names | `openfisca_policy.aggregates` |  |
| `openfisca_survey_manager.calibration` | all names | `openfisca_policy.calibration` |  |
| `openfisca_survey_manager.calmar` | all names | `openfisca_policy.calmar` |  |
| `openfisca_survey_manager.coicop` | all names | `openfisca_policy.coicop` |  |
| `openfisca_survey_manager.common` | all names | `openfisca_policy.legislation_asof` |  |
| `openfisca_survey_manager.common.misc` | all names | `openfisca_policy.legislation_asof` |  |
| `openfisca_survey_manager.config` | other names | `openfisca_data_manager.config` |  |
| `openfisca_survey_manager.config` | `openfisca_survey_manager_location` | `openfisca_data_manager.config.openfisca_data_manager_location` |  |
| `openfisca_survey_manager.config.models` | all names | `openfisca_data_manager.config.models` |  |
| `openfisca_survey_manager.config.paths` | other names | `openfisca_data_manager.config.paths` |  |
| `openfisca_survey_manager.config.paths` | `openfisca_survey_manager_location` | `openfisca_data_manager.config.paths.openfisca_data_manager_location` |  |
| `openfisca_survey_manager.config_files_templates` | all names | `openfisca_data_manager.config_files_templates` |  |
| `openfisca_survey_manager.configuration` | other names | `openfisca_data_manager.config` |  |
| `openfisca_survey_manager.configuration` | `openfisca_survey_manager_location` | `openfisca_data_manager.config.openfisca_data_manager_location` |  |
| `openfisca_survey_manager.configuration.models` | all names | `openfisca_data_manager.config.models` |  |
| `openfisca_survey_manager.configuration.paths` | other names | `openfisca_data_manager.config.paths` |  |
| `openfisca_survey_manager.configuration.paths` | `openfisca_survey_manager_location` | `openfisca_data_manager.config.paths.openfisca_data_manager_location` |  |
| `openfisca_survey_manager.core` | all names | `openfisca_data_manager.core` |  |
| `openfisca_survey_manager.core.dataset` | all names | `openfisca_data_manager.core.dataset` |  |
| `openfisca_survey_manager.core.input_data` | module import | `openfisca_data_manager.core.input_data` |  |
| `openfisca_survey_manager.core.input_data` | `load_table` | `openfisca_data_manager.core.dataset.load_table` |  |
| `openfisca_survey_manager.core.input_data` | `set_table_in_survey` | `openfisca_data_manager.core.input_data.set_table_in_survey` |  |
| `openfisca_survey_manager.core.survey` | all names | `openfisca_data_manager.core.survey` |  |
| `openfisca_survey_manager.core.table` | all names | `openfisca_data_manager.core.table` |  |
| `openfisca_survey_manager.exceptions` | all names | `openfisca_data_manager.exceptions` |  |
| `openfisca_survey_manager.google_colab` | module import | `(none)` | no equivalent (create_raw_data_ini was not ported) |
| `openfisca_survey_manager.input_dataframe_generator` | `set_table_in_survey` | `openfisca_data_manager.core.input_data.set_table_in_survey` | make_input_dataframe_by_entity, random_data_generator, randomly_init_variable and build_input_dataframe_from_test_case have no public equivalent (test helpers) |
| `openfisca_survey_manager.io` | all names | `openfisca_data_manager.io` |  |
| `openfisca_survey_manager.io.hdf` | all names | `openfisca_data_manager.io.hdf` |  |
| `openfisca_survey_manager.io.readers` | all names | `openfisca_data_manager.io.readers` |  |
| `openfisca_survey_manager.io.writers` | all names | `openfisca_data_manager.io.writers` |  |
| `openfisca_survey_manager.matching` | all names | `openfisca_policy.matching` |  |
| `openfisca_survey_manager.paths` | other names | `openfisca_data_manager.config.paths` |  |
| `openfisca_survey_manager.paths` | `openfisca_survey_manager_location` | `openfisca_data_manager.config.paths.openfisca_data_manager_location` |  |
| `openfisca_survey_manager.processing` | other names | `openfisca_data_manager.processing` | calibration helpers moved to openfisca_policy |
| `openfisca_survey_manager.processing` | `Calibration` | `openfisca_policy.calibration.Calibration` |  |
| `openfisca_survey_manager.processing` | `calmar` | `openfisca_policy.calmar.calmar` |  |
| `openfisca_survey_manager.processing` | `check_calmar` | `openfisca_policy.calmar.check_calmar` |  |
| `openfisca_survey_manager.processing.cleaning` | all names | `openfisca_data_manager.processing.cleaning` |  |
| `openfisca_survey_manager.processing.harmonization` | all names | `openfisca_data_manager.processing.harmonization` |  |
| `openfisca_survey_manager.processing.weights` | `Calibration` | `openfisca_policy.calibration.Calibration` | split between openfisca_policy.calibration and openfisca_policy.calmar |
| `openfisca_survey_manager.processing.weights` | `calmar` | `openfisca_policy.calmar.calmar` |  |
| `openfisca_survey_manager.processing.weights` | `check_calmar` | `openfisca_policy.calmar.check_calmar` |  |
| `openfisca_survey_manager.processing.weights.calibration` | all names | `openfisca_policy.calibration` |  |
| `openfisca_survey_manager.processing.weights.calmar` | all names | `openfisca_policy.calmar` |  |
| `openfisca_survey_manager.read_dbf` | module import | `openfisca_data_manager.io.readers` |  |
| `openfisca_survey_manager.read_dbf` | `read_dbf` | `openfisca_data_manager.io.readers.read_dbf` |  |
| `openfisca_survey_manager.read_sas` | module import | `openfisca_data_manager.io.readers` |  |
| `openfisca_survey_manager.read_sas` | `read_sas` | `openfisca_data_manager.io.readers.read_sas` |  |
| `openfisca_survey_manager.read_spss` | module import | `openfisca_data_manager.io.readers` |  |
| `openfisca_survey_manager.read_spss` | `read_spss` | `openfisca_data_manager.io.readers.read_spss` |  |
| `openfisca_survey_manager.scenarios` | all names | `openfisca_policy.scenarios` |  |
| `openfisca_survey_manager.scenarios.abstract_scenario` | all names | `openfisca_policy.scenarios.abstract_scenario` |  |
| `openfisca_survey_manager.scenarios.reform_scenario` | all names | `openfisca_policy.scenarios.reform_scenario` |  |
| `openfisca_survey_manager.scripts` | all names | `openfisca_data_manager.scripts` |  |
| `openfisca_survey_manager.scripts.build_collection` | all names | `openfisca_data_manager.scripts.build_collection` |  |
| `openfisca_survey_manager.simulation_builder` | all names | `openfisca_policy.simulation_builder` |  |
| `openfisca_survey_manager.simulations` | all names | `openfisca_policy.simulations` |  |
| `openfisca_survey_manager.statshelpers` | all names | `openfisca_policy.statshelpers` |  |
| `openfisca_survey_manager.survey_collections` | module import | `openfisca_data_manager.core.dataset` |  |
| `openfisca_survey_manager.survey_collections` | `SurveyCollection` | `openfisca_data_manager.core.dataset.SurveyCollection` |  |
| `openfisca_survey_manager.surveys` | module import | `openfisca_data_manager.core.survey` |  |
| `openfisca_survey_manager.surveys` | `NoMoreDataError` | `openfisca_data_manager.core.survey.NoMoreDataError` |  |
| `openfisca_survey_manager.surveys` | `Survey` | `openfisca_data_manager.core.survey.Survey` |  |
| `openfisca_survey_manager.surveys` | `SurveyCollection` | `openfisca_data_manager.core.dataset.SurveyCollection` |  |
| `openfisca_survey_manager.tables` | module import | `openfisca_data_manager.core.table` |  |
| `openfisca_survey_manager.tables` | `Table` | `openfisca_data_manager.core.table.Table` |  |
| `openfisca_survey_manager.temporary` | all names | `openfisca_data_manager.temporary` |  |
| `openfisca_survey_manager.tests.input_dataframe_generator` | `set_table_in_survey` | `openfisca_data_manager.core.input_data.set_table_in_survey` | make_input_dataframe_by_entity, random_data_generator, randomly_init_variable and build_input_dataframe_from_test_case have no public equivalent (test helpers) |
| `openfisca_survey_manager.utils` | `asof` | `openfisca_policy.legislation_asof.asof` | split: legislation helpers -> openfisca_policy.legislation_asof, load_table -> data manager |
| `openfisca_survey_manager.utils` | `do_nothing` | `openfisca_policy.legislation_asof.do_nothing` |  |
| `openfisca_survey_manager.utils` | `inflate_parameter_leaf` | `openfisca_policy.legislation_asof.inflate_parameter_leaf` |  |
| `openfisca_survey_manager.utils` | `inflate_parameters` | `openfisca_policy.legislation_asof.inflate_parameters` |  |
| `openfisca_survey_manager.utils` | `load_table` | `openfisca_data_manager.core.dataset.load_table` |  |
| `openfisca_survey_manager.utils` | `parameters_asof` | `openfisca_policy.legislation_asof.parameters_asof` |  |
| `openfisca_survey_manager.utils` | `variables_asof` | `openfisca_policy.legislation_asof.variables_asof` |  |
| `openfisca_survey_manager.utils.misc` | all names | `openfisca_policy.legislation_asof` |  |
| `openfisca_survey_manager.variables` | all names | `openfisca_policy.variables` |  |
| `openfisca_survey_manager.policy` | all names | `openfisca_policy` |  |
| `openfisca_survey_manager.policy.aggregates` | all names | `openfisca_policy.aggregates` |  |
| `openfisca_survey_manager.policy.calibration` | all names | `openfisca_policy.calibration` |  |
| `openfisca_survey_manager.policy.calmar` | all names | `openfisca_policy.calmar` |  |
| `openfisca_survey_manager.policy.coicop` | all names | `openfisca_policy.coicop` |  |
| `openfisca_survey_manager.policy.legislation_asof` | all names | `openfisca_policy.legislation_asof` |  |
| `openfisca_survey_manager.policy.matching` | all names | `openfisca_policy.matching` |  |
| `openfisca_survey_manager.policy.scenarios` | all names | `openfisca_policy.scenarios` |  |
| `openfisca_survey_manager.policy.scenarios.abstract_scenario` | all names | `openfisca_policy.scenarios.abstract_scenario` |  |
| `openfisca_survey_manager.policy.scenarios.reform_scenario` | all names | `openfisca_policy.scenarios.reform_scenario` |  |
| `openfisca_survey_manager.policy.simulation_builder` | all names | `openfisca_policy.simulation_builder` |  |
| `openfisca_survey_manager.policy.simulations` | all names | `openfisca_policy.simulations` |  |
| `openfisca_survey_manager.policy.statshelpers` | all names | `openfisca_policy.statshelpers` |  |
| `openfisca_survey_manager.policy.variables` | all names | `openfisca_policy.variables` |  |
<!-- mapping:end -->

Notable changes beyond the package name:

- `openfisca_survey_manager_location` is now `openfisca_data_manager_location` (the codemod keeps your local
  name with `as`).
- `load_table` moved from `utils` / `core.input_data` to `openfisca_data_manager.core.dataset`.
- `Calibration`, `calmar`, `check_calmar` (previously also under `processing` and `processing.weights`) are
  in `openfisca_policy.calibration` and `openfisca_policy.calmar`.
- Legislation helpers (`asof`, `parameters_asof`, `variables_asof`, `inflate_parameters`, ...) are in
  `openfisca_policy.legislation_asof`.
- No public equivalent: `google_colab.create_raw_data_ini`, and the test helpers of
  `input_dataframe_generator` other than `set_table_in_survey` (`make_input_dataframe_by_entity`,
  `random_data_generator`, `randomly_init_variable`, `build_input_dataframe_from_test_case`). Copy them in
  your test utilities if you need them.

## Worked cases

Counts below come from `migrate-imports --check --diff` runs on the current development branches.

### Data project (openfisca-france-data)

Input-data builders use collections, temporary stores and a few statistics helpers.

```shell
migrate-imports --check --diff .
# 101 files scanned, 33 would be changed, 53 import statements and 0 dotted usages rewritten.
```

```diff
-from openfisca_survey_manager.temporary import temporary_store_decorator
-from openfisca_survey_manager import matching
-from openfisca_survey_manager.statshelpers import mark_weighted_percentiles
-from openfisca_survey_manager.survey_collections import SurveyCollection
+from openfisca_data_manager.temporary import temporary_store_decorator
+from openfisca_policy import matching
+from openfisca_policy.statshelpers import mark_weighted_percentiles
+from openfisca_data_manager.core.dataset import SurveyCollection
```

The project uses both packages (statistics helpers, matching, scenarios), so replace
`OpenFisca-survey-manager >=3.0.0, <4.0.0` in `setup.py` by `OpenFisca-Policy >=7.0.0, <8.0.0` (and
`OpenFisca-Data-Manager >=7.0.0, <8.0.0` if you want to pin it explicitly). Then run `migrate-imports .`,
re-sort the imports and run the tests.

### Scenario project (openfisca-france-indirect-taxation)

Mostly `utils.asof`, the reform scenario, COICOP and statistics helpers, partly in notebooks.

```shell
migrate-imports --check --diff .
# 621 files scanned, 18 would be changed, 19 import statements and 0 dotted usages rewritten.
```

```diff
-from openfisca_survey_manager.utils import asof
+from openfisca_policy.legislation_asof import asof
-from openfisca_survey_manager import default_config_files_directory as config_files_directory
+from openfisca_data_manager.config.paths import (
+    default_config_files_directory as config_files_directory,
+)
```

Nine of the changed files are notebooks: only code cells are edited, outputs (which mention
`openfisca_survey_manager` in logs and tracebacks) are left as they are. Replace the unbounded
`"OpenFisca-Survey-Manager"` dependency of `pyproject.toml` by `OpenFisca-Policy >=7.0.0, <8.0.0`.

### Application (ceq-tunisie)

An application already on the 6.x canonical paths (`core.*`, `policy.*`):

```shell
migrate-imports --check --diff .
# 499 files scanned, 12 would be changed, 22 import statements and 0 dotted usages rewritten.
```

```diff
-from openfisca_survey_manager.core.input_data import set_table_in_survey
-from openfisca_survey_manager.policy.calmar import calmar
+from openfisca_data_manager.core.input_data import set_table_in_survey
+from openfisca_policy.calmar import calmar
```

The report also lists a string reference in a docstring (`openfisca_survey_manager.policy.calmar.calmar`,
to update by hand) and the `openfisca-survey-manager>=6.7.1,<7.0` pin, to replace by
`OpenFisca-Policy >=7.0.0, <8.0.0`. Applications usually also have a local `config.ini`: it keeps working;
the YAML migration is optional.

## FAQ

**My project pins `OpenFisca-Survey-Manager <7`. What happens?** Nothing: you stay on 6.x, maintained for
6 months. Migrate within that window: run the codemod, replace the dependency, drop the pin.

**My project has an unbounded pin (`OpenFisca-Survey-Manager`, `>=6`). What happens?** Your next install gets
7.0, the compatibility release: it installs OpenFisca-Data-Manager and OpenFisca-Policy and re-exports every
old path, so the code keeps running with `DeprecationWarning`s. Treat it as the signal to migrate; the
re-exports will be removed in a later major version.

**Do I need both packages?** Data-only projects (building collections, reading SAS/SPSS/Parquet) need only
OpenFisca-Data-Manager. Anything using simulations, scenarios, aggregates, calibration, COICOP, matching or
the legislation helpers needs OpenFisca-Policy (which brings OpenFisca-Data-Manager). The codemod's
dependency suggestion reflects the imports it rewrote.

**Can I keep `from openfisca_survey_manager import ...` during a transition?** Yes, with Survey-Manager 7.0
installed. Run `migrate-imports --check` in CI to make sure no new old import is added.

**Do I have to migrate `config.ini`?** No. See
[the Data-Manager guide](https://github.com/openfisca/openfisca-data-manager/blob/main/docs/migrate-from-survey-manager.md) for the optional
move to `data-manager.yaml`.

**The codemod reports a name as unresolved.** The name has no equivalent in the new packages (see the
notes in the mapping table) or the module is unknown. The line is left untouched; fix it by hand or open an
issue on OpenFisca-Policy.
