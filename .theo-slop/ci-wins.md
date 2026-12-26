# CI execution time

One opportunity in `.github/workflows/ci.yml`: reuse Poetry's downloaded
artifacts. Median paired saving is **1.009907179 seconds** per warm install
in this VM. GitHub runner savings depend on hit rate and restore/save cost.

| Pair | Empty cache (s) | Reused cache (s) | Saved (s) |
| ---: | ---: | ---: | ---: |
| 1 | 5.265416317 | 1.877137043 | 3.388279274 |
| 2 | 2.642854010 | 2.046295172 | 0.596558838 |
| 3 | 2.652369060 | 1.642461881 | 1.009907179 |

Time `poetry install --no-interaction` with perf_counter_ns around each
subprocess, Poetry 2.5.3 and Python 3.12.14. Use a new POETRY_CACHE_DIR
per pair and a new POETRY_VIRTUALENVS_PATH for each invocation. Include
environment creation and project installation. Exclude queue wait, pipx
bootstrap, tests and remote cache transfer. CI uses Python 3.14.

Consider caching Poetry's artifacts and repository metadata keyed by OS,
architecture, Python, Poetry and poetry.lock. Keep the install step. Confirm
net savings on hosted runners including transfer overhead before adoption.

The single test job has ref concurrency with cancellation and a 15-minute
timeout. Checkout and setup-python use release tags matching actions.lock.
No duplicate builds, Nix, Cargo, forced serial jobs or explicit source
builds. Poetry bootstrap via pipx has no explicit cache. No separate saving
claimed for that step. Workflow and lock file remain unchanged.
