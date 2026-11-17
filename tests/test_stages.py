"""Per-project settings in the pipeline: outside stories off, own feed cap."""

from helpers import NOW, add_project, add_source, fetcher_for, mock_client, rss, settings

from metafeed.llm import Budget, BudgetedLLM, FakeLLM
from metafeed.stages import run_pipeline

OWN_URL = "https://own.example/rss.xml"
CAT_URL = "https://catalog.example/rss.xml"
TEXT = "نرخ دلار در بازار آزاد امروز با افزایش همراه شد و به بالای ۸۰ هزار تومان رسید."
TOPIC = "اقتصاد ایران و بازار ارز و دلار"

_UNIQUE = [
    "کارشناسان بانک مرکزی پیش‌بینی کردند صادرکنندگان بیشتری ارز خود را بفروشند",
    "نمایندگان مجلس درباره لایحه بودجه و مالیات بر عایدی سرمایه گفت‌وگو کردند",
    "صرافی‌های مجاز تهران نرخ خرید یورو و درهم را برای مسافران اعلام کردند",
    "بورس تهران با رشد شاخص کل و ارزش معاملات سهام شرکت‌های خودرویی روبه‌رو شد",
    "قیمت نفت خام در بازارهای جهانی پس از نشست اوپک پلاس تغییر چشمگیری نداشت",
    "وزیر اقتصاد از برنامه تازه برای کنترل تورم و حمایت از تولیدکنندگان خبر داد",
]


def _setup(db, project_settings, n_own=1):
    add_source(db, "own", "rss", OWN_URL)
    add_source(db, "cat", "rss", CAT_URL, catalog=True)
    add_project(db, "p", TOPIC, [OWN_URL])
    if project_settings is not None:
        db.projects.update_one({"_id": "p"}, {"$set": {"settings": project_settings}})
    own = [
        (f"دلار امروز {i}", f"https://own.example/{i}", f"{TEXT} {_UNIQUE[i]}")
        for i in range(n_own)
    ]
    routes = {
        OWN_URL: (200, rss(own)),
        CAT_URL: (
            200,
            rss(
                [
                    (
                        "عرضهٔ ارز",
                        "https://catalog.example/fx",
                        "بانک مرکزی اعلام کرد عرضهٔ ارز در بازار دلار و ارز دو برابر می‌شود.",
                    )
                ]
            ),
        ),
    }
    return routes


def _run(db, routes, **env):
    run_pipeline(
        db,
        settings(**env),
        fetcher_for(mock_client(routes)),
        BudgetedLLM(FakeLLM(), Budget(1.0)),
        "t",
        NOW,
    )


def test_outside_story_is_present_by_default(db):
    _run(db, _setup(db, None))
    assert db.feed_entries.count_documents({"project_id": "p", "outside": True}) == 1


def test_outside_disabled_gives_no_outside_entry(db):
    _run(db, _setup(db, {"outside_enabled": False}))
    assert db.feed_entries.count_documents({"project_id": "p", "outside": True}) == 0
    assert db.feed_entries.count_documents({"project_id": "p"}) >= 1


def test_project_feed_cap_limits_entries(db):
    routes = _setup(db, {"feed_cap": 3}, n_own=6)
    _run(db, routes)
    assert db.feed_entries.count_documents({"project_id": "p"}) <= 3


def test_project_feed_cap_never_exceeds_global_cap(db):
    routes = _setup(db, {"feed_cap": 10}, n_own=6)
    _run(db, routes, METAFEED_FEED_CAP=3)
    assert db.feed_entries.count_documents({"project_id": "p"}) <= 3
