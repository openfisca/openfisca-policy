# OpenFisca Policy

Policy-oriented survey simulation helpers extracted from OpenFisca Survey Manager.

This package contains simulations, scenario helpers, aggregates, calibration, matching, COICOP helpers and legislation-as-of utilities. It depends on `OpenFisca-Data-Manager` for survey data access.

## Migrating from OpenFisca-Survey-Manager

Rewrite the `openfisca_survey_manager` imports of a project with the bundled codemod:

```shell
migrate-imports --check --diff .   # preview
migrate-imports .                  # rewrite in place
```

See [docs/migrate-from-survey-manager.md](docs/migrate-from-survey-manager.md) for guarantees, the complete
mapping and worked examples.

## Development

```shell
uv sync --extra dev
uv run pytest
uv run ruff check
```
