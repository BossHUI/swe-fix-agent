"""Tests for AST parsing and the symbol index."""
from __future__ import annotations

import textwrap

from swe_fix_agent.indexer.ast_parser import ASTParser
from swe_fix_agent.indexer.symbol_index import SymbolIndex


SAMPLE = textwrap.dedent(
    '''
    """Module docstring."""

    def add(a, b):
        """Add two numbers."""
        return a + b

    class Calculator:
        """Holds calculations."""

        def double(self, x):
            return multiply(x, 2)
    '''
).strip()


def test_parse_python_extracts_functions_and_class():
    parser = ASTParser()
    extraction = parser.parse_source(SAMPLE, "sample.py")
    kinds = {s.kind for s in extraction.symbols}
    assert "function" in kinds
    assert "class" in kinds
    assert "method" in kinds


def test_docstrings_captured():
    parser = ASTParser()
    extraction = parser.parse_source(SAMPLE, "sample.py")
    docs = {s.name: s.docstring for s in extraction.symbols}
    assert docs["add"] == "Add two numbers."
    assert docs["Calculator"] == "Holds calculations."


def test_symbol_index_qualnames():
    parser = ASTParser()
    extraction = parser.parse_source(SAMPLE, "sample.py")
    index = SymbolIndex(repo_root=".")
    index.add_extraction(extraction)

    assert index.get("sample.add") is not None
    assert index.get("sample.Calculator.double") is not None


def test_find_by_name_resolves_duplicates():
    parser = ASTParser()
    index = SymbolIndex(repo_root=".")
    index.add_extraction(parser.parse_source("def f():\n    return 1\n", "a.py"))
    index.add_extraction(parser.parse_source("def f():\n    return 2\n", "b.py"))
    matches = index.find_by_name("f")
    assert len(matches) == 2
    assert index.resolve_best("f", hint_file="b.py").file == "b.py"


def test_syntax_error_returns_empty_extraction():
    parser = ASTParser()
    extraction = parser.parse_source("def broken(:\n", "bad.py")
    assert extraction.symbols == []
