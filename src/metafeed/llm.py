"""LLM adapter: one `complete(prompt)` interface, an OpenAI-compatible client, a budget guard, and a fake.

Every call goes through `BudgetedLLM`, which refuses a call before it is made when the run's
remaining budget cannot cover its estimated cost, retries transient failures (each attempt passes
the guard again), and reports every attempt (model, tokens, cost, latency) to a recorder.
Prompts carry their data on one line that starts with `INPUT_JSON: `; the fake reads that line to
answer deterministically in tests and dev runs.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx


class LLMError(Exception):
    pass


class TransientLLMError(LLMError):
    """Timeouts, transport errors, HTTP 429 and 5xx: worth one more attempt."""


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
    cost_source: str = "computed"  # "gateway" when the gateway reported the cost itself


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
    """Upper bound: UTF-8 bytes. A byte-level tokenizer never makes more tokens than bytes."""
    return max(1, len(text.encode("utf-8")))


class OpenAICompatibleLLM:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        price_in_per_mtok: float,
        price_out_per_mtok: float,
        client: httpx.Client | None = None,
        reasoning_effort: str | None = None,
        timeout_s: float = 60,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model
        self.price_in_per_mtok = price_in_per_mtok
        self.price_out_per_mtok = price_out_per_mtok
        self._reasoning_effort = reasoning_effort
        self._client = client or httpx.Client(timeout=timeout_s)

    def __repr__(self) -> str:  # never show the key
        return f"OpenAICompatibleLLM(model={self.model!r})"

    def complete(self, prompt: str, max_output_tokens: int = 400) -> LLMResult:
        started = time.monotonic()
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": max_output_tokens,
        }
        if self._reasoning_effort:
            body["reasoning_effort"] = self._reasoning_effort
        try:
            response = self._client.post(
                f"{self._base}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=body,
            )
        except httpx.HTTPError as exc:
            raise TransientLLMError(f"transport error: {type(exc).__name__}") from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise TransientLLMError(f"HTTP {response.status_code} from LLM gateway")
        if response.status_code >= 400:
            raise LLMError(f"HTTP {response.status_code} from LLM gateway")
        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("unexpected LLM response shape") from exc
        usage = data.get("usage") or {}
        p_in = int(usage.get("prompt_tokens") or estimate_tokens(prompt))
        p_out = int(usage.get("completion_tokens") or estimate_tokens(text))
        reported = usage.get("cost")
        if isinstance(reported, int | float) and reported >= 0:
            cost, source = float(reported), "gateway"
        else:
            cost = cost_usd(p_in, p_out, self.price_in_per_mtok, self.price_out_per_mtok)
            source = "computed"
        return LLMResult(
            text=text,
            model=str(data.get("model") or self.model),
            prompt_tokens=p_in,
            completion_tokens=p_out,
            cost_usd=cost,
            latency_ms=int((time.monotonic() - started) * 1000),
            cost_source=source,
        )


_INPUT_LINE = re.compile(r"^INPUT_JSON: (.*)$", re.MULTILINE)


def _default_fake_responder(prompt: str) -> str:
    """Judge by term overlap; never relevant when the title repeats a rejected title's words."""
    match = _INPUT_LINE.search(prompt)
    if not match:
        return ""
    data = json.loads(match.group(1))
    task = data["task"]
    if task == "expand":
        words = [w for w in re.findall(r"\w+", data["topic"].lower()) if len(w) >= 3]
        return json.dumps({"terms": words}, ensure_ascii=False)
    if task == "judge":
        text = f"{data['title']} {data['text']}".lower()
        matched = [t for t in data["terms"] if t and t in text]
        title_words = set(data["title"].split())
        rejected_like = any(
            len(title_words & set(r.split())) >= max(1, len(title_words) // 2)
            for r in data.get("rejected", [])
        )
        relevant = bool(matched) and not rejected_like
        score = round(len(matched) / max(1, len(data["terms"])), 3)
        why = (
            "با موضوع پروژه جور است: " + "، ".join(matched)
            if relevant
            else "به موضوع پروژه یا سلیقهٔ شما نمی‌خورد."
        )
        return json.dumps({"relevant": relevant, "score": score, "why_fa": why}, ensure_ascii=False)
    if task == "summarize":
        head = re.split(r"(?<=[.!?؟])\s+", data["text"].strip())[:2]
        summary = "[خلاصهٔ آزمایشی بدون مدل] " + " ".join(head)[:400]
        if "TITLE:" in prompt:
            return f"TITLE: عنوان آزمایشی: {data['title']}\n{summary}"
        return summary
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
        self.prompts: list[str] = []

    def complete(self, prompt: str, max_output_tokens: int = 400) -> LLMResult:
        self.calls += 1
        self.prompts.append(prompt)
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


Recorder = Callable[[dict], None]


class BudgetedLLM:
    """Budget guard, bounded retry, and a record per attempt. `meta` (stage, project, cluster) is
    passed through to the recorder only."""

    def __init__(
        self,
        inner: LLM,
        budget: Budget,
        recorder: Recorder | None = None,
        retries: int = 1,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._inner = inner
        self.budget = budget
        self.model = inner.model
        self.calls = 0
        self.estimated_usd = 0.0
        self._recorder = recorder
        self._retries = retries
        self._sleep = sleep

    def _record(self, **fields: Any) -> None:
        if self._recorder is not None:
            self._recorder(fields)

    def complete(self, prompt: str, max_output_tokens: int = 400, **meta: Any) -> LLMResult:
        est = cost_usd(
            estimate_tokens(prompt),
            max_output_tokens,
            self._inner.price_in_per_mtok,
            self._inner.price_out_per_mtok,
        )
        for attempt in range(self._retries + 1):
            self.budget.ensure(est)  # refuse before any attempt that could exceed the cap
            self.calls += 1
            self.estimated_usd += est
            try:
                result = self._inner.complete(prompt, max_output_tokens)
            except TransientLLMError as exc:
                # a timed-out call may still be billed: count its estimate as spent
                self.budget.add(est)
                self._record(**meta, model=self.model, ok=False, error=str(exc), attempt=attempt)
                if attempt < self._retries:
                    self._sleep(2**attempt)
                    continue
                raise
            except LLMError as exc:
                self.budget.add(est)  # the gateway may have billed it: count the estimate
                self._record(**meta, model=self.model, ok=False, error=str(exc), attempt=attempt)
                raise
            self.budget.add(max(result.cost_usd, 0.0))
            self._record(
                **meta,
                model=result.model,
                ok=True,
                attempt=attempt,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                cost_usd=result.cost_usd,
                cost_source=result.cost_source,
                estimated_usd=est,
                over_estimate=result.cost_usd > est,  # the prices in the config are too low
                latency_ms=result.latency_ms,
            )
            return result
        raise AssertionError("unreachable")
