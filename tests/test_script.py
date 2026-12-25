import unittest

from sql_executor._script import ScriptError, split_statements


class SplitStatementsTests(unittest.TestCase):
    def test_keeps_quoted_semicolons_and_doubled_quotes(self):
        sql = """SELECT 'a; b''c', "a; b""c"; SELECT 2"""
        self.assertEqual(
            list(split_statements(sql)),
            ["""SELECT 'a; b''c', "a; b""c";""", "SELECT 2"],
        )

    def test_keeps_escaped_strings(self):
        sql = r"SELECT E'line\n; it\'s ready', e'c:\\data;'; SELECT 2;"
        self.assertEqual(
            list(split_statements(sql)),
            [r"SELECT E'line\n; it\'s ready', e'c:\\data;';", "SELECT 2;"],
        )

    def test_escaped_strings_continue_across_newlines(self):
        for gap in ("\n", " \r\n\t", "\r", " -- it's; one\n  -- two; '\n "):
            with self.subTest(gap=gap):
                first = rf"SELECT E'a'{gap}'b\'; c'{gap}'d\'; e';"
                self.assertEqual(
                    list(split_statements(f"{first} SELECT 2;")),
                    [first, "SELECT 2;"],
                )

    def test_strings_without_an_escaped_continuation_keep_backslashes(self):
        for prefix in ("SELECT 'a'\n", "SELECT E'a' ", "SELECT E'a' /*\n*/ "):
            with self.subTest(prefix=prefix):
                first = rf"{prefix}'b\';"
                self.assertEqual(
                    list(split_statements(f"{first} SELECT 2;")),
                    [first, "SELECT 2;"],
                )

    def test_rejects_nul_characters_anywhere(self):
        for sql in (
            "DELETE FROM items \0WHERE id = 1;",
            "SELECT 'a\0b';",
            "SELECT 1; -- note\0",
        ):
            with self.subTest(sql=sql):
                with self.assertRaisesRegex(ScriptError, "NUL character"):
                    list(split_statements(sql))

    def test_keeps_tagged_and_untagged_dollar_strings(self):
        function = (
            "CREATE FUNCTION label() RETURNS text LANGUAGE sql "
            "AS $body$SELECT 'a;b';$body$;"
        )
        sql = f"SELECT $$one; two$$, $label$three; $other$ four$label$; {function}"
        self.assertEqual(
            list(split_statements(sql)),
            ["SELECT $$one; two$$, $label$three; $other$ four$label$;", function],
        )

    def test_dollars_inside_identifiers_are_not_opening_tags(self):
        self.assertEqual(
            list(split_statements("SELECT meter$tag$ FROM stats; SELECT $1;")),
            ["SELECT meter$tag$ FROM stats;", "SELECT $1;"],
        )

    def test_keeps_comments_in_statements(self):
        sql = (
            "\ufeff -- first; note\r/* nested /* inner; */ comment */ SELECT 1;"
            " ; SELECT /* inline; note */ 2 -- final; note"
        )
        self.assertEqual(
            list(split_statements(sql)),
            [
                "-- first; note\r/* nested /* inner; */ comment */ SELECT 1;",
                "SELECT /* inline; note */ 2 -- final; note",
            ],
        )

    def test_skips_empty_and_comment_only_statements(self):
        for sql in ("", " \t\n", "; ; -- trailing; note", "/* comment */; -- done"):
            with self.subTest(sql=sql):
                self.assertEqual(list(split_statements(sql)), [])

    def test_unterminated_lexical_constructs(self):
        for sql, message in (
            ("SELECT 'text", "string literal"),
            ('SELECT "column', "quoted identifier"),
            ("SELECT $tag$text$$", "dollar-quoted string"),
            ("/* nested /* inner */", "block comment"),
        ):
            with self.subTest(sql=sql):
                with self.assertRaisesRegex(ScriptError, message):
                    list(split_statements(sql))
