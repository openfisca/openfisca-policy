# Backlog: `migrate-imports` codemod

Items deferred when the codemod was written (to confirm or do):

- Survey-Manager names with no public home in the new packages: `google_colab.create_raw_data_ini`, and the
  `input_dataframe_generator` test helpers other than `set_table_in_survey` (`make_input_dataframe_by_entity`,
  `random_data_generator`, `randomly_init_variable`, `build_input_dataframe_from_test_case`; a copy lives in
  `tests/input_dataframe_generator.py`, not packaged). The codemod reports them as unresolved.
- `openfisca_data_manager.core.input_data` (target of `set_table_in_survey`) must be on data-manager `main`,
  otherwise `tests/test_migrate_imports.py::test_every_target_exists` fails in CI.
- Module aliases (`from openfisca_survey_manager import processing`, `paths`, ...) keep only the names of the
  target module: `processing.Calibration` and `paths.openfisca_survey_manager_location` used as attributes
  are not rewritten.
- Cross-cell notebook usages (`import` in one cell, dotted usage in another) are not linked.
- String references (`mock.patch` targets, logger names) and dependency declarations are reported, never edited.
- Rewritten imports are not re-sorted (users run `ruff --select I --fix`).
- Python < 3.9 sources and files that do not parse are skipped (reported).
