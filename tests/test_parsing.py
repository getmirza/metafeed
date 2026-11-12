import pytest

from metafeed.parsers import ParseError, parse_feed, parse_telegram
from metafeed.text import canonical_url, clean_html, detect_lang, normalize_text


def test_canonical_url_drops_tracking_and_fragment():
    url = "HTTPS://Example.COM/news/item/?utm_source=x&id=7&fbclid=abc#top"
    assert canonical_url(url) == "https://example.com/news/item?id=7"


def test_normalize_text_maps_persian_letters_and_drops_zwnj():
    assert normalize_text("مدل‌های ي ك") == "مدلهای ی ک"
    assert normalize_text("می‌خواهم") == normalize_text("میخواهم")


def test_clean_html_strips_markup():
    assert clean_html("<p>سلام <b>دنیا</b></p>") == "سلام دنیا"


def test_detect_lang():
    assert detect_lang("هوش مصنوعی و مدل‌های زبانی") == "fa"
    assert detect_lang("large language models for reasoning") == "en"


def test_parse_feed_real_bbc_persian_fixture(fixture_bytes):
    items = parse_feed(fixture_bytes("bbc_persian_rss.xml"))
    assert len(items) >= 20
    for item in items:
        assert item.url.startswith("https://")
        assert item.title
        assert "<" not in item.title
    assert any(item.published_at is not None for item in items)


def test_parse_feed_real_arxiv_category_fixture_has_no_error(fixture_bytes):
    # saved on a day with no new announcements: a valid, empty channel is not an error
    assert parse_feed(fixture_bytes("arxiv_cs_cl.xml")) == []


def test_parse_feed_rejects_unreadable_document():
    with pytest.raises(ParseError):
        parse_feed(b"<html><body>maintenance page</body></html>")


def test_parse_telegram_real_preview_fixture(fixture_bytes):
    html = fixture_bytes("tg_radiofarda.html")
    items = parse_telegram(html, handle="radiofarda")
    assert len(items) >= 5
    assert all(i.url.startswith("https://t.me/radiofarda/") for i in items)
    assert all(i.text for i in items)
    assert all(i.published_at is not None for i in items)
    # no post from another channel slips in
    assert len({i.url for i in items}) == len(items)


def test_parse_telegram_handle_is_case_insensitive():
    html = (
        '<div class="tgme_widget_message" data-post="Digiato/7">'
        '<div class="tgme_widget_message_text">متن</div>'
        '<time datetime="2026-11-11T14:12:56+00:00"></time></div>'
    )
    items = parse_telegram(html, handle="digiato")
    assert [i.url for i in items] == ["https://t.me/Digiato/7"]


def test_parse_telegram_ignores_other_channels():
    html = (
        '<div class="tgme_widget_message" data-post="other/1">'
        '<div class="tgme_widget_message_text">متن</div></div>'
    )
    assert parse_telegram(html, handle="radiofarda") == []
