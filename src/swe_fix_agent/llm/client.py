"""OpenAI-compatible chat client with usage tracking and JSON mode."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    calls: int = 0

    def add(self, prompt: int, completion: int) -> None:
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        self.total_tokens += prompt + completion
        self.calls += 1


class LLMClient:
    """Thin wrapper around the OpenAI SDK pointing at any compatible endpoint."""

    def __init__(
        self,
        model: str = "gpt-4o",
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        small_model: Optional[str] = None,
        request_timeout: int = 120,
    ):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.small_model = small_model
        self.usage = Usage()
        self._client = None
        try:
            from openai import OpenAI

            self._client = OpenAI(
                base_url=base_url or None,
                api_key=api_key or "not-set",
                timeout=request_timeout,
            )
        except Exception as exc:  # pragma: no cover
            logger.warning(f"OpenAI client unavailable: {exc}")

    @property
    def available(self) -> bool:
        return self._client is not None

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        json_mode: bool = False,
        retries: int = 2,
    ) -> str:
        if not self.available:
            raise RuntimeError("LLM client is not available (install openai / set API key)")

        kwargs: Dict[str, Any] = dict(
            model=model or self.model,
            messages=messages,
            temperature=self.temperature if temperature is None else temperature,
            max_tokens=max_tokens or self.max_tokens,
        )
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        last_exc: Optional[Exception] = None
        for attempt in range(retries + 1):
            try:
                resp = self._client.chat.completions.create(**kwargs)
                usage = getattr(resp, "usage", None)
                if usage:
                    self.usage.add(
                        getattr(usage, "prompt_tokens", 0),
                        getattr(usage, "completion_tokens", 0),
                    )
                return resp.choices[0].message.content or ""
            except Exception as exc:  # pragma: no cover - network dependent
                last_exc = exc
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"LLM chat failed after retries: {last_exc}")

    def chat_small(self, messages: List[Dict[str, str]], **kwargs: Any) -> str:
        """Use the cheaper small model when configured, else the main one."""
        return self.chat(messages, model=self.small_model or self.model, **kwargs)

    def chat_json(self, messages: List[Dict[str, str]], **kwargs: Any) -> Dict[str, Any]:
        raw = self.chat(messages, json_mode=True, **kwargs)
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # Fallback: extract the first JSON object present
            start, end = raw.find("{"), raw.rfind("}")
            if start != -1 and end != -1:
                return json.loads(raw[start : end + 1])
            raise
