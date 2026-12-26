# Stage 1 audit

Full review covers all three package files and both test files listed in
`audit.json`. Ten fresh processes each pass 22 tests. Median wall time is
0.515 s including imports. No observed flakes. See `baseline.json` for samples.

## B1. Invalid stdin reaches the driver

In `src/sql_executor/__main__.py:105-120`, UTF-8 stdin with surrogateescape
converts byte 0xff to U+DCFF. Reading succeeds, so the UnicodeError handler
never runs. The CLI prints the statement and reaches line 83, where SQLite
raises UnicodeEncodeError. Exit status is 1 with a traceback.

```bash
printf "SELECT '\\377';" | PYTHONPATH=src /tmp/t26980/bin/python -m sql_executor --url sqlite:///:memory:
```

Independent check for Stage 2: supply the same bytes through stdin and a
UTF-8 file. Require a single decode diagnostic, exit 1, empty stdout and
zero engine creations in both cases. Use a byte-backed stdin stream because
the StringIO fixture bypasses decoding.

## Purge review

- Each of the 12 CLI/transaction and 10 splitter tests checks observable
  output, exceptions, calls or persisted data. The empty timing body checks
  rounding at the minute boundary. No unfalsifiable tests.
- The invocation helper isolates process streams. Error helpers enforce
  redaction and exit behavior. No redundant wrappers or dead legacy paths.
- Comments explain driver, lexical or input constraints. None merely
  restate code. End-of-input and delimiter yields handle distinct boundaries.
  No actionable duplicated logic.
- No sleeps or victim child processes. No deletion candidates.
