import pytest

from metafeed.llm import Budget, BudgetedLLM, BudgetExceeded, FakeLLM
from metafeed.stages import JudgeParseError, parse_judgment


def test_budget_never_exceeds_cap_and_refuses_before_calling():
    inner = FakeLLM(price_in_per_mtok=10.0, price_out_per_mtok=10.0)
    llm = BudgetedLLM(inner, Budget(0.05))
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
        '{"task": "judge", "topic": "x", "terms": ["دلار", "ارز"], "title": "دلار", "text": "نرخ دلار"}'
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


def _gateway(responses):
    """MockTransport that returns the given (status, json) pairs in order and counts requests."""
    import httpx

    seen = []

    def handler(request):
        seen.append(request)
        status, body = responses[min(len(seen) - 1, len(responses) - 1)]
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


OK_BODY = {
    "model": "gpt-6-luna",
    "choices": [{"message": {"content": "سلام"}}],
    "usage": {"prompt_tokens": 40, "completion_tokens": 10, "cost": 0.00002},
}


def test_gateway_cost_is_used_and_key_is_never_in_repr():
    from metafeed.llm import OpenAICompatibleLLM

    client, seen = _gateway([(200, OK_BODY)])
    llm = OpenAICompatibleLLM("http://gw/v1/", "secret-key", "m", 0.5, 2.0, client=client)
    result = llm.complete("hi", max_output_tokens=20)
    assert result.cost_usd == 0.00002 and result.cost_source == "gateway"
    assert result.model == "gpt-6-luna" and result.prompt_tokens == 40
    assert str(seen[0].url) == "http://gw/v1/chat/completions"
    assert "secret-key" not in repr(llm)


def test_transient_error_is_retried_inside_the_budget_and_recorded():
    from metafeed.llm import OpenAICompatibleLLM

    client, seen = _gateway([(503, {}), (200, OK_BODY)])
    records = []
    llm = BudgetedLLM(
        OpenAICompatibleLLM("http://gw/v1", "k", "m", 0.5, 2.0, client=client),
        Budget(1.0),
        recorder=records.append,
        sleep=lambda _s: None,
    )
    assert llm.complete("hi", max_output_tokens=20, stage="judge").text == "سلام"
    assert len(seen) == 2 and llm.calls == 2
    assert [r["ok"] for r in records] == [False, True]
    assert records[1]["stage"] == "judge" and records[1]["cost_usd"] == 0.00002


def test_retry_is_refused_when_the_budget_cannot_cover_it():
    from metafeed.llm import OpenAICompatibleLLM

    client, seen = _gateway([(503, {})])
    inner = OpenAICompatibleLLM("http://gw/v1", "k", "m", 1000.0, 1000.0, client=client)
    est = (2 * 1000.0 + 20 * 1000.0) / 1_000_000  # "hi" is 2 bytes, so 2 prompt tokens at most
    llm = BudgetedLLM(inner, Budget(est * 1.5), sleep=lambda _s: None)
    with pytest.raises(BudgetExceeded):
        llm.complete("hi", max_output_tokens=20)
    assert len(seen) == 1, "the second attempt was refused before it was sent"


def test_real_llm_without_prices_refuses_to_start():
    from metafeed.config import load_settings

    s = load_settings({"METAFEED_LLM_BASE_URL": "http://gw/v1", "METAFEED_LLM_API_KEY": "k"})
    with pytest.raises(ValueError):
        s.validate()
    load_settings({}).validate()  # the fake needs no prices


def test_judge_relevant_as_string_is_read_correctly():
    assert parse_judgment('{"relevant": "false", "score": 0.9, "why_fa": "x"}').relevant is False
    assert parse_judgment('{"relevant": "true", "score": 0.9, "why_fa": "x"}').relevant is True
    with pytest.raises(JudgeParseError):
        parse_judgment('{"relevant": "maybe", "score": 0.9}')


def test_truncated_judge_output_is_a_parse_error():
    with pytest.raises(JudgeParseError):
        parse_judgment('{"relevant":true,"score":0.78,"why_fa":"این خبر')


def test_expanded_terms_are_split_and_normalised():
    from metafeed.stages import _clean_terms

    assert _clean_terms(["حافظه کاری (working memory)", "EEG / fMRI", "و"]) == [
        "حافظه کاری",
        "working memory",
        "eeg",
        "fmri",
    ]


def test_prefilter_counts_terms_and_weights_the_title():
    from metafeed.stages import prefilter

    score, matched = prefilter("نرخ دلار و تورم بالا رفت", ["دلار", "تورم", "بورس"], "نرخ دلار")
    assert matched == ["دلار", "تورم"] and score == 3.0


def test_topic_phrases_are_the_users_own_words():
    from metafeed.stages import topic_phrases

    assert topic_phrases("اقتصاد ایران و بازار ارز: نرخ دلار و ارز، تورم، بانک مرکزی") == [
        "اقتصاد ایران",
        "بازار ارز",
        "نرخ دلار",
        "ارز",
        "تورم",
        "بانک مرکزی",
    ]


def test_truncated_term_list_keeps_complete_items():
    from metafeed.stages import parse_terms

    assert parse_terms('{"terms": ["دلار", "تورم"]}') == ["دلار", "تورم"]
    assert parse_terms('{"terms": ["دلار", "نرخ ارز", "دلار ۷۰ هزار تو') == ["دلار", "نرخ ارز"]
    assert parse_terms("no list here") == []
