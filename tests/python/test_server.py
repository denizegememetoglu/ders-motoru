"""server/app.py against a live ThreadingHTTPServer on an ephemeral port."""
import http.client
import json
import threading

import pytest

from server.app import course_list, create_server


def _request(host, method, path, body=None):
    """Raw HTTP client — putrequest sends the path verbatim (no '..' cleanup),
    which the traversal test depends on."""
    hostname, port = host.split(":")
    conn = http.client.HTTPConnection(hostname, int(port), timeout=5)
    try:
        conn.putrequest(method, path)
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(len(data)))
            conn.endheaders(data)
        else:
            conn.endheaders()
        resp = conn.getresponse()
        return resp.status, resp.read(), dict(resp.getheaders())
    finally:
        conn.close()


@pytest.fixture
def srv(tmp_path):
    engine = tmp_path / "engine" / "vendor"
    engine.mkdir(parents=True)
    (engine.parent / "index.html").write_text(
        "<!doctype html><title>motor</title>", encoding="utf-8")
    (engine / "lib.js").write_text("export {}", encoding="utf-8")

    good = tmp_path / "courses" / "fixture" / "content"
    good.mkdir(parents=True)
    (good / "manifest.json").write_text(json.dumps({
        "course": {"id": "fixture", "title": "Fixture Kurs", "subtitle": "test",
                   "icon": "🧪", "deadline": None},
        "modules": [], "imgSizes": {}, "pyodide": {"packages": [], "files": []},
        "built": True, "buildStamp": "t",
    }), encoding="utf-8")
    broken = tmp_path / "courses" / "bozuk" / "content"
    broken.mkdir(parents=True)
    (broken / "manifest.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("dışarı sızmamalı", encoding="utf-8")

    server = create_server(port=0, engine_dir=tmp_path / "engine",
                           courses_dir=tmp_path / "courses",
                           db_path=tmp_path / "data" / "ders.db", quiet=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_refuses_non_loopback_host(tmp_path):
    with pytest.raises(ValueError):
        create_server(port=0, engine_dir=tmp_path, courses_dir=tmp_path,
                      db_path=tmp_path / "d.db", host="0.0.0.0")


def test_healthz(srv):
    status, body, _ = _request(srv, "GET", "/healthz")
    assert (status, body) == (200, b"ok")


def test_courses_lists_good_and_skips_broken(srv):
    status, body, _ = _request(srv, "GET", "/api/courses")
    assert status == 200
    courses = json.loads(body)["courses"]
    assert [c["slug"] for c in courses] == ["fixture"]
    assert courses[0]["title"] == "Fixture Kurs"
    assert courses[0]["icon"] == "🧪"


def test_event_then_state_roundtrip(srv):
    blob = {"xp": 55, "passed": {"m00": True}, "streak": 3}
    status, body, _ = _request(srv, "POST", "/api/event", {"events": [
        {"type": "snapshot", "course": "fixture", "state": blob, "at": 1000},
        {"type": "time", "course": "fixture", "seconds": 30, "at": 1000},
    ]})
    assert status == 200
    assert json.loads(body) == {"ok": True, "stored": 2}
    status, body, _ = _request(srv, "GET", "/api/state/fixture")
    assert status == 200 and json.loads(body)["state"] == blob
    status, body, _ = _request(srv, "GET", "/api/state/yok")
    assert status == 200 and json.loads(body)["state"] is None


def test_event_rejects_bad_payloads(srv):
    status, _, _ = _request(srv, "POST", "/api/event", {"events": "değil"})
    assert status == 400
    status, _, _ = _request(srv, "POST", "/api/event")  # no body at all
    assert status == 400


def test_stats_endpoint(srv):
    _request(srv, "POST", "/api/event", {"events": [
        {"type": "time", "course": "fixture", "seconds": 60, "at": 5_000_000_000_000},
        {"type": "xp", "course": "fixture", "amount": 10, "at": 5_000_000_000_000},
    ]})
    status, body, _ = _request(srv, "GET", "/api/stats?course=fixture")
    assert status == 200
    rows = json.loads(body)["courses"]
    assert rows[0]["course"] == "fixture" and rows[0]["totalSeconds"] == 60
    assert rows[0]["totalXp"] == 10


def test_fsrs_review_then_due_roundtrip(srv):
    payload = {"id": "fixture:m00:7", "course": "fixture", "rating": 3,
               "card": {"due": "2020-01-01T00:00:00.000Z", "stability": 1.2},
               "log": {"rating": 3}}
    status, body, _ = _request(srv, "POST", "/api/fsrs/review", payload)
    assert status == 200 and json.loads(body) == {"ok": True}
    status, body, _ = _request(srv, "GET", "/api/fsrs/due")  # due in the past → listed
    assert status == 200
    out = json.loads(body)
    assert [c["id"] for c in out["due"]] == ["fixture:m00:7"]
    assert out["knownIds"] == ["fixture:m00:7"]
    status, _, _ = _request(srv, "POST", "/api/fsrs/review",
                            {"id": "x", "course": "fixture", "rating": 1, "card": {}})
    assert status == 400  # no card.due


def test_unknown_api_endpoint_is_json_404(srv):
    status, body, _ = _request(srv, "GET", "/api/nope")
    assert status == 404 and "error" in json.loads(body)


def test_engine_static_and_course_content(srv):
    status, body, _ = _request(srv, "GET", "/")
    assert status == 200 and b"motor" in body
    status, body, headers = _request(srv, "GET", "/vendor/lib.js")
    assert status == 200
    assert "max-age" in headers.get("Cache-Control", "")  # pinned vendor: cacheable
    status, body, headers = _request(srv, "GET", "/c/fixture/manifest.json")
    assert status == 200 and json.loads(body)["built"] is True
    assert headers.get("Cache-Control") == "no-store"     # content: never cached


def test_path_traversal_is_blocked(srv):
    for path in ("/c/fixture/../../secret.txt",
                 "/c/fixture/..%2f..%2fsecret.txt",
                 "/../secret.txt",
                 "/c/../fixture/content/manifest.json"):
        status, body, _ = _request(srv, "GET", path)
        assert status == 404, path
        assert b"zmamal" not in body, path  # secret.txt content never leaks


def test_course_list_handles_missing_dir(tmp_path):
    assert course_list(tmp_path / "yok") == []
