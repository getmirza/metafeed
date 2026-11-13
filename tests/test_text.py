from helpers import NOW, add_project, add_source, fetcher_for, mock_client, rss, settings

from metafeed.llm import Budget, BudgetedLLM, FakeLLM
from metafeed.parsers import parse_article
from metafeed.stages import clean_summary, run_pipeline
from metafeed.text import display_text, normalize_text

ZWNJ = "‌"


def test_display_text_keeps_half_space_and_matching_key_drops_it():
    word = f"می{ZWNJ}شود"
    assert ZWNJ in display_text(f"  {word}  ")
    assert ZWNJ not in normalize_text(word)
    assert display_text("مدليهای") == "مدلیهای"  # Arabic yeh becomes Persian yeh


def test_clean_summary_keeps_half_space():
    assert clean_summary(f"خلاصه: این مدل{ZWNJ}ها بهتر می{ZWNJ}شوند.") == (
        f"این مدل{ZWNJ}ها بهتر می{ZWNJ}شوند."
    )


def test_summary_and_title_in_the_feed_keep_half_space(db):
    """Regression: step-1 summaries were made from the matching key, so «می‌شود» became «میشود»."""
    url = "https://zw.example/rss.xml"
    add_source(db, "zw", "rss", url)
    add_project(db, "ai", "مدل زبانی", [url])
    text = f"مدل{ZWNJ}های زبانی تازه بهتر می{ZWNJ}شوند. نسخهٔ دوم هفتهٔ آینده منتشر می{ZWNJ}شود."
    routes = {url: (200, rss([(f"مدل{ZWNJ}های زبانی", "https://zw.example/a", text)]))}
    run_pipeline(
        db,
        settings(),
        fetcher_for(mock_client(routes)),
        BudgetedLLM(FakeLLM(), Budget(1.0)),
        "run-zw",
        NOW,
    )
    entry = db.feed_entries.find_one({"project_id": "ai"})
    assert entry is not None
    assert f"می{ZWNJ}شوند" in entry["summary"]
    assert f"مدل{ZWNJ}های" in entry["title"]


def test_parse_article_reads_og_tags_and_paragraphs():
    html = (
        '<html><head><meta property="og:title" content="عنوان مقاله">'
        '<meta property="og:description" content="شرح کوتاه">'
        '<meta property="article:published_time" content="2026-11-12T08:00:00Z"></head>'
        "<body><article><p>"
        + "این یک پاراگراف به اندازهٔ کافی بلند از متن مقاله است. " * 2
        + "</p><p>کوتاه</p></article></body></html>"
    )
    item = parse_article(html, "https://site.example/a?utm_source=x")
    assert item.title == "عنوان مقاله"
    assert item.text.startswith("شرح کوتاه این یک پاراگراف")
    assert "کوتاه</p>" not in item.text and item.url == "https://site.example/a"
    assert item.published_at.isoformat() == "2026-11-12T08:00:00+00:00"
