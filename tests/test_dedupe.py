from metafeed.dedupe import assign_clusters, from_list, make_minhash, to_list

OIL_A = (
    "وزارت نفت اعلام کرد صادرات نفت خام ایران در مهرماه امسال به حدود یک میلیون و ۸۰۰ هزار "
    "بشکه در روز رسیده است. این رقم نسبت به ماه قبل افزایش داشته است و منابع رسمی از ادامهٔ "
    "این روند خبر می‌دهند."
)
OIL_B = (
    "بر اساس اعلام وزارت نفت، صادرات نفت خام ایران در مهرماه امسال به حدود یک میلیون و ۸۰۰ هزار "
    "بشکه در روز رسیده است. این رقم نسبت به ماه پیش افزایش داشته و منابع رسمی از ادامه این "
    "روند خبر می‌دهند."
)
DOLLAR = (
    "نرخ دلار در بازار آزاد امروز با افزایش همراه شد و به بالای ۸۰ هزار تومان رسید. کارشناسان "
    "دلیل این افزایش را انتظارات تورمی و تنش در بازارهای جهانی اعلام کردند."
)
COGNITION = (
    "پژوهشگران دانشگاه با آزمایش روی حافظهٔ کاری نشان دادند که تمرین کوتاه روزانه ظرفیت ادراک "
    "در آزمودنی‌ها را بهبود می‌دهد و این اثر پس از یک ماه هم باقی می‌ماند."
)


def sig(title, text):
    return make_minhash(title, text)


def test_near_duplicate_persian_texts_cluster_together():
    a = sig("صادرات نفت در مهر", OIL_A)
    b = sig("صادرات نفت خام در مهرماه", OIL_B)
    clusters = assign_clusters([("a", a), ("b", b)], [], threshold=0.5)
    assert clusters["a"] == clusters["b"]


def test_different_stories_stay_apart():
    items = [
        ("oil", sig("صادرات نفت در مهر", OIL_A)),
        ("dollar", sig("نرخ دلار امروز", DOLLAR)),
        ("memory", sig("حافظهٔ کاری و تمرین", COGNITION)),
    ]
    clusters = assign_clusters(items, [], threshold=0.5)
    assert len(set(clusters.values())) == 3


def test_new_item_joins_existing_cluster_across_runs():
    existing_sig = sig("صادرات نفت در مهر", OIL_A)
    existing = [("a", "a", existing_sig)]
    clusters = assign_clusters([("b", sig("صادرات نفت خام در مهرماه", OIL_B))], existing, 0.5)
    assert clusters["b"] == "a"


def test_signature_round_trip_is_lossless():
    mh = sig("title", OIL_A)
    assert to_list(from_list(to_list(mh))) == to_list(mh)
    assert from_list(to_list(mh)).jaccard(mh) == 1.0
