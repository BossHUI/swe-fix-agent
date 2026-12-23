"""Symbol index: global, qualified-name based registry of definitions."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .ast_parser import ASTParser, FileExtraction, RawSymbol


@dataclass
class Symbol:
    """A uniquely-addressable symbol in the repository."""

    qualname: str  # e.g. "module.Class.method" or "module.function"
    name: str
    kind: str
    file: str
    start_line: int
    end_line: int
    signature: str
    docstring: str
    parent: Optional[str] = None

    @property
    def location(self) -> str:
        return f"{self.file}:{self.start_line}"

    def snippet(self, repo_root: str | Path) -> str:
        path = Path(repo_root) / self.file
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except FileNotFoundError:
            return ""
        return "".join(lines[self.start_line - 1 : self.end_line])


@dataclass
class SymbolIndex:
    repo_root: str
    # qualname -> Symbol
    _by_qualname: Dict[str, Symbol] = field(default_factory=dict)
    # bare name -> list of qualnames (handles duplicates across modules)
    _by_name: Dict[str, List[str]] = field(default_factory=dict)
    # file -> ordered qualnames
    _by_file: Dict[str, List[str]] = field(default_factory=dict)

    def add_extraction(self, extraction: FileExtraction) -> None:
        module_hint = self._module_from_file(extraction.file)
        for raw in extraction.symbols:
            qualname = self._qualname(module_hint, raw)
            symbol = Symbol(
                qualname=qualname,
                name=raw.name,
                kind=raw.kind,
                file=extraction.file,
                start_line=raw.start_line,
                end_line=raw.end_line,
                signature=raw.signature,
                docstring=raw.docstring,
                parent=raw.parent,
            )
            self._by_qualname[qualname] = symbol
            self._by_name.setdefault(raw.name, []).append(qualname)
            self._by_file.setdefault(extraction.file, []).append(qualname)

    @staticmethod
    def _module_from_file(file_path: str) -> str:
        return Path(file_path).with_suffix("").as_posix().replace("/", ".")

    @staticmethod
    def _qualname(module_hint: str, raw: RawSymbol) -> str:
        if raw.parent:
            return f"{module_hint}.{raw.parent}.{raw.name}"
        return f"{module_hint}.{raw.name}"

    # ---- Lookup API -------------------------------------------------

    def get(self, qualname: str) -> Optional[Symbol]:
        return self._by_qualname.get(qualname)

    def find_by_name(self, name: str) -> List[Symbol]:
        return [self._by_qualname[q] for q in self._by_name.get(name, [])]

    def symbols_in_file(self, file_path: str) -> List[Symbol]:
        return [self._by_qualname[q] for q in self._by_file.get(file_path, [])]

    def all_symbols(self) -> List[Symbol]:
        return list(self._by_qualname.values())

    def resolve_best(self, name_or_qual: str, hint_file: Optional[str] = None) -> Optional[Symbol]:
        """Resolve a callee reference, preferring same-module definitions."""
        if name_or_qual in self._by_qualname:
            return self._by_qualname[name_or_qual]
        candidates = self.find_by_name(name_or_qual)
        if not candidates:
            return None
        if hint_file:
            same_file = [s for s in candidates if s.file == hint_file]
            if same_file:
                return same_file[0]
        return candidates[0]

    def __len__(self) -> int:
        return len(self._by_qualname)

    @classmethod
    def build(
        cls,
        repo_root: str | Path,
        parser: Optional[ASTParser] = None,
        extractions: Optional[List[FileExtraction]] = None,
    ) -> "SymbolIndex":
        parser = parser or ASTParser()
        extractions = extractions if extractions is not None else parser.parse_repository(repo_root)
        index = cls(repo_root=str(Path(repo_root).resolve()))
        for ext in extractions:
            index.add_extraction(ext)
        return index
