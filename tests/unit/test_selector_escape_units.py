"""Unit tests for utils/selector_escape.py.

Browser-free — pin the escaping contract the dynamic builder methods rely on.
"""
import allure
import pytest

from utils.selector_escape import css_string, xpath_literal


@allure.epic("Framework")
@allure.feature("Selector escaping (xpath_literal)")
class TestXPathLiteral:
    @pytest.mark.regression
    def test_plain_value_single_quoted(self):
        assert xpath_literal("SKU-001") == "'SKU-001'"

    @pytest.mark.regression
    def test_apostrophe_switches_to_double_quotes(self):
        # o'brien-style email local parts are valid — must not break the literal
        assert xpath_literal("o'brien@shopmock.io") == '"o\'brien@shopmock.io"'

    @pytest.mark.regression
    def test_double_quote_stays_single_quoted(self):
        assert xpath_literal('27" Monitor') == "'27\" Monitor'"

    @pytest.mark.regression
    def test_both_quote_kinds_use_concat(self):
        lit = xpath_literal("""o'brien "the boss".""")
        assert lit.startswith("concat(")
        # Exact canonical emission (a red result here means "the emission form
        # changed — verify it still evaluates", not necessarily a bug).
        assert lit == 'concat(\'o\', "\'", \'brien "the boss".\')'

    @pytest.mark.regression
    def test_empty_value(self):
        assert xpath_literal("") == "''"

    @pytest.mark.regression
    def test_only_apostrophes_use_double_quotes(self):
        # no double quote in the value -> a plain double-quoted literal suffices
        assert xpath_literal("''") == '"\'\'"'


@allure.epic("Framework")
@allure.feature("Selector escaping (css_string)")
class TestCssString:
    @pytest.mark.regression
    def test_plain_value_unchanged(self):
        assert css_string("SKU-001") == "SKU-001"

    @pytest.mark.regression
    def test_double_quote_escaped(self):
        assert css_string('27" Monitor') == '27\\" Monitor'

    @pytest.mark.regression
    def test_single_quote_escaped(self):
        assert css_string("o'brien") == "o\\'brien"

    @pytest.mark.regression
    def test_backslash_escaped_first(self):
        # escaping the backslash first must not double-escape the quote escape
        assert css_string('a\\b"c') == 'a\\\\b\\"c'
