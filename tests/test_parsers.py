from datetime import UTC, datetime

from metafeed.fetch import item_id, store_items
from metafeed.parsers import RawItem, parse_article, parse_feed

NOW = datetime(2026, 11, 12, 6, 0, tzinfo=UTC)


def feed(entry_xml: str) -> bytes:
    return (
        '<?xml version="1.0"?><rss version="2.0" '
        'xmlns:media="http://search.yahoo.com/mrss/"><channel><title>t</title>'
        f"<item><title>x</title><link>https://n.example/a</link>{entry_xml}</item>"
        "</channel></rss>"
    ).encode()


def first(entry_xml: str) -> RawItem:
    return parse_feed(feed(entry_xml))[0]


def test_media_content_image():
    item = first('<media:content url="https://n.example/m.jpg" medium="image"/>')
    assert item.image_url == "https://n.example/m.jpg" and item.kind == "article"


def test_media_content_by_image_type():
    assert first('<media:content url="https://n.example/m.png" type="image/png"/>').image_url == (
        "https://n.example/m.png"
    )


def test_media_thumbnail():
    assert first('<media:thumbnail url="https://n.example/t.jpg"/>').image_url == (
        "https://n.example/t.jpg"
    )


def test_image_enclosure():
    item = first('<enclosure url="https://n.example/e.jpg" type="image/jpeg" length="1"/>')
    assert item.image_url == "https://n.example/e.jpg"


def test_first_img_in_body():
    item = first(
        '<description>&lt;p&gt;&lt;img src="https://n.example/b.jpg"&gt;hi&lt;/p&gt;</description>'
    )
    assert item.image_url == "https://n.example/b.jpg"


def test_order_media_content_before_thumbnail_and_body():
    item = first(
        '<description>&lt;img src="https://n.example/b.jpg"&gt;</description>'
        '<media:thumbnail url="https://n.example/t.jpg"/>'
        '<media:content url="https://n.example/m.jpg" medium="image"/>'
    )
    assert item.image_url == "https://n.example/m.jpg"


def test_http_and_data_urls_are_dropped():
    assert first('<media:thumbnail url="http://n.example/t.jpg"/>').image_url is None
    body = '<description>&lt;img src="data:image/png;base64,AAAA"&gt;</description>'
    assert first(body).image_url is None


def test_too_long_url_is_dropped():
    assert first(f'<media:thumbnail url="https://n.example/{"a" * 2000}"/>').image_url is None


def test_relative_url_becomes_absolute():
    assert first('<media:thumbnail url="/img/t.jpg"/>').image_url == "https://n.example/img/t.jpg"


def test_video_enclosure_sets_kind():
    item = first('<enclosure url="https://n.example/v.mp4" type="video/mp4" length="1"/>')
    assert item.kind == "video" and item.image_url is None


def page(head: str) -> str:
    return f"<html><head><title>T</title>{head}</head><body><p>x</p></body></html>"


def test_article_og_image_then_twitter_image():
    both = page(
        '<meta name="twitter:image" content="https://n.example/tw.jpg">'
        '<meta property="og:image" content="https://n.example/og.jpg">'
    )
    assert parse_article(both, "https://n.example/a").image_url == "https://n.example/og.jpg"
    only_tw = page('<meta name="twitter:image" content="https://n.example/tw.jpg">')
    assert parse_article(only_tw, "https://n.example/a").image_url == "https://n.example/tw.jpg"


def test_article_relative_and_insecure_image():
    rel = page('<meta property="og:image" content="/i/o.jpg">')
    assert parse_article(rel, "https://n.example/a/b").image_url == "https://n.example/i/o.jpg"
    http = page('<meta property="og:image" content="http://n.example/o.jpg">')
    assert parse_article(http, "https://n.example/a").image_url is None


def test_store_items_saves_fields_and_keeps_picture(db):
    src = {"_id": "s1"}
    raw = RawItem("https://n.example/a", "t", "x", NOW, "https://n.example/p.jpg", "video")
    assert store_items(db, src, [raw], NOW) == 1
    doc = db.items.find_one({"_id": item_id(raw.url)})
    assert doc["image_url"] == "https://n.example/p.jpg" and doc["kind"] == "video"
    again = RawItem("https://n.example/a", "t", "x", NOW, None, "video")
    assert store_items(db, src, [again], NOW) == 0
    assert db.items.find_one({"_id": item_id(raw.url)})["image_url"] == "https://n.example/p.jpg"
    plain = RawItem("https://n.example/b", "t", "x", NOW)
    store_items(db, src, [plain], NOW)
    doc = db.items.find_one({"_id": item_id(plain.url)})
    assert doc.get("image_url") is None and doc["kind"] == "article"
