<p align="center"><img src="docs/assets/banner.png" alt="sql-executor: Run SQL from standard input against PostgreSQL databases" width="880"></p>
<p align="center"><strong>Run SQL from standard input against PostgreSQL databases</strong></p>
<p align="center"><a href="LICENSE"><img src="https://img.shields.io/github/license/conao3/python-sql-executor" alt="License"></a> <a href="https://github.com/conao3/python-sql-executor/stargazers"><img src="https://img.shields.io/github/stars/conao3/python-sql-executor?style=flat" alt="GitHub stars"></a></p>
<p align="center"><a href="#installation">Installation</a> | <a href="#usage">Usage</a> | <a href="#capabilities">Capabilities</a> | <a href="#license">License</a></p>

Running multi-statement SQL scripts against PostgreSQL from automation pipelines or editors often fails when naive semicolon splitting breaks on quoted strings, dollar-quoted functions, or comments. `sql-executor` executes SQL from standard input or UTF-8 files over SQLAlchemy with syntax-aware statement splitting. It reports per-statement elapsed time and affected row counts, and supports rolling back transactions for dry runs.

## Installation

Clone the repository and install dependencies with Poetry:

```bash
git clone https://github.com/conao3/python-sql-executor.git
cd python-sql-executor
poetry install
```

## Usage

Pipe SQL through standard input or pass a file path with `--file`:

```bash
cat <<'SQL' | poetry run sql-executor --url postgresql+psycopg://postgres:postgres@localhost:5432/app
SELECT 1;
UPDATE users SET active = true WHERE id = 42;
SQL
```

Run a UTF-8 SQL file and roll back all changes after verification:

```bash
poetry run sql-executor \
  --url postgresql+psycopg://postgres:postgres@localhost:5432/app \
  --file migration.sql \
  --rollback
```

Example per-statement summary output:

```text
[1] 0.002s | rows: 1
[2] 0.005s | rows: 1
Transaction rolled back.
```

## Capabilities

- Splits SQL scripts with awareness of single/double quotes, PostgreSQL dollar-quoted blocks (`$$...$$`), and line or block comments.
- Accepts SQL from standard input or UTF-8 files via `--file`.
- Prints elapsed execution time and row count for each executed statement.
- Supports `--rollback` to test DDL and DML scripts safely inside a rolled-back transaction.

## License

Licensed under the [Apache License 2.0](LICENSE). Copyright (c) conao3.
