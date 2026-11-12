"""LLM adapter: one `complete(prompt)` interface, an OpenAI-compatible client, a budget guard, and a fake.

Every call goes through `BudgetedLLM`, which refuses a call before it is made when the run's
remaining budget cannot cover its estimated cost. Prompts carry their data on one line that starts
with `INPUT_JSON: `; the fake reads that line to answer deterministically in tests and dev runs.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import httpx


class LLMError(Exception):
    pass


class BudgetExceeded(LLMError):
    pass


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: int


class LLM(Protocol):
    model: str
    price_in_per_mtok: float
    price_out_per_mtok: float

    def complete(self, prompt: str, max_output_tokens: int = 400) -> LLMResult: ...


def cost_usd(
    prompt_tokens: int, completion_tokens: int, price_in: float, price_out: float
) -> float:
    return (prompt_tokens * price_in + completion_tokens * price_out) / 1_000_000


def estimate_tokens(text: str) -> int:
    """Conservative: about one token per two characters, so the guard overestimates."""
    return max(1, len(text) // 2)


class OpenAICompatibleLLM:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        price_in_per_mtok: float,
        price_out_per_mtok: float,
        client: httpx.Client | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model
        self.price_in_per_mtok = price_in_per_mtok
        self.price_out_per_mtok = price_out_per_mtok
        self._client = client or httpx.Client(timeout=60)

    def complete(self, prompt: str, max_output_tokens: int = 400) -> LLMResult:
        started = time.monotonic()
        try:
            response = self._client.post(
                f"{self._base}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0,
                    "max_tokens": max_output_tokens,
                },
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"transport error: {type(exc).__name__}") from exc
        if response.status_code >= 400:
            raise LLMError(f"HTTP {response.status_code} from LLM gateway")
        data = response.json()
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("unexpected LLM response shape") from exc
        usage = data.get("usage") or {}
        p_in = int(usage.get("prompt_tokens", estimate_tokens(prompt)))
        p_out = int(usage.get("completion_tokens", estimate_tokens(text)))
        return LLMResult(
            text=text,
            model=self.model,
            prompt_tokens=p_in,
            completion_tokens=p_out,
            cost_usd=cost_usd(p_in, p_out, self.price_in_per_mtok, self.price_out_per_mtok),
            latency_ms=int((time.monotonic() - started) * 1000),
        )


_INPUT_LINE = re.compile(r"^INPUT_JSON: (.*)$", re.MULTILINE)


def _default_fake_responder(prompt: str) -> str:
    match = _INPUT_LINE.search(prompt)
    if not match:
        return ""
    data = json.loads(match.group(1))
    if data["task"] == "judge":
        text = f"{data['title']} {data['text']}"
        matched = [t for t in data["terms"] if t and t in text.lower()]
        relevant = bool(matched)
        score = round(len(matched) / max(1, len(data["terms"])), 3)
        why = (
            "کلیدواژه‌های علاقهٔ شما در این مورد آمده: " + "، ".join(matched)
            if relevant
            else "با علاقهٔ شما هم‌پوشانی ندارد."
        )
        return json.dumps({"relevant": relevant, "score": score, "why_fa": why}, ensure_ascii=False)
    if data["task"] == "summarize":
        head = re.split(r"(?<=[.!?؟])\s+", data["text"].strip())[:2]
        return "[خلاصهٔ آزمایشی بدون مدل] " + " ".join(head)[:400]
    return ""


class FakeLLM:
    """Deterministic stand-in: no network, no cost unless prices are set. Counts its calls."""

    def __init__(
        self,
        price_in_per_mtok: float = 0.0,
        price_out_per_mtok: float = 0.0,
        responder: Callable[[str], str] = _default_fake_responder,
    ) -> None:
        self.model = "fake-extractive"
        self.price_in_per_mtok = price_in_per_mtok
        self.price_out_per_mtok = price_out_per_mtok
        self._responder = responder
        self.calls = 0

    def complete(self, prompt: str, max_output_tokens: int = 400) -> LLMResult:
        self.calls += 1
        text = self._responder(prompt)
        p_in, p_out = estimate_tokens(prompt), estimate_tokens(text)
        return LLMResult(
            text=text,
            model=self.model,
            prompt_tokens=p_in,
            completion_tokens=p_out,
            cost_usd=cost_usd(p_in, p_out, self.price_in_per_mtok, self.price_out_per_mtok),
            latency_ms=0,
        )


class Budget:
    """Spend cap for one run. `ensure` must pass before a call is made."""

    def __init__(self, cap_usd: float) -> None:
        self.cap_usd = cap_usd
        self.spent_usd = 0.0

    def ensure(self, estimated_usd: float) -> None:
        if self.spent_usd + estimated_usd > self.cap_usd:
            raise BudgetExceeded(
                f"run budget {self.cap_usd:.4f} USD would be exceeded "
                f"(spent {self.spent_usd:.4f}, next call estimated {estimated_usd:.4f})"
            )

    def add(self, cost: float) -> None:
        self.spent_usd += cost


class BudgetedLLM:
    def __init__(self, inner: LLM, budget: Budget) -> None:
        self._inner = inner
        self.budget = budget
        self.model = inner.model
        self.calls = 0

    def complete(self, prompt: str, max_output_tokens: int = 400) -> LLMResult:
        est = cost_usd(
            estimate_tokens(prompt),
            max_output_tokens,
            self._inner.price_in_per_mtok,
            self._inner.price_out_per_mtok,
        )
        self.budget.ensure(est)  # refuse before any call that could exceed the cap
        self.calls += 1
        result = self._inner.complete(prompt, max_output_tokens)
        self.budget.add(result.cost_usd)
        return result
