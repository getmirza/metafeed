import pytest

from metafeed.llm import Budget, BudgetedLLM, BudgetExceeded, FakeLLM
from metafeed.stages import JudgeParseError, parse_judgment


def test_budget_never_exceeds_cap_and_refuses_before_calling():
    inner = FakeLLM(price_in_per_mtok=10.0, price_out_per_mtok=10.0)
    llm = BudgetedLLM(inner, Budget(0.02))
    prompt = "x" * 2000
    successes = 0
    with pytest.raises(BudgetExceeded):
        for _ in range(100):
            llm.complete(prompt, max_output_tokens=50)
            successes += 1
    assert successes >= 1
    assert llm.budget.spent_usd <= llm.budget.cap_usd
    assert inner.calls == successes  # the refused call never reached the model


def test_fake_judge_answers_from_input_line():
    prompt = (
        "TASK: judge\nINPUT_JSON: "
        '{"task": "judge", "interests": "x", "terms": ["دلار", "ارز"], "title": "دلار", "text": "نرخ دلار"}'
    )
    judgment = parse_judgment(FakeLLM().complete(prompt).text)
    assert judgment.relevant is True
    assert judgment.score == 0.5
    assert "دلار" in judgment.why_fa


def test_judge_output_without_json_is_a_parse_error():
    with pytest.raises(JudgeParseError):
        parse_judgment("I think it is relevant")


def test_judge_score_is_clamped():
    assert parse_judgment('{"relevant": true, "score": 7, "why_fa": "ok"}').score == 1.0
