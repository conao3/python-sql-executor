<p align="center"><img src="docs/assets/banner.png" alt="sql-executor: Run SQL from standard input against PostgreSQL databases" width="880"></p>

<p align="center"><strong>Run SQL from standard input against PostgreSQL databases</strong></p>

<p align="center"><a href="LICENSE"><img src="https://img.shields.io/github/license/conao3/python-sql-executor" alt="License"></a> <a href="https://github.com/conao3/python-sql-executor/stargazers"><img src="https://img.shields.io/github/stars/conao3/python-sql-executor?style=flat" alt="GitHub stars"></a></p>

<p align="center"><a href="#installation">Install</a> | <a href="#usage">Usage</a> | <a href="#license">License</a></p>

<h1>sql-executor</h1>

A simple command-line tool for executing SQL statements from stdin against PostgreSQL databases.

## Features

- Execute SQL from standard input or a UTF-8 file.
- Report the elapsed time and driver-provided row count for each statement.
- Commit on success by default, or roll back the open transaction with `--rollback`.

## Requirements

- Python 3.11+
- PostgreSQL database

## Installation

```bash
pip install sql-executor
```

Or install from source using Poetry:

```bash
git clone https://github.com/conao3/python-sql-executor.git
cd python-sql-executor
poetry install
```

## Usage

```text
sql-executor --url DATABASE_URL [--file PATH] [--rollback]
```

| Option | Description |
|--------|-------------|
| `--url DATABASE_URL` | Required SQLAlchemy connection URL. Plain `postgresql://` uses the included psycopg2 driver. |
| `--file PATH` | Read a UTF-8 script. Omit this option or pass `--file -` to read standard input. |
| `--rollback` | Execute the script, then roll back its open transaction instead of committing it. |
| `-h, --help` | Show help. |

Example URL: `postgresql://user@localhost:5432/mydb`. Prefer your driver's normal
credential configuration, such as a PostgreSQL password file, to embedding a
password in a shell command.

### Examples

Run a file directly or redirect it to standard input:

```bash
sql-executor --url postgresql://user@localhost:5432/mydb --file queries.sql
sql-executor --url postgresql://user@localhost:5432/mydb < queries.sql
```

Execute two statements without committing the open transaction:

```bash
printf '%s\n' "SELECT 'morning; afternoon'; SELECT 2;" |
  sql-executor --url postgresql://user@localhost:5432/mydb --rollback
```

### Script behavior

- The program prints the first line of each statement, not query result rows.
  The driver may report `-1` when a row count is unavailable.
- Semicolons in PostgreSQL string literals, double-quoted identifiers,
  dollar-quoted bodies, and comments are not statement separators. Empty or
  comment-only input exits successfully without opening a connection.
- A script that contains a NUL character is rejected before connecting, because
  the PostgreSQL client library ends a statement at the first NUL.
- A database error stops the script and returns a nonzero exit status. Earlier
  statements in the same open transaction are not committed. If available, the
  error includes the database's SQLSTATE code.
- `--rollback` is not a dry run: statements still execute. Explicit commits,
  sequence advances, and other nontransactional effects are not undone.
- This is not a `psql` interpreter. It expects standard-conforming strings
  (use `E'...'` for backslash escapes) and does not support `psql` meta-commands,
  `COPY FROM STDIN` data blocks, or unquoted `BEGIN ATOMIC ... END` bodies.

## Development

The tests use mocks and a disposable SQLite file. They do not require a
PostgreSQL server or network access.

```bash
poetry run python -m unittest discover -s tests -v
```

## License

Apache-2.0
