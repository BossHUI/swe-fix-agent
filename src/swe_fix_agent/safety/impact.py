"""Impact analysis: predict blast radius and select regression tests."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from ..indexer.call_graph import CallGraph
from ..indexer.symbol_index import SymbolIndex
from ..utils.git_utils import GitUtils


@dataclass
class ImpactReport:
    changed_functions: List[str] = field(default_factory=list)
    affected_qualnames: Set[str] = field(default_factory=set)
    affected_files: List[str] = field(default_factory=list)
    selected_tests: List[str] = field(default_factory=list)
    notes: str = ""


class ImpactAnalyzer:
    def __init__(self, index: SymbolIndex, call_graph: CallGraph):
        self.index = index
        self.call_graph = call_graph
        self._test_index = self._build_test_index()

    def _build_test_index(self) -> Dict[str, List[str]]:
        """Map source qualname -> test node qualnames that exercise it."""
        mapping: Dict[str, List[str]] = {}
        for symbol in self.index.all_symbols():
            if not self._is_test_file(symbol.file):
                continue
            # A test reaches everything downstream of it in the call graph
            for callee in self.call_graph.downstream(symbol.qualname, depth=3):
                mapping.setdefault(callee, []).append(symbol.qualname)
        return mapping

    @staticmethod
    def _is_test_file(file_path: str) -> bool:
        name = Path(file_path).name
        return name.startswith("test_") or "/tests/" in file_path.replace("\\", "/")

    def analyze(
        self,
        patch_diff: str,
        changed_files: Optional[List[str]] = None,
    ) -> ImpactReport:
        changed_files = changed_files or GitUtils.changed_files_from_patch(patch_diff)
        changed_funcs = self._functions_in_files(changed_files)

        affected: Set[str] = set(changed_funcs)
        for qualname in changed_funcs:
            affected |= self.call_graph.upstream(qualname, depth=3)

        selected_tests = self._select_tests(affected, changed_files)
        affected_files = sorted(
            {self.index.get(q).file for q in affected if self.index.get(q)}
        )
        return ImpactReport(
            changed_functions=changed_funcs,
            affected_qualnames=affected,
            affected_files=affected_files,
            selected_tests=selected_tests,
            notes=f"{len(affected)} potentially affected symbols",
        )

    def _functions_in_files(self, files: List[str]) -> List[str]:
        funcs: List[str] = []
        for file_path in files:
            for sym in self.index.symbols_in_file(file_path):
                if sym.kind in ("function", "method"):
                    funcs.append(sym.qualname)
        return funcs

    def _select_tests(self, affected: Set[str], changed_files: List[str]) -> List[str]:
        test_nodes: Set[str] = set()
        for qualname in affected:
            for test_node in self._test_index.get(qualname, []):
                test_nodes.add(test_node)

        # Map test qualnames back to pytest target strings (file::node)
        targets: List[str] = []
        for test_node in sorted(test_nodes):
            sym = self.index.get(test_node)
            if sym:
                short = test_node.split(".")[-1]
                targets.append(f"{sym.file}::{short}")

        # Always include tests that live next to changed files
        for file_path in changed_files:
            if self._is_test_file(file_path):
                targets.append(file_path)
        return sorted(set(targets))
