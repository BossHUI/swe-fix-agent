"""Tests for the call graph and its neighbor queries."""
from __future__ import annotations

import textwrap

from swe_fix_agent.indexer.ast_parser import ASTParser
from swe_fix_agent.indexer.call_graph import CallGraph
from swe_fix_agent.indexer.symbol_index import SymbolIndex


CODE = textwrap.dedent(
    '''
    def helper(x):
        return x + 1

    def worker(n):
        return helper(n)

    def boss(m):
        return worker(m)
    '''
).strip()


def _build_graph():
    parser = ASTParser()
    extraction = parser.parse_source(CODE, "mod.py")
    index = SymbolIndex(repo_root=".")
    index.add_extraction(extraction)
    graph = CallGraph(index)
    graph.add_extraction(extraction)
    return index, graph


def test_call_edges_resolved():
    _, graph = _build_graph()
    assert "mod.helper" in graph.callees("mod.worker")
    assert "mod.worker" in graph.callees("mod.boss")


def test_callers_upstream():
    _, graph = _build_graph()
    callers_of_helper = graph.callers("mod.helper")
    assert "mod.worker" in callers_of_helper


def test_transitive_upstream():
    _, graph = _build_graph()
    upstream = graph.upstream("mod.helper", depth=2)
    assert "mod.worker" in upstream
    assert "mod.boss" in upstream


def test_neighborhood_includes_seed():
    _, graph = _build_graph()
    hood = graph.neighborhood("mod.worker", caller_depth=1, callee_depth=1)
    assert "mod.worker" in hood
    assert "mod.boss" in hood
    assert "mod.helper" in hood
