# Changelog

## 7.2.0

* Lineage join (`openfisca_policy.lineage`): `join(lineage, tax_benefit_system, model=None, injected=None)` maps the
  columns of a column lineage (`openfisca_data_manager.lineage`, read by attributes, so no version of Data-Manager is
  required) to the variables they feed, and reports `unknown_target`, `target_other_entity` (table of another entity
  than the variable), `target_computed` (the column overrides a formula), `injected_without_lineage` and
  `declared_not_injected`. `table_entity` maps a table name to an entity key.

## 7.1.1

* Fix: a categorical column whose categories are not in the order of the enum was silently mis-assigned
  (`series.cat.codes` used as the enum index). Categories that are all enum item names are now matched by name,
  and categories that are all valid integer indices are taken as indices; the conversion is reported as
  `categorical_by_name` (info) when the order differed. Other categories keep the conversion through codes and are
  reported as `categorical_mismatch` (error).

## 7.1.0

* Injection report: `Simulation.init_simulation` (and therefore every survey scenario) records what the injection does
  to the input data in `simulation.injection_report` (`openfisca_policy.injection_report.InjectionReport`): unknown
  columns dropped, calculated variables dropped or overriding their formula, variables in the table of another
  entity, `used_as_input_variables` absent from the data, missing values replaced by the default value, categorical
  columns whose category codes do not match the enum indices, values changed by the cast to an integer or boolean
  dtype, monthly values of a yearly variable summed. These decisions were logged at debug level only.
  `inspect_injection(tax_benefit_system, data, period)` is the dry run (injects, computes nothing, returns the report).
  The injection itself is unchanged.
* Found with it: a categorical column whose categories are not in the order of the enum is silently mis-assigned
  (`series.cat.codes` is used as the enum index); it is now reported as `categorical_mismatch` (error), not fixed.

## 7.0.0 (unreleased)

First release of OpenFisca-Policy, split from OpenFisca-Survey-Manager 6.7.1
(`openfisca_survey_manager.policy` → `openfisca_policy`). Survey data access comes from OpenFisca-Data-Manager.

* Dependencies: `OpenFisca-Data-Manager >=7.0.0, <8` as a regular (PyPI) requirement; the git source is kept in
  `[tool.uv.sources]` until Data-Manager is published. OpenFisca-Core `< 47` (as Survey-Manager 6.7.0).
* `simulations` imports `load_table` from `openfisca_data_manager.core.dataset` and `do_nothing` from
  `openfisca_policy.legislation_asof`: importing the package emits no `DeprecationWarning` (Survey-Manager #405, #407).
