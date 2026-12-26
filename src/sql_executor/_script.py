"""Recognize statement separators in ordinary PostgreSQL scripts."""

import re
from collections.abc import Iterator

# PostgreSQL identifiers can contain a dollar sign after the first character,
# but dollar-quote tags cannot.
_IDENTIFIER = re.compile(r"[A-Za-z_\x80-\U0010ffff][A-Za-z_0-9$\x80-\U0010ffff]*")
_DOLLAR_QUOTE = re.compile(
    r"\$(?:[A-Za-z_\x80-\U0010ffff][A-Za-z_0-9\x80-\U0010ffff]*)?\$"
)
_LINE_END = re.compile(r"[\r\n]")
_BLOCK_EDGE = re.compile(r"/\*|\*/")
# String literals separated by a newline, optionally with line comments, form one
# literal that keeps the escape rules of its first segment.
_CONTINUATION = re.compile(
    r"(?:[ \t\f]++|--[^\r\n]*+)*+[\r\n](?:[ \t\r\n\f]++|--[^\r\n]*+[\r\n])*+(?=')"
)


class ScriptError(ValueError):
    """The script cannot be split into complete statements."""


def _quoted_end(script: str, start: int, *, escaped: bool = False) -> int:
    quote = script[start]
    pos = start + 1
    if not escaped:
        # Only the quote matters here, so let str.find skip long literals.
        while (end := script.find(quote, pos)) >= 0:
            if not script.startswith(quote, end + 1):
                return end + 1
            pos = end + 2
        pos = len(script)
    while pos < len(script):
        if script[pos] == "\\":
            pos += 2
        elif script[pos] == quote:
            if script.startswith(quote, pos + 1):
                pos += 2
            else:
                return pos + 1
        else:
            pos += 1
    if quote == "'":
        raise ScriptError("Unterminated string literal.")
    raise ScriptError("Unterminated quoted identifier.")


def _block_end(script: str, start: int) -> int:
    depth = 1
    for edge in _BLOCK_EDGE.finditer(script, start + 2):
        depth += 1 if edge[0] == "/*" else -1
        if not depth:
            return edge.end()
    raise ScriptError("Unterminated block comment.")


def split_statements(script: str) -> Iterator[str]:
    """Yield nonempty statements without translating their SQL."""
    if "\0" in script:
        # The PostgreSQL client library ends a query at the first NUL, which would
        # silently drop the rest of the statement.
        raise ScriptError("The script contains a NUL character.")
    script = script.removeprefix("\ufeff")
    start = pos = 0
    has_sql = False

    while pos < len(script):
        char = script[pos]
        if char in " \t\r\n\f\v":
            pos += 1
        elif script.startswith("--", pos):
            end = _LINE_END.search(script, pos + 2)
            pos = end.start() if end else len(script)
        elif script.startswith("/*", pos):
            pos = _block_end(script, pos)
        elif char == ";":
            if has_sql:
                yield script[start : pos + 1].strip(" \t\r\n\f\v")
            pos += 1
            start = pos
            has_sql = False
        else:
            has_sql = True
            if char in "'\"":
                pos = _quoted_end(script, pos)
            elif (tag := _DOLLAR_QUOTE.match(script, pos)) is not None:
                end = script.find(tag[0], tag.end())
                if end < 0:
                    raise ScriptError("Unterminated dollar-quoted string.")
                pos = end + len(tag[0])
            elif (identifier := _IDENTIFIER.match(script, pos)) is not None:
                pos = identifier.end()
                if identifier[0] in ("E", "e") and script.startswith("'", pos):
                    pos = _quoted_end(script, pos, escaped=True)
                    while (gap := _CONTINUATION.match(script, pos)) is not None:
                        pos = _quoted_end(script, gap.end(), escaped=True)
            else:
                pos += 1

    if has_sql:
        yield script[start:].strip(" \t\r\n\f\v")
