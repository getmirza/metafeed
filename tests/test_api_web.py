from datetime import UTC, datetime

from fastapi.testclient import TestClient

from metafeed.api.app import create_app
from metafeed.config import load_settings


def client_for(db, **env):
    return TestClient(create_app(load_settings(env), db, usso=lambda request: None))


def make_dist(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>shell</html>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    return tmp_path


def test_serves_index_for_non_api_paths(db, tmp_path):
    dist = make_dist(tmp_path)
    c = client_for(db, METAFEED_WEB_DIST=str(dist))
    for path in ("/", "/projects/abc"):
        r = c.get(path)
        assert r.status_code == 200
        assert "shell" in r.text
    assert c.get("/assets/app.js").text == "console.log(1)"
    db.heartbeat.insert_one({"_id": "worker", "at": datetime.now(UTC)})
    assert c.get("/api/v1/health").json()["status"] == "ok"


def test_unknown_api_path_stays_json_404(db, tmp_path):
    c = client_for(db, METAFEED_WEB_DIST=str(make_dist(tmp_path)))
    for path in ("/api/v1/nope", "/api/nope"):
        r = c.get(path)
        assert r.status_code == 404
        assert r.json()["error"] == "not_found"


def test_no_dist_directory_means_plain_404(db, tmp_path):
    c = client_for(db, METAFEED_WEB_DIST=str(tmp_path / "missing"))
    assert c.get("/").status_code == 404
    db.heartbeat.insert_one({"_id": "worker", "at": datetime.now(UTC)})
    assert c.get("/api/v1/health").status_code == 200
