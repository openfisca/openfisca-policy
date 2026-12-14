# Changelog

## 7.0.0 (unreleased)

First release of OpenFisca-Policy, split from OpenFisca-Survey-Manager 6.7.1
(`openfisca_survey_manager.policy` → `openfisca_policy`). Survey data access comes from OpenFisca-Data-Manager.

* Dependencies: `OpenFisca-Data-Manager >=7.0.0, <8` as a regular (PyPI) requirement; the git source is kept in
  `[tool.uv.sources]` until Data-Manager is published. OpenFisca-Core `< 47` (as Survey-Manager 6.7.0).
* `simulations` imports `load_table` from `openfisca_data_manager.core.dataset` and `do_nothing` from
  `openfisca_policy.legislation_asof`: importing the package emits no `DeprecationWarning` (Survey-Manager #405, #407).
