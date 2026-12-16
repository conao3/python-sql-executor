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
