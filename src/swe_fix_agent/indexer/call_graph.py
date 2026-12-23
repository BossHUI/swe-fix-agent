"""Call graph built on NetworkX, mapping caller qualnames to resolved callees."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

import networkx as nx

from .ast_parser import ASTParser, FileExtraction
from .symbol_index import SymbolIndex


class CallGraph:
    """Directed graph: edge caller -> callee (both qualnames)."""

    def __init__(self, index: SymbolIndex):
        self.index = index
        self.graph = nx.DiGraph()
        # Ensure every known symbol is a node, even with no edges
        for symbol in index.all_symbols():
            self.graph.add_node(symbol.qualname)
        # Local per-file call edges collected before cross-module resolution
        self._unresolved: Dict[str, List[str]] = {}

    def add_extraction(self, extraction: FileExtraction) -> None:
        module_hint = SymbolIndex._module_from_file(extraction.file)
        for local_qual, callees in extraction.calls.items():
            caller_qual = self._to_global_qualname(module_hint, local_qual)
            if not self.index.get(caller_qual):
                continue
            for callee_name in callees:
                resolved = self.index.resolve_best(callee_name, hint_file=extraction.file)
                if resolved and resolved.qualname != caller_qual:
                    self.graph.add_edge(caller_qual, resolved.qualname)

    @staticmethod
    def _to_global_qualname(module_hint: str, local_qual: str) -> str:
        if local_qual == "<module>":
            return module_hint
        return f"{module_hint}.{local_qual}"

    # ---- Queries ----------------------------------------------------

    def callers(self, qualname: str) -> List[str]:
        """Upstream: who calls this symbol."""
        if qualname not in self.graph:
            return []
        return list(self.graph.predecessors(qualname))

    def callees(self, qualname: str) -> List[str]:
        """Downstream: symbols this one calls."""
        if qualname not in self.graph:
            return []
        return list(self.graph.successors(qualname))

    def upstream(self, qualname: str, depth: int = 2) -> Set[str]:
        """All transitive callers within ``depth`` hops (excludes self)."""
        visited: Set[str] = set()
        frontier = {qualname}
        for _ in range(depth):
            nxt: Set[str] = set()
            for node in frontier:
                nxt.update(self.callers(node))
            nxt -= visited
            nxt.discard(qualname)
            visited |= nxt
            frontier = nxt
        return visited

    def downstream(self, qualname: str, depth: int = 1) -> Set[str]:
        visited: Set[str] = set()
        frontier = {qualname}
        for _ in range(depth):
            nxt: Set[str] = set()
            for node in frontier:
                nxt.update(self.callees(node))
            nxt -= visited
            nxt.discard(qualname)
            visited |= nxt
            frontier = nxt
        return visited

    def neighborhood(self, qualname: str, caller_depth: int = 2, callee_depth: int = 1) -> Set[str]:
        nodes: Set[str] = {qualname}
        nodes |= self.upstream(qualname, caller_depth)
        nodes |= self.downstream(qualname, callee_depth)
        return nodes

    def edge_count(self) -> int:
        return self.graph.number_of_edges()

    @classmethod
    def build(
        cls,
        repo_root: str | Path,
        index: Optional[SymbolIndex] = None,
        parser: Optional[ASTParser] = None,
    ) -> "CallGraph":
        parser = parser or ASTParser()
        extractions = parser.parse_repository(repo_root)
        index = index or SymbolIndex.build(repo_root, parser, extractions)
        graph = cls(index)
        for ext in extractions:
            graph.add_extraction(ext)
        return graph
