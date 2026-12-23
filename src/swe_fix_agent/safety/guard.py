"""Loop guards: iteration caps, stuck-loop detection, and token circuit breakers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from ..llm.client import LLMClient
from ..planner.patch_gen import CandidatePatch
from ..utils.git_utils import GitUtils


@dataclass
class GuardDecision:
    should_continue: bool
    reason: str


class LoopGuard:
    def __init__(
        self,
        max_iterations: int = 4,
        token_budget: int = 60000,
        stuck_similarity: float = 0.8,
    ):
        self.max_iterations = max_iterations
        self.token_budget = token_budget
        self.stuck_similarity = stuck_similarity

    def check_iteration_cap(self, iteration: int) -> Optional[GuardDecision]:
        if iteration >= self.max_iterations:
            return GuardDecision(
                should_continue=False,
                reason=f"Reached max iterations ({self.max_iterations}); falling back to best patch.",
            )
        return None

    def check_token_budget(self, llm: LLMClient) -> Optional[GuardDecision]:
        if llm.usage.total_tokens >= self.token_budget:
            return GuardDecision(
                should_continue=False,
                reason=f"Token budget exhausted ({llm.usage.total_tokens}/{self.token_budget}).",
            )
        return None

    def check_stuck(
        self, current: CandidatePatch, history: List[CandidatePatch]
    ) -> Optional[GuardDecision]:
        for prior in history:
            sim = GitUtils.similarity(current.diff, prior.diff)
            if sim >= self.stuck_similarity:
                return GuardDecision(
                    should_continue=False,
                    reason=f"Patch {current.patch_id} resembles prior patch "
                    f"({sim:.0%}); loop appears stuck.",
                )
        return None

    def evaluate(
        self,
        iteration: int,
        llm: LLMClient,
        current: Optional[CandidatePatch],
        history: List[CandidatePatch],
    ) -> GuardDecision:
        cap = self.check_iteration_cap(iteration)
        if cap:
            return cap
        budget = self.check_token_budget(llm)
        if budget:
            return budget
        if current:
            stuck = self.check_stuck(current, history)
            if stuck:
                return stuck
        return GuardDecision(should_continue=True, reason="ok")
