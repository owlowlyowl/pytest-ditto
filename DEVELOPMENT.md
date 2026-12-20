# Development

## Prerequisites

- [pixi](https://pixi.sh/) (v0.69+) — environment and task management
- [Docker](https://www.docker.com/) — only for running backend examples (PostgreSQL, Redis)

## Setup

Clone the repository and install the default environment:

```bash
git clone https://github.com/owlowlyowl/pytest-ditto.git
cd pytest-ditto
pixi install
```

The package is installed in editable mode automatically via the workspace config.

Clone with full history, not `--depth`: every package's version comes from
`git describe`, which fails in a shallow clone. To fix one, run
`git fetch --unshallow --tags`. The install writes `src/ditto/_version.py`, which
isn't tracked.

## Environments

pixi manages multiple isolated environments for different tasks:

| Environment | Purpose | Key dependencies |
|-------------|---------|------------------|
| `default` | Basic development | pytest-ditto (editable) |
| `py312` | Test on Python 3.12 | pytest, pytest-cov, hypothesis |
| `py313` | Test on Python 3.13 | pytest, pytest-cov, hypothesis |
| `py314` | Test on Python 3.14 | pytest, pytest-cov, hypothesis |
| `pandas-py312`–`py314` | Test the pandas plugin | pytest-ditto-pandas (editable) |
| `pickle-py312`–`py314` | Test the pickle plugin | pytest-ditto-pickle (editable) |
| `polars-py312`–`py314` | Test the polars plugin | pytest-ditto-polars (editable) |
| `pyarrow-py312`–`py314` | Test the PyArrow plugin | pytest-ditto-pyarrow (editable) |
| `lint` | Linting and type checking | pre-commit, ruff, ty |
| `docs` | Documentation | zensical, mkdocstrings-python |
| `build` | Package building | uv |
| `examples` | Run backend examples | duckdb, redis, psycopg2 |
| `integration` | Standalone CLI and backend integration tests | duckdb, redis, psycopg2 |

Install a specific environment:

```bash
pixi install -e py312
pixi install -e lint
```

## Testing

Run tests on a specific Python version:

```bash
pixi run -e py312 test
pixi run -e py313 test
pixi run -e py314 test
```

With coverage:

```bash
pixi run -e py312 test-cov
```

Coverage reports are generated in HTML, terminal, and XML formats.

### Plugin tests

First-party recorder plugins live under `plugins/<name>/`, each a separate
distribution with its own `pyproject.toml`, tests, `ditto.lock` and snapshots.
The `<name>-py312`/`py313`/`py314` environments install the plugin from
`plugins/<name>` as an editable path dependency next to core, and its tasks run
from the plugin's directory, the way a third-party plugin's suite runs:

```bash
pixi run -e pandas-py312 test-pandas       # pandas plugin tests
pixi run -e pandas-py312 verify-pandas     # its snapshots against its ditto.lock
pixi run -e pickle-py312 test-pickle       # pickle plugin tests
pixi run -e pickle-py312 verify-pickle     # its snapshots against its ditto.lock
pixi run -e polars-py312 test-polars       # polars plugin tests
pixi run -e polars-py312 verify-polars     # its snapshots against its ditto.lock
pixi run -e pyarrow-py312 test-pyarrow     # PyArrow plugin tests
pixi run -e pyarrow-py312 verify-pyarrow   # its snapshots against its ditto.lock
```

`pandas-floor-py312` runs the pandas plugin with the oldest pandas and pyarrow
its `pyproject.toml` allows. Raise its pins in the `pandas-floor` feature when
you raise those floors:

```bash
pixi run -e pandas-floor-py312 verify-pandas
```

The core environments (`default`, `py312`–`py314`) never install a plugin.
Plugins share core's version, computed from the same git tag.

A plugin's requirement on core is generated at build time: each plugin's
`hatch_build.py` adds `pytest-ditto>=<the plugin's version>,<3` to the
dependencies listed under `[tool.hatch.metadata.hooks.custom]` in its
`pyproject.toml`. Don't declare `pytest-ditto` there. All plugin `hatch_build.py`
files are identical copies, so each ships in its plugin's sdist; change them
together.

## Standalone integration tests

`tests/integration/` runs the real `ditto` CLI against small test-owned projects
using local, DuckDB, Redis and Postgres backends. Tests are grouped by behavior
and parameterized across backends: recording, lock rebuilding, replay, inventory,
verification and pruning. They assert exact locks, stored payloads, counts and
sizes; changed values fail until `update`, and remote pruning requires
`--shared`. Redis and Postgres run in Docker. It stays separate from `examples/`.

`tests/integration/harness/` contains command execution, storage access, project
setup and diagnostic artifacts. Scenario steps and assertions live in the test
modules so pytest can show detailed assertion differences. The demo projects use
the same payload values to keep backend configuration separate from test inputs.

The PR integration check is advisory. The release and manual pre-release
workflows require the full suite; a Docker startup or image-pull failure fails
the check instead of skipping the remote scenarios.

```bash
pixi run -e integration test-integration-local   # local and DuckDB only, no Docker
pixi run -e integration test-integration         # everything
```

Set `DITTO_INTEGRATION_ARTIFACTS_DIR` to keep each command's output, the lock
files and the backend state in a stable directory:

```bash
DITTO_INTEGRATION_ARTIFACTS_DIR=.pytest/integration-artifacts pixi run -e integration test-integration
```

## Linting & Type Checking

Run all linters (ruff check, ruff format, ty, zizmor) via pre-commit:

```bash
pixi run -e lint lint
```

[ty](https://docs.astral.sh/ty/) checks the core package and each plugin under
`plugins/*/src/`. It uses the minimum Python version from `requires-python` and
resolves dependencies from the Pixi `lint` environment. Run it with

```bash
pixi run -e lint typecheck
```

Audit the GitHub Actions workflows and Dependabot config with
[zizmor](https://docs.zizmor.sh). Without a `GH_TOKEN` it skips the online audits,
which CI runs:

```bash
pixi run -e lint workflow-lint
```

Workflows pin every action to a commit SHA with the version in a comment
(`uses: owner/action@<sha> # vX.Y.Z`); Dependabot updates both.

### Pre-commit hooks

The project uses pre-commit with local hooks that run through pixi. The hooks are:

1. **ruff** — linting with auto-fix (`src/` and `tests/`)
2. **ruff-format** — code formatting (`src/` and `tests/`)
3. **ty** — type checking (`src/` and `plugins/*/src/`)

Install pre-commit hooks for automatic checks on commit:

```bash
pixi run -e lint pre-commit install
```

## Documentation

Preview the documentation site locally:

```bash
pixi run -e docs docs-serve
```

This starts a live-reload server at `http://localhost:8000`.

Build the static site:

```bash
pixi run -e docs docs-build
```

Output goes to `docs/site/` (gitignored).

The documentation is built with [Zensical](https://zensical.org/) and uses
[mkdocstrings](https://mkdocstrings.github.io/) for API reference generation
from docstrings.

### Documentation structure

```
docs/
├── mkdocs.yml        # Zensical configuration
└── src/              # Markdown source files
    ├── index.md
    ├── getting-started.md
    ├── guides/       # Prose guides
    ├── cli/          # CLI reference
    ├── reference/    # API reference (auto-generated)
    └── img/          # Screenshots
```

## Building

Build the sdist and wheel of core and every plugin, then verify them:

```bash
pixi run -e build build              # emptied first; one directory per package
pixi run -e build verify-artifacts   # add --version X.Y.Z to require a version
```

Output goes to `dist/<distribution>/`, e.g. `dist/pytest-ditto/` and
`dist/pytest-ditto-pandas/`. Every package is versioned from the same git tag by
`version_builder.py`, through [hatch](https://hatch.pypa.io/): a tagged commit gets
the tag (`2.0.0`, `2.0.0rc1`), and the Nth commit after it gets
`<tag>.post0.dev<N>+<sha>`.

`verify-artifacts` checks every package's wheel and sdist, and a wheel rebuilt
from the sdist, then installs each one in a clean venv. For core, it checks the
package boundary and a snapshot round trip. For each plugin, it checks the
generated `pytest-ditto>=<version>,<3` requirement, that every recorder and its
mark load, that `import ditto` doesn't import the plugin, and `ditto doctor`.

## Releasing

Publishing a GitHub release starts `.github/workflows/release.yml`. One tag
releases core and every plugin at the same version.

Two jobs run in parallel before publishing.

- `release-artifacts.yml` builds and verifies every wheel and source distribution
  against the tag's version.
- `release-checks.yml` runs the CI checks and builds the documentation.
  It adds the core and plugin suites on Python 3.13 and 3.14, the pandas
  dependency floor on 3.12, and portability tests on Windows and macOS for
  all three Python versions. The standalone integration suite exercises local,
  DuckDB, Redis and PostgreSQL backends.

Both jobs must pass before publishing to PyPI. The publish job uploads the
verified files, core first, then plugins. It uses `skip-existing` so a partial
publish can be retried.

To rehearse a release, run **Pre-release Testing** manually on the desired
branch or tag. It uses the same workflows without requiring a specific
package version or publishing anything. It also runs weekly on `main`, so the
full compatibility matrix catches breakage between releases.

## Examples

Self-contained examples demonstrating different backends:

### Local (file-based)

```bash
pixi run -e examples examples-local
```

### DuckDB

```bash
pixi run -e examples examples-duckdb
```

Reset the DuckDB database:

```bash
pixi run -e examples examples-duckdb-reset
```

### PostgreSQL (requires Docker)

```bash
pixi run -e examples examples-postgres-up      # start container
pixi run -e examples examples-postgres         # run examples
pixi run -e examples examples-postgres-down    # stop container
pixi run -e examples examples-postgres-reset   # remove container + volume
```

### Redis (requires Docker)

```bash
pixi run -e examples examples-redis-up         # start container
pixi run -e examples examples-redis            # run examples
pixi run -e examples examples-redis-down       # stop container
pixi run -e examples examples-redis-reset      # remove container + volume
```

## CI

Pull requests to `main` and pushes to `main` run eight jobs in
`.github/workflows/ci.yml`, all on Linux with Python 3.12.

- **Quality** runs Ruff, ty and zizmor in one Pixi environment.
  Each runs even if an earlier one fails, so one run reports every problem.
- **Core** verifies committed snapshots, then runs the core suite with branch
  coverage (80% minimum), distributed with `pytest-xdist` (`-n auto`).
- **Plugins** runs four independent jobs. Each runs its full plugin suite in
  read-only mode against the plugin's `ditto.lock`.
- **Packages** builds and verifies every wheel and sdist without uploading
  them.
- **CI** requires every job above to succeed.

Failed PR jobs retain test reports for seven days. Separate workflows provide
the required **Kind label** and **Build documentation** checks. Pushes to `main`
also deploy the documentation to GitHub Pages.

The full compatibility matrix runs in [release checks](#releasing): on every
release, on a manual **Pre-release Testing** run and weekly on `main`.

## Project Layout

```
├── src/ditto/            # Package source
│   ├── __init__.py       # Public API exports
│   ├── plugin.py         # pytest plugin hooks
│   ├── snapshot.py       # Snapshot fixture implementation
│   ├── cli.py            # CLI commands (click)
│   ├── recorders/        # Built-in recorders (pickle, yaml, json)
│   ├── backends/         # Storage backends (fsspec, transforms)
│   └── exceptions.py     # Exception hierarchy
├── tests/ci/             # Test suite
├── examples/             # Backend examples (local, postgres, redis, duckdb)
├── docs/                 # Documentation source
├── pyproject.toml        # Package metadata + pixi config
└── .github/workflows/    # CI workflows
```
