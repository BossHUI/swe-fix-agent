"""Core agent orchestration: localize -> sample patches -> test -> score -> iterate."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .indexer.ast_parser import ASTParser
from .indexer.call_graph import CallGraph
from .indexer.symbol_index import SymbolIndex
from .llm.client import LLMClient
from .planner.localizer import BugLocalizer, LocalizationResult
from .planner.patch_gen import CandidatePatch, PatchGenerator
from .runner.failure_parser import FailureDiagnosis, FailureParser
from .runner.test_runner import TestResult, TestRunner
from .safety.guard import LoopGuard
from .safety.impact import ImpactAnalyzer
from .utils.git_utils import GitUtils
from .utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class FixReport:
    success: bool
    best_patch: Optional[CandidatePatch] = None
    iterations: int = 0
    candidates_tested: int = 0
    localization: Optional[LocalizationResult] = None
    diagnosis: Optional[FailureDiagnosis] = None
    history: List[CandidatePatch] = field(default_factory=list)

    def summary(self) -> str:
        if self.success and self.best_patch:
            return (
                f"[green]Fixed[/green] in {self.iterations} iteration(s), "
                f"{self.candidates_tested} candidates, "
                f"pass ratio {self.best_patch.pass_ratio:.0%}."
            )
        return (
            f"[red]Unable to fix automatically[/red] after {self.iterations} iteration(s); "
            f"manual review required."
        )


class FixAgent:
    def __init__(self, repo_root: str | Path, config: Dict):
        self.repo_root = Path(repo_root).resolve()
        self.config = config

        # Build static understanding once
        parser = ASTParser(
            extensions=config["indexer"]["extensions"],
            ignore_dirs=config["indexer"]["ignore_dirs"],
        )
        extractions = parser.parse_repository(self.repo_root)
        self.index = SymbolIndex.build(self.repo_root, parser, extractions)
        self.call_graph = CallGraph(self.index)
        for ext in extractions:
            self.call_graph.add_extraction(ext)

        # LLM
        llm_cfg = config["llm"]
        self.llm = LLMClient(
            model=llm_cfg["model"],
            base_url=llm_cfg.get("base_url"),
            api_key=llm_cfg.get("api_key"),
            temperature=llm_cfg.get("temperature", 0.2),
            max_tokens=llm_cfg.get("max_tokens", 2048),
            small_model=llm_cfg.get("small_model"),
            request_timeout=llm_cfg.get("request_timeout", 120),
        )

        # Components
        self.localizer = BugLocalizer(
            self.index,
            self.call_graph,
            self.llm,
            caller_depth=config["indexer"]["caller_depth"],
            callee_depth=config["indexer"]["callee_depth"],
        )
        self.patch_gen = PatchGenerator(self.index, self.llm)
        self.failure_parser = FailureParser()
        self.impact = ImpactAnalyzer(self.index, self.call_graph)
        self.guard = LoopGuard(
            max_iterations=config["agent"]["max_iterations"],
            token_budget=config["agent"]["token_budget"],
            stuck_similarity=config["agent"]["stuck_similarity"],
        )
        runner_cfg = config["runner"]
        self.test_runner = TestRunner(
            self.repo_root,
            framework=runner_cfg.get("framework", "pytest"),
            use_docker=runner_cfg.get("use_docker", False),
            docker_image=runner_cfg.get("docker_image", "python:3.11-slim"),
            timeout=runner_cfg.get("timeout", 120),
            extra_args=runner_cfg.get("extra_args", "-x -q"),
        )
        self.git = GitUtils(self.repo_root)
        self._scoring = config["scoring"]

    # ---- Public API -------------------------------------------------

    def fix(
        self,
        issue_text: str,
        hint_files: Optional[List[str]] = None,
        hint_symbols: Optional[List[str]] = None,
        apply: bool = True,
    ) -> FixReport:
        localization = self.localizer.localize(issue_text, hint_files, hint_symbols)
        logger.info(
            f"Localized: {localization.notes} -> {', '.join(localization.relevant_files)}"
        )

        report = FixReport(localization=localization)
        diagnosis: Optional[FailureDiagnosis] = None
        best_overall: Optional[CandidatePatch] = None

        iteration = 1
        while True:
            guard_decision = self.guard.evaluate(
                iteration, self.llm, best_overall, report.history
            )
            if not guard_decision.should_continue:
                logger.warning(guard_decision.reason)
                break

            candidates = self.patch_gen.generate_candidates(
                issue_text,
                localization,
                num_candidates=self.config["agent"]["num_candidates"],
                diagnosis=diagnosis,
            )
            for cand in candidates:
                self._evaluate_candidate(cand)
                report.candidates_tested += 1
                report.history.append(cand)

            best = self._select_best(candidates)
            if best is None:
                break
            if best_overall is None or best.score > best_overall.score:
                best_overall = best

            if best.test_passed:
                report.success = True
                report.iterations = iteration
                break

            # Feed failure back into the next round
            diagnosis = self._diagnose(best)
            report.diagnosis = diagnosis
            logger.info(f"Iteration {iteration} best pass ratio {best.pass_ratio:.0%}; retrying.")
            iteration += 1

        report.best_patch = best_overall
        if not report.iterations:
            report.iterations = iteration - 1

        if apply and best_overall and report.success:
            self._apply_permanently(best_overall)
        else:
            self._restore()
        return report

    # ---- Candidate evaluation --------------------------------------

    def _evaluate_candidate(self, cand: CandidatePatch) -> None:
        self._restore()
        if not self._apply_patch(cand):
            cand.test_passed = False
            cand.pass_ratio = 0.0
            cand.score = 0.0
            return

        targets = self.impact.analyze(cand.diff, cand.changed_files).selected_tests
        result = self.test_runner.run(targets or None)
        cand.test_passed = result.passed
        cand.pass_ratio = result.pass_ratio
        cand.score = self._score(cand, result)
        self._restore()

    def _score(self, cand: CandidatePatch, result: TestResult) -> float:
        w = self._scoring
        # Similarity: larger diff -> lower score
        diff_lines = max(cand.diff.count("\n"), 1)
        sim_component = 1.0 / (1.0 + diff_lines / 40.0)
        # Scope: fewer changed files -> higher score
        scope_component = 1.0 / (1.0 + len(cand.changed_files))
        return (
            w["test_pass_weight"] * result.pass_ratio
            + w["similarity_weight"] * sim_component
            + w["scope_weight"] * scope_component
        )

    def _select_best(self, candidates: List[CandidatePatch]) -> Optional[CandidatePatch]:
        valid = [c for c in candidates if c.diff]
        if not valid:
            return None
        return max(valid, key=lambda c: c.score)

    def _diagnose(self, cand: CandidatePatch) -> FailureDiagnosis:
        # Re-run to capture the failing output for diagnosis
        self._restore()
        if self._apply_patch(cand):
            targets = self.impact.analyze(cand.diff, cand.changed_files).selected_tests
            result = self.test_runner.run(targets or None)
            failed = result.failed_tests[0] if result.failed_tests else ""
            self._restore()
            return self.failure_parser.parse(result.stdout, failed_test=failed)
        self._restore()
        return FailureDiagnosis(summary="Patch could not be applied")

    # ---- Workspace state -------------------------------------------

    def _apply_patch(self, cand: CandidatePatch) -> bool:
        if self.git.is_git_repo():
            return self.git.apply_patch(cand.diff)
        return self._manual_apply(cand.diff)

    def _manual_apply(self, diff_text: str) -> bool:
        """Apply a single-file unified diff by direct content replacement."""
        files = GitUtils.changed_files_from_patch(diff_text)
        # Parse hunks naively by reconstructing from diff; fallback: LLM gave full
        # content, but we only have diff here. Use git apply if possible, else skip.
        for file_path in files:
            target = self.repo_root / file_path
            if not target.exists():
                return False
        return False

    def _apply_permanently(self, cand: CandidatePatch) -> None:
        self._restore()
        if self.git.is_git_repo():
            self.git.apply_patch(cand.diff)
        logger.info("Best patch applied to working tree.")

    def _restore(self) -> None:
        if self.git.is_git_repo():
            self.git.reset_hard()
