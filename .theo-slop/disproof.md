# Independent review of 0f277711d38c2038dda36df4b7d2804756211421

Two survived, one disproved, zero vetoed. B1 is the only audit.json
finding. P1 and CI1 identify the two separate performance leads.
All 22 tests passed on CPython 3.12.14 with the baseline dependency versions.

## B1 survived - invalid stdin reaches SQLite

I ran main in fresh processes with a counting wrapper around the real
SQLAlchemy create_engine and sqlite:///:memory:. Each input contained
SELECT followed by a single-quoted raw byte 0xff and a semicolon.

| Input | Engines | Exit | Observation |
| --- | ---: | ---: | --- |
| UTF-8 surrogateescape stdin, implicit or --file - | 1 each | 1 | SQL printed, uncaught UnicodeEncodeError |
| Same bytes via --file PATH | 0 | 1 | Empty stdout, one decode diagnostic |
| Strict UTF-8 stdin | 0 | 1 | Empty stdout, one decode diagnostic |
| Strict Latin-1 stdin | 1 | 0 | Successful execution |

In __main__.py:105-120, read succeeds with U+DCFF and the splitter
accepts it. The encoding failure at exec_driver_sql (line 83) is outside
the input handler and escapes the SQLAlchemyError handler. The StringIO
fixture in tests/test_main.py bypasses byte decoding. Its bad-file test
covers only the path case. Require the existing decode diagnostic, exit 1,
empty stdout and zero engine calls for escaped undecodable bytes in both
stdin forms. Preserve valid configured stdin encodings and text streams.

## P1 survived - long ordinary literals with sparse quotes

I substituted the 10wh.md find loop in memory for _script._quoted_end.
The next matching quote either closes the token or starts a doubled pair.
Keep both ScriptError messages and the original escaped scanner for E/e
strings and their newline continuations. split_statements is the only
production caller. All 22 tests passed with the substitution, including
the quoted identifier, continuation and unterminated cases in test_script.py.
I compared yielded statements and exception types and messages for SELECT
with a single quote, double quote or E-prefixed single quote followed by
every length 0 through 5 suffix over both quotes, semicolon, backslash,
U+00E9 and LF. All 27,993 results matched.

I repeated the two-statement workload in 10wh.md with one warm-up per
variant and 12 alternating AB/BA pairs per input. perf_counter_ns covered
list materialization and equality checks against both expected statements.
Ratios are original time divided by candidate time.

| Literal body | Splits per timing | Median ratio |
| --- | ---: | ---: |
| 1 MiB from 10wh.md | 1 | 210.987x |
| One letter | 10000 | 0.995x |
| 1000 doubled quote pairs | 50 | 0.816x |

The lowest long-case ratio was 176.198x. The dense case regressed.
Only the long sparse case clears 1.5x. No CLI or database speedup is implied.

## CI1 disproved as a verified CI improvement

The three cold/warm ratios from ci-wins.md are about 2.81x, 1.29x and
1.61x. The local saving is plausible. The single Python 3.14 CI job
also installs Poetry and runs tests. The Python 3.12 measurements omit
those steps, cache misses and hosted restore/save costs. They establish
neither deterministic test savings nor a verified 1.5x job improvement.
Leave CI and its matching actions.lock unchanged.

## Compatibility and veto review

The package initializer is empty. Preserve the Poetry and module entry
points, main, parse_args, timewatch, ScriptError, split_statements and
all existing signatures, flags, transaction behavior and valid output.
The README and tests rely on unchanged SQL text and statement boundaries.
No symbol removal is justified. Neither test module contains sleeps or
timeout/cancellation victims. No victim-sleep veto applies.
