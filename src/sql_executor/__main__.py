import argparse
import contextlib
import re
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

import sqlalchemy as sa

from ._script import ScriptError, split_statements


@contextlib.contextmanager
def timewatch():
    start = time.perf_counter()
    yield
    centiseconds = round((time.perf_counter() - start) * 100)
    minutes, centiseconds = divmod(centiseconds, 6000)
    hours, minutes = divmod(minutes, 60)
    seconds, fraction = divmod(centiseconds, 100)
    print(f"Time: {hours:02d}:{minutes:02d}:{seconds:02d}.{fraction:02d}")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Execute SQL statements from standard input or a file.",
    )
    parser.add_argument(
        "--url",
        help="database URL (e.g. postgresql://user@host/database)",
        required=True,
    )
    parser.add_argument(
        "--file",
        metavar="PATH",
        help="read a UTF-8 SQL file; omit or use '-' for standard input",
    )
    parser.add_argument(
        "--rollback",
        action="store_true",
        help="roll back the open transaction instead of committing after execution",
    )
    return parser.parse_args(argv)


def _fail(message: str) -> NoReturn:
    print(f"sql-executor: {message}", file=sys.stderr)
    raise SystemExit(1) from None


def _database_error(stage: str, error: Exception) -> NoReturn:
    original = getattr(error, "orig", None)
    code = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    detail = ""
    if isinstance(code, str) and re.fullmatch(r"[0-9A-Z]{5}", code):
        detail = f" (SQLSTATE {code})"
    # Driver errors can contain credentials or SQL text.
    _fail(f"{stage}{detail}.")


def _execute(url: str, statements: Sequence[str], *, rollback: bool) -> None:
    try:
        database = sa.engine.make_url(url)
        if database.drivername == "postgresql":
            # Use the driver shipped as a project dependency, even if SQLAlchemy
            # changes the dialect's default driver.
            database = database.set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(database, hide_parameters=True)
    except (sa.exc.SQLAlchemyError, ImportError, ValueError) as error:
        _database_error("Could not configure the database connection", error)

    stage = "Could not connect to the database"
    try:
        try:
            with engine.connect() as conn:
                for number, sql in enumerate(statements, start=1):
                    stage = f"Statement {number} failed"
                    with timewatch():
                        print(f"SQL: {sql.splitlines()[0]}")
                        # No SQLAlchemy bind parsing or DBAPI percent interpolation.
                        result = conn.exec_driver_sql(
                            sql, execution_options={"no_parameters": True}
                        )
                        with contextlib.closing(result):
                            print(f"Rows affected: {result.rowcount}")
                    print()

                if rollback:
                    stage = "Could not roll back the transaction"
                    conn.rollback()
                else:
                    stage = "Could not commit the transaction"
                    conn.commit()
                stage = "Could not close the database connection"
        finally:
            engine.dispose()
    except sa.exc.SQLAlchemyError as error:
        _database_error(stage, error)


def main() -> None:
    args = parse_args()
    try:
        if args.file in (None, "-"):
            script = sys.stdin.read()
            # A surrogateescape stdin turns undecodable bytes into lone surrogates
            # that no driver can encode, so reject them like a bad file.
            script.encode("utf-8")
        else:
            with Path(args.file).open(encoding="utf-8", newline="") as file:
                script = file.read()
        statements = list(split_statements(script))
    except UnicodeError:
        _fail("Could not decode the SQL input.")
    except OSError as error:
        _fail(f"Could not read the SQL input: {error.strerror or error}.")
    except ScriptError as error:
        _fail(str(error))

    if statements:
        _execute(args.url, statements, rollback=args.rollback)


if __name__ == "__main__":
    main()
