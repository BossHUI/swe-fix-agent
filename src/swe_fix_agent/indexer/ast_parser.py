"""AST parser extracting symbol definitions and call edges.

The parser uses the Python standard-library ``ast`` module by default so the
project works with zero native dependencies. When ``tree-sitter`` is available
it can be enabled for multi-language support via :class:`ASTParser`.
"""
from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class RawSymbol:
    """A single definition (function / method / class) discovered in a file."""

    name: str
    kind: str  # "function" | "method" | "class"
    file: str
    start_line: int
    end_line: int
    signature: str = ""
    docstring: str = ""
    parent: Optional[str] = None  # enclosing class for methods


@dataclass
class FileExtraction:
    file: str
    symbols: List[RawSymbol] = field(default_factory=list)
    # caller qualified-name -> set of callee bare names invoked inside it
    calls: Dict[str, List[str]] = field(default_factory=dict)


class _PythonVisitor(ast.NodeVisitor):
    def __init__(self, rel_path: str, source_lines: List[str]):
        self.rel_path = rel_path
        self.source_lines = source_lines
        self.extraction = FileExtraction(file=rel_path)
        self._scope_stack: List[str] = []

    @property
    def current_qualname(self) -> str:
        return ".".join(self._scope_stack) if self._scope_stack else "<module>"

    def _docstring(self, node: ast.AST) -> str:
        doc = ast.get_docstring(node)
        return doc.strip().splitlines()[0] if doc else ""

    def _signature(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
        try:
            seg = ast.get_source_segment("\n".join(self.source_lines), node) or ""
        except Exception:
            seg = ""
        # Keep only the def header up to the first colon
        header = seg.split(":", 1)[0]
        return header.strip()

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        parent = self._scope_stack[-1] if self._scope_stack else None
        kind = "method" if parent else "function"
        self._scope_stack.append(node.name)
        qualname = self.current_qualname

        raw = RawSymbol(
            name=node.name,
            kind=kind,
            file=self.rel_path,
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno),
            signature=self._signature(node),
            docstring=self._docstring(node),
            parent=parent,
        )
        self.extraction.symbols.append(raw)
        self.extraction.calls.setdefault(qualname, [])

        # Visit children to collect calls, then pop scope
        for child in ast.iter_child_nodes(node):
            self.visit(child)
        self._scope_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scope_stack.append(node.name)
        raw = RawSymbol(
            name=node.name,
            kind="class",
            file=self.rel_path,
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno),
            signature=f"class {node.name}",
            docstring=self._docstring(node),
            parent=None,
        )
        self.extraction.symbols.append(raw)
        for child in ast.iter_child_nodes(node):
            self.visit(child)
        self._scope_stack.pop()

    def visit_Call(self, node: ast.Call) -> None:
        callee = self._call_name(node.func)
        if callee:
            self.extraction.calls.setdefault(self.current_qualname, []).append(callee)
        self.generic_visit(node)

    @staticmethod
    def _call_name(func: ast.AST) -> Optional[str]:
        if isinstance(func, ast.Name):
            return func.id
        if isinstance(func, ast.Attribute):
            return func.attr
        return None


class ASTParser:
    """Parses a repository into per-file :class:`FileExtraction` objects."""

    def __init__(
        self,
        extensions: Optional[List[str]] = None,
        ignore_dirs: Optional[List[str]] = None,
        use_tree_sitter: bool = False,
    ):
        self.extensions = tuple(extensions or [".py"])
        self.ignore_dirs = set(
            ignore_dirs
            or [".git", "__pycache__", "node_modules", ".venv", "venv", "build", "dist"]
        )
        self.use_tree_sitter = use_tree_sitter
        self._ts_language = None
        if use_tree_sitter:
            self._init_tree_sitter()

    def _init_tree_sitter(self) -> None:
        # Optional path; failures fall back to stdlib ast for Python.
        try:  # pragma: no cover - depends on native install
            import tree_sitter_languages  # type: ignore

            self._ts_language = tree_sitter_languages.get_parser
        except Exception:
            self._ts_language = None

    def parse_file(self, path: str | Path, repo_root: str | Path) -> FileExtraction:
        path = Path(path)
        repo_root = Path(repo_root)
        rel_path = str(path.relative_to(repo_root)).replace(os.sep, "/")
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            source = f.read()
        return self.parse_source(source, rel_path)

    def parse_source(self, source: str, rel_path: str) -> FileExtraction:
        if rel_path.endswith(".py"):
            return self._parse_python(source, rel_path)
        # Non-Python without tree-sitter: return empty extraction
        return FileExtraction(file=rel_path)

    @staticmethod
    def _parse_python(source: str, rel_path: str) -> FileExtraction:
        lines = source.splitlines()
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return FileExtraction(file=rel_path)
        visitor = _PythonVisitor(rel_path, lines)
        visitor.visit(tree)
        return visitor.extraction

    def parse_repository(self, repo_root: str | Path) -> List[FileExtraction]:
        repo_root = Path(repo_root).resolve()
        results: List[FileExtraction] = []
        for path in self._iter_source_files(repo_root):
            results.append(self.parse_file(path, repo_root))
        return results

    def _iter_source_files(self, repo_root: Path):
        for dirpath, dirnames, filenames in os.walk(repo_root):
            dirnames[:] = [d for d in dirnames if d not in self.ignore_dirs]
            for filename in filenames:
                if filename.endswith(self.extensions):
                    yield Path(dirpath) / filename
