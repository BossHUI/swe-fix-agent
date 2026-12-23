"""Integration test running pytest against the bundled sample repo."""
from __future__ import annotations

from pathlib import Path

from swe_fix_agent.runner.test_runner import TestRunner
from swe_fix_agent.safety.impact import ImpactAnalyzer
from swe_fix_agent.indexer.ast_parser import ASTParser
from swe_fix_agent.indexer.call_graph import CallGraph
from swe_fix_agent.indexer.symbol_index import SymbolIndex

SAMPLE_REPO = (
    Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "sample_repo"
)


def test_sample_repo_has_failing_growth_tests():
    runner = TestRunner(SAMPLE_REPO, extra_args="-q", timeout=60)
    result = runner.run()
    # The seeded bug means the suite is not fully green.
    assert result.total > 0
    assert result.passed is False
    assert any("growth_rate" in t for t in result.failed_tests)


def test_impact_analysis_selects_growth_tests():
    parser = ASTParser()
    extractions = parser.parse_repository(SAMPLE_REPO)
    index = SymbolIndex.build(SAMPLE_REPO, parser, extractions)
    graph = CallGraph(index)
    for ext in extractions:
        graph.add_extraction(ext)
    analyzer = ImpactAnalyzer(index, graph)
    report = analyzer.analyze("", changed_files=["src/calculator.py"])
    # Tests touching calculator code should be selected
    assert any("test_calculator" in t for t in report.selected_tests)
