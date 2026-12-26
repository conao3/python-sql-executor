import contextlib
import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import sqlalchemy as sa

from sql_executor import __main__ as cli


@contextlib.contextmanager
def invoke(args, *, stdin=""):
    if isinstance(stdin, str):
        stdin = io.StringIO(stdin)
    stdout, stderr = io.StringIO(), io.StringIO()
    with (
        patch.object(sys, "argv", ["sql-executor", *args]),
        patch.object(sys, "stdin", stdin),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
    ):
        yield stdout, stderr


class CLITests(unittest.TestCase):
    def setUp(self):
        self.engine = MagicMock()
        self.connection = self.engine.connect.return_value.__enter__.return_value
        self.result = self.connection.exec_driver_sql.return_value
        self.result.rowcount = 2
        create = patch.object(cli.sa, "create_engine", return_value=self.engine)
        self.create_engine = create.start()
        self.addCleanup(create.stop)

    def test_stdin_literal_execution_and_commit(self):
        with invoke(
            ["--url", "postgresql://user@localhost/demo", "--file", "-"],
            stdin="SELECT '12:34; 100%'; ; SELECT 7 % 4; -- trailing note",
        ) as (stdout, stderr):
            cli.main()

        database = self.create_engine.call_args.args[0]
        self.assertEqual(database.drivername, "postgresql+psycopg2")
        self.assertEqual(self.create_engine.call_args.kwargs, {"hide_parameters": True})
        self.assertEqual(
            self.connection.exec_driver_sql.call_args_list,
            [
                call(
                    "SELECT '12:34; 100%';", execution_options={"no_parameters": True}
                ),
                call("SELECT 7 % 4;", execution_options={"no_parameters": True}),
            ],
        )
        self.assertEqual(stdout.getvalue().count("Rows affected: 2"), 2)
        self.assertEqual(stderr.getvalue(), "")
        self.assertEqual(self.result.close.call_count, 2)
        self.connection.commit.assert_called_once_with()
        self.connection.rollback.assert_not_called()
        self.engine.dispose.assert_called_once_with()

    def test_preserves_explicit_driver(self):
        with invoke(
            ["--url", "postgresql+psycopg://user@localhost/demo"], stdin="SELECT 1"
        ):
            cli.main()
        self.assertEqual(
            self.create_engine.call_args.args[0].drivername, "postgresql+psycopg"
        )

    def test_file_takes_precedence_over_stdin_and_preserves_newlines(self):
        with tempfile.TemporaryDirectory() as directory:
            query = Path(directory) / "report query.sql"
            query.write_bytes("\ufeffSELECT 'café\r\ntext';".encode("utf-8"))
            with invoke(
                ["--url", "sqlite:///:memory:", "--file", str(query)],
                stdin="SELECT 2;",
            ):
                cli.main()

        self.connection.exec_driver_sql.assert_called_once_with(
            "SELECT 'café\r\ntext';", execution_options={"no_parameters": True}
        )

    def test_empty_input_never_creates_an_engine(self):
        with invoke(["--url", "postgresql://unused"], stdin="; /* comment */") as (
            stdout,
            stderr,
        ):
            cli.main()

        self.create_engine.assert_not_called()
        self.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", ""))

    def test_incomplete_script_never_creates_an_engine(self):
        with invoke(
            ["--url", "postgresql://unused"], stdin="SELECT 1; SELECT 'incomplete"
        ) as (_, stderr):
            with self.assertRaises(SystemExit) as result:
                cli.main()

        self.create_engine.assert_not_called()
        self.assertEqual(result.exception.code, 1)
        self.assertIn("Unterminated string literal", stderr.getvalue())

    def test_nul_character_never_creates_an_engine(self):
        with invoke(
            ["--url", "postgresql://unused"],
            stdin="SELECT 1; DELETE FROM items \0WHERE id = 1;",
        ) as (stdout, stderr):
            with self.assertRaises(SystemExit) as result:
                cli.main()

        self.create_engine.assert_not_called()
        self.assertEqual(result.exception.code, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(
            stderr.getvalue(), "sql-executor: The script contains a NUL character.\n"
        )

    def test_unreadable_or_undecodable_file_never_creates_an_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.sql"
            for message in ("Could not read", "Could not decode"):
                with self.subTest(message=message):
                    with invoke(
                        ["--url", "postgresql://unused", "--file", str(path)]
                    ) as (_, stderr):
                        with self.assertRaises(SystemExit) as result:
                            cli.main()
                    self.assertEqual(result.exception.code, 1)
                    self.assertIn(message, stderr.getvalue())
                    path.write_bytes(b"\xff")
        self.create_engine.assert_not_called()

    def test_undecodable_stdin_never_creates_an_engine(self):
        for args in ([], ["--file", "-"]):
            with self.subTest(args=args):
                stdin = io.TextIOWrapper(
                    io.BytesIO(b"SELECT '\xff';"),
                    encoding="utf-8",
                    errors="surrogateescape",
                )
                with invoke(["--url", "postgresql://unused", *args], stdin=stdin) as (
                    stdout,
                    stderr,
                ):
                    with self.assertRaises(SystemExit) as result:
                        cli.main()
                self.assertEqual(result.exception.code, 1)
                self.assertEqual(stdout.getvalue(), "")
                self.assertEqual(
                    stderr.getvalue(),
                    "sql-executor: Could not decode the SQL input.\n",
                )
        self.create_engine.assert_not_called()

    def test_stdin_keeps_its_configured_encoding(self):
        stdin = io.TextIOWrapper(io.BytesIO(b"SELECT '\xff';"), encoding="latin-1")
        with invoke(["--url", "postgresql://unused"], stdin=stdin):
            cli.main()
        self.connection.exec_driver_sql.assert_called_once_with(
            "SELECT '\xff';", execution_options={"no_parameters": True}
        )

    def test_failed_statement_stops_without_commit_and_redacts_driver_error(self):
        class DriverError(Exception):
            pgcode = "23505"

        self.connection.exec_driver_sql.side_effect = [
            self.result,
            sa.exc.DBAPIError("SELECT 2", {}, DriverError("driver detail")),
        ]
        with invoke(
            ["--url", "postgresql://unused"], stdin="SELECT 1; SELECT 2; SELECT 3;"
        ) as (stdout, stderr):
            with self.assertRaises(SystemExit) as result:
                cli.main()

        self.assertEqual(result.exception.code, 1)
        self.assertEqual(
            stderr.getvalue(), "sql-executor: Statement 2 failed (SQLSTATE 23505).\n"
        )
        self.assertNotIn("SELECT 3", stdout.getvalue())
        self.assertEqual(self.connection.exec_driver_sql.call_count, 2)
        self.connection.commit.assert_not_called()
        self.engine.connect.return_value.__exit__.assert_called_once()
        self.engine.dispose.assert_called_once()

    def test_connection_failure_disposes_engine(self):
        self.engine.connect.side_effect = sa.exc.OperationalError(
            None, None, OSError("driver detail")
        )
        with invoke(["--url", "postgresql://unused"], stdin="SELECT 1") as (_, stderr):
            with self.assertRaises(SystemExit) as result:
                cli.main()
        self.assertEqual(result.exception.code, 1)
        self.assertEqual(
            stderr.getvalue(), "sql-executor: Could not connect to the database.\n"
        )
        self.engine.dispose.assert_called_once_with()

    def test_invalid_url_does_not_echo_input(self):
        with invoke(["--url", "invalid-url-detail"], stdin="SELECT 1") as (_, stderr):
            with self.assertRaises(SystemExit) as result:
                cli.main()
        self.assertEqual(result.exception.code, 1)
        self.assertEqual(
            stderr.getvalue(),
            "sql-executor: Could not configure the database connection.\n",
        )
        self.create_engine.assert_not_called()

    def test_timing_rounds_without_impossible_seconds(self):
        with (
            patch.object(cli.time, "perf_counter", side_effect=[0.0, 59.999]),
            contextlib.redirect_stdout(io.StringIO()) as stdout,
            cli.timewatch(),
        ):
            pass
        self.assertEqual(stdout.getvalue(), "Time: 00:01:00.00\n")


class TransactionTests(unittest.TestCase):
    def test_commit_rollback_and_failed_script_with_disposable_sqlite_database(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.sqlite"
            url = f"sqlite:///{database}"
            with contextlib.closing(sqlite3.connect(database)) as conn:
                conn.execute("CREATE TABLE items (label TEXT UNIQUE)")
                conn.commit()

                with invoke(
                    ["--url", url], stdin="INSERT INTO items VALUES ('a; 50%');"
                ):
                    cli.main()

                with invoke(
                    ["--url", url, "--rollback"],
                    stdin="INSERT INTO items VALUES ('b');",
                ):
                    cli.main()

                with invoke(
                    ["--url", url],
                    stdin=(
                        "INSERT INTO items VALUES ('c'); "
                        "INSERT INTO items VALUES ('a; 50%');"
                    ),
                ) as (_, stderr):
                    with self.assertRaises(SystemExit) as result:
                        cli.main()

                self.assertEqual(result.exception.code, 1)
                self.assertIn("Statement 2 failed", stderr.getvalue())
                self.assertEqual(
                    conn.execute("SELECT label FROM items").fetchall(), [("a; 50%",)]
                )
