"""인스타그램 연결·올리기·예약·버전 기록 (2026-12-29) — 메타 서버는 흉내 낸다."""

from __future__ import annotations

import io
import logging
from datetime import timedelta

import pytest
from PIL import Image

from app.services.instagram import publish, studio
from tests.admin.test_instagram_studio_2026_12_29 import A, B, _photo, folder, web  # noqa: F401

OK = publish.AGREE_VERSION
KEY = "IGAA" + "x1Y2" * 30
NEW = "IGAA" + "n3W4" * 30


class Meta:
    """graph.instagram.com · graph.facebook.com 흉내"""

    accounts, ends = [{"id": "17841", "username": "my.shop"}], 0

    def __init__(self):
        self.calls, self.fail, self.status = [], {}, ["IN_PROGRESS", "FINISHED"]
        self.seen, self.unified, self.hosts = None, False, []

    def __call__(self, method, url, timeout, allow_redirects, params=None, data=None):
        p = {**(params or {}), **(data or {})}
        path = url.split("/")[-1]
        self.calls.append((method, path, p))
        host = url.split("/")[2]
        self.hosts.append(host)
        if self.unified and host == "graph.instagram.com":
            return _R(400, {"error": {"code": 190}})
        if path in self.fail:
            got = self.fail[path]
            if isinstance(got, Exception):
                raise got
            return _R(*got)
        if path == "me":
            return _R(200, {"data": [{"user_id": "17841", "username": "my.shop"}]})
        if path == "assigned_instagram_accounts":
            return _R(200, {"data": self.accounts})
        if path == "debug_token":
            return _R(200, {"data": {"expires_at": self.ends}})
        if path == "media":
            links = [p[k] for k in ("image_url", "video_url", "cover_url") if k in p]
            assert links or p["media_type"] == "CAROUSEL"
            for link in links:
                self.seen = publish.shared_file(link.rsplit("/", 1)[1])
                assert self.seen and self.seen.exists()
            return _R(200, {"id": "900"})
        if path == "900":
            return _R(200, {"status_code": self.status.pop(0) if len(self.status) > 1 else self.status[0]})
        if path == "media_publish":
            return _R(200, {"id": "555"})
        if path == "555":
            return _R(200, {"permalink": "https://www.instagram.com/p/abc/"})
        if path == "refresh_access_token":
            return _R(200, {"access_token": NEW, "expires_in": 5183944})
        return _R(200, {"data": [{"quota_usage": 0}]})


class _R:
    def __init__(self, code, body):
        self.status_code, self.body = code, body

    def json(self):
        return self.body


@pytest.fixture
def meta(monkeypatch):
    m = Meta()
    monkeypatch.setattr(publish.requests, "request", m)
    monkeypatch.setattr(publish.time, "sleep", lambda s: None)
    monkeypatch.setattr(
        publish, "_in_use", lambda owner: True
    )  # 서비스 끄기는 test_seller_services_2026_12_29.py 에서 본다
    return m


def _post(owner=A, big="딸기", **k):
    return studio.act(owner, "post", {"data": {"kind": "color", "big": big, "caption": f"{big} 글", **k}})["post"]


def _box(owner=A):
    return studio.state(owner)["outbox"]


def test_key_is_checked_hidden_and_removed(folder, meta, caplog):  # noqa: F811
    for bad in ("", "짧다", "<script>" * 10):
        with pytest.raises(studio.StudioError, match="모양"):
            publish.connect(A, bad, OK)
    meta.fail["content_publishing_limit"] = (400, {"error": {"code": 10}})
    with pytest.raises(studio.StudioError, match="권한"):
        publish.connect(A, KEY, OK)
    meta.fail["content_publishing_limit"] = publish.requests.ConnectionError(f"https://x/?access_token={KEY}")
    with caplog.at_level(logging.DEBUG), pytest.raises(studio.StudioError) as e:
        publish.connect(A, KEY, OK)
    assert KEY not in str(e.value) + caplog.text
    meta.fail.clear()
    publish.connect(A, f" {KEY}\n", OK)
    s = studio.state(A)
    assert s["account"]["username"] == "my.shop" and KEY not in str(s)
    f = folder / A / "connect.json"
    assert KEY not in f.read_text() and f.stat().st_mode & 0o077 == 0
    assert studio.state(B)["account"] is None
    publish.disconnect(A)
    assert not f.exists() and studio.state(A)["account"] is None


def test_all_at_once_in_order(folder, meta):  # noqa: F811
    publish.connect(A, KEY, OK)
    one, two = _post(big="하나"), _post(big="둘")
    assert publish.send(A, [{"kind": "post", "id": one["id"]}, {"kind": "post", "id": two["id"]}]) == 2
    with pytest.raises(studio.StudioError, match="이미"):
        publish.send(A, [{"kind": "post", "id": one["id"]}])
    # 누른 뒤에 고쳐도 확인한 글 그대로 올라간다
    studio.save_post(A, {"kind": "color", "big": "바꿈", "caption": "바꾼 글"}, one["id"])
    assert publish.tick() and publish.tick() and not publish.tick()
    assert [p["caption"] for m, x, p in meta.calls if x == "media"] == ["하나 글", "둘 글"]
    assert [(o["status"], o["link"]) for o in _box()] == [("done", "https://www.instagram.com/p/abc/")] * 2
    assert not list((folder / A / "out").iterdir())
    assert publish.send(A, [{"kind": "post", "id": one["id"]}]) == 1  # 고친 것은 새 게시물로 올릴 수 있다


def test_picture_fits_api_shape_and_center_is_same():
    im = Image.new("RGB", (1080, 1440), "red")
    im.paste("blue", (0, 0, 40, 1440))
    b = io.BytesIO()
    im.save(b, "PNG")
    got = Image.open(io.BytesIO(publish.four_five(b.getvalue())))
    assert got.width / got.height >= 0.8 and got.height == 1440 and got.width <= 1440
    assert got.getpixel((5, 700))[2] > 200 and got.getpixel((got.width // 2, 700))[0] > 200


def test_file_link_only_while_sending(folder, meta, web):  # noqa: F811
    c, _ = web
    publish.connect(A, KEY, OK)
    publish.send(A, [{"kind": "post", "id": _post()["id"]}])
    o = studio._load(A)["outbox"][0]
    path = publish._public(A, o).split("app.trendguide.kr")[1]
    assert c.get(path).status_code == 404  # 아직 올리는 중이 아니다
    publish._mark(A, o["id"], stage="prepare")
    publish._due(A)
    r = c.get(path)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and "noindex" in r.headers["x-robots-tag"]
    assert c.head(path).status_code == 200
    assert c.get(path[:-12] + "AAAAAAAA.jpg").status_code == 404
    assert c.get("/ig/../../etc/passwd").status_code == 404
    publish._upload(A, o)
    assert c.get(path).status_code == 404


def test_never_twice_when_unsure(folder, meta):  # noqa: F811
    publish.connect(A, KEY, OK)
    p = _post()
    publish.send(A, [{"kind": "post", "id": p["id"]}])
    meta.fail["media_publish"] = publish.requests.Timeout()
    publish.tick()
    assert _box()[0]["status"] == "unsure"
    with pytest.raises(studio.StudioError, match="이미"):
        publish.send(A, [{"kind": "post", "id": p["id"]}])
    assert not publish.tick()
    publish.cancel(A, _box()[0]["id"])  # 사람이 확인하고 지우면 다시 올릴 수 있다
    meta.fail["media_publish"] = (400, {"error": {"code": 9}})
    publish.send(A, [{"kind": "post", "id": p["id"]}])
    publish.tick()
    assert _box()[0]["status"] == "failed" and "내일" in _box()[0]["error"]


def test_restart_while_sending(folder, meta):  # noqa: F811
    publish.connect(A, KEY, OK)
    publish.send(A, [{"kind": "post", "id": _post(big=x)["id"]} for x in ("가", "나")])
    a = publish._due(A)
    b = publish._due(A)
    publish._mark(A, b["id"], stage="publish")
    publish.recover()
    got = {o["id"]: o["status"] for o in _box()}
    assert got == {a["id"]: "waiting", b["id"]: "unsure"}


def test_schedule(folder, meta, monkeypatch):  # noqa: F811
    publish.connect(A, KEY, OK)
    items = [{"kind": "post", "id": _post(big=x)["id"]} for x in ("가", "나")]
    t = studio.now()
    for bad in ("내일", (t - timedelta(days=1)).isoformat(), (t + timedelta(days=99)).isoformat()):
        with pytest.raises(studio.StudioError):
            publish.send(A, items, bad)
    publish.send(A, items, (t + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"), 1)
    assert not publish.tick()
    monkeypatch.setattr(publish, "now", lambda: t + timedelta(hours=2, minutes=1))
    assert publish.tick() and not publish.tick()
    assert [o["status"] for o in _box()] == ["done", "waiting"]
    monkeypatch.setattr(publish, "now", lambda: t + timedelta(days=2))  # 예약한 때 서버가 꺼져 있었다
    assert not publish.tick() and _box()[1]["status"] == "failed"


def test_daily_cap_waits(folder, meta, monkeypatch):  # noqa: F811
    monkeypatch.setattr(publish, "DAILY", 1)
    publish.connect(A, KEY, OK)
    publish.send(A, [{"kind": "post", "id": _post(big=x)["id"]} for x in ("가", "나")])
    assert publish.tick() and not publish.tick()
    assert [o["status"] for o in _box()] == ["done", "waiting"]


def test_token_renewed_and_failure_told(folder, meta, monkeypatch):  # noqa: F811
    publish.connect(A, KEY, OK)
    t = studio.now()
    publish.refresh(A)
    assert not any(x == "refresh_access_token" for _, x, _ in meta.calls)  # 하루가 지나야 늘릴 수 있다
    monkeypatch.setattr(publish, "now", lambda: t + timedelta(days=2))
    publish.refresh(A)
    assert publish._token(publish._account(A)) == NEW
    meta.fail["refresh_access_token"] = (400, {"error": {"code": 190}})
    monkeypatch.setattr(publish, "now", lambda: t + timedelta(days=20))
    publish.refresh(A)
    assert "다시 연결" in studio.state(A)["account"]["problem"] and publish._token(publish._account(A)) == NEW


def test_disconnect_stops_waiting_and_other_account_refused(folder, meta):  # noqa: F811
    p = _post()
    with pytest.raises(studio.StudioError, match="연결"):
        publish.send(A, [{"kind": "post", "id": p["id"]}])
    publish.connect(A, KEY, OK)
    publish.send(A, [{"kind": "post", "id": p["id"]}])
    meta.fail["me"] = (200, {"user_id": "999", "username": "other"})
    with pytest.raises(studio.StudioError, match="다른 계정"):
        publish.connect(A, KEY, OK)
    publish.disconnect(A)
    assert _box()[0]["status"] == "failed" and not publish.tick()


def test_caption_and_reel_rules(folder, meta):  # noqa: F811
    publish.connect(A, KEY, OK)
    with pytest.raises(studio.StudioError, match="해시태그"):
        publish.send(A, [{"kind": "post", "id": _post(caption=" ".join(f"#태그{i}" for i in range(31)))["id"]}])
    with studio._LOCK:
        d = studio._load(A)
        d["reels"] = [{"id": "r1", "status": "done", "seconds": 2, "title": "짧음", "caption": "", "scenes": [], "v": 0},
                      {"id": "r2", "status": "done", "seconds": 5, "title": "릴스", "caption": "글", "scenes": [], "v": 0}]  # fmt: skip
        studio._save(A, d)
    studio._put(folder / A / "reels" / "r1.mp4", b"x")
    studio._put(folder / A / "reels" / "r2.mp4", b"x")
    with pytest.raises(studio.StudioError, match="3초"):
        publish.send(A, [{"kind": "reel", "id": "r1"}])
    publish.send(A, [{"kind": "reel", "id": "r2"}])
    publish.tick()
    sent = next(p for _, x, p in meta.calls if x == "media")
    assert sent["media_type"] == "REELS" and sent["video_url"].endswith(".mp4") and _box()[0]["status"] == "done"


# ── 버전 기록 ──
def test_versions_restore_and_come_back(folder):  # noqa: F811
    pid = _photo(A)
    one = _post(kind="photo", photo=pid, big="처음")
    first = studio.state(A)["versions"][0]
    studio.act(A, "post", {"id": one["id"], "data": {"kind": "color", "big": "고침"}})
    studio.act(A, "photo-delete", {"id": pid})  # 옛 버전이 쓰는 사진은 파일이 남는다
    assert not studio.state(A)["photos"] and (folder / A / "photos" / f"{pid}.jpg").exists()
    studio.act(A, "post-delete", {"id": one["id"]})
    gone = studio.state(A)["versions"][0]
    assert studio.file(A, "version", {"id": first["id"]})[1] == "image/jpeg"
    s = studio.act(A, "restore", {"id": first["id"]})["state"]
    assert [p["big"] for p in s["posts"]] == ["처음"] and [p["id"] for p in s["photos"]] == [pid]
    assert (folder / A / "posts" / f"{one['id']}.jpg").exists() and "되돌렸어요" in s["versions"][0]["note"]
    v = s["posts"][0]["v"]
    again = studio.act(A, "post", {"id": one["id"], "data": {"kind": "color", "big": "또 고침"}})["post"]["v"]
    assert again > v + 1  # 되돌린 뒤에도 그림 번호가 겹치지 않는다
    assert studio.act(A, "restore", {"id": gone["id"]})["state"]["posts"] == []
    with pytest.raises(studio.StudioError):
        studio.act(B, "restore", {"id": first["id"]})


def test_versions_kept_100_and_named_ones_stay(folder, monkeypatch):  # noqa: F811
    from app.services.instagram import history

    monkeypatch.setattr(history, "KEEP", 3)
    p = _post(big="0")
    studio.act(A, "version-name", {"id": studio.state(A)["versions"][0]["id"], "data": {"name": "처음 모습"}})
    for i in range(6):
        studio.act(A, "post", {"id": p["id"], "data": {"kind": "color", "big": str(i)}})
    vs = studio.state(A)["versions"]
    assert len(vs) == 4 and vs[-1]["name"] == "처음 모습"
    assert len(list((folder / A / "history").iterdir())) == 4


def test_first_change_keeps_what_was_there_before(folder):  # noqa: F811
    studio.save_post(A, {"kind": "color", "big": "예전 것"})
    with studio._LOCK:  # 버전 기록이 생기기 전에 저장한 계정
        d = studio._load(A)
        d.pop("versions")
        studio._save(A, d)
    _post(big="새 것")
    vs = studio.state(A)["versions"]
    assert [v["posts"] for v in vs] == [2, 1] and "시작한 때" in vs[1]["note"]


def test_order_changes_are_one_version(folder):  # noqa: F811
    ids = [_post(big=x)["id"] for x in "가나다"]
    n = len(studio.state(A)["versions"])
    for _ in range(2):
        studio.act(A, "post-move", {"id": ids[0], "data": {"step": -1}})
    assert len(studio.state(A)["versions"]) == n + 1


def test_seller_agrees_before_key_leaves(folder, meta):  # noqa: F811
    for v in ("", None, "2020-01-01"):
        with pytest.raises(studio.StudioError, match="위탁 동의"):
            studio.act(A, "connect", {"data": {"token": KEY, "agree": v}})
    assert not meta.calls and studio.state(A)["account"] is None  # 열쇠를 메타에 보내 보지도 않았다
    assert studio.state(A)["agree"]["on"] is False and studio.state(A)["agree"]["text"]
    meta.fail["me"] = meta.fail["assigned_instagram_accounts"] = (400, {"error": {"code": 190}})
    with pytest.raises(studio.StudioError):
        publish.connect(A, KEY, OK)
    assert not studio.state(A)["agree"]["on"]  # 연결이 안 됐으면 동의도 남기지 않는다
    meta.fail.clear()
    studio.act(A, "connect", {"data": {"token": KEY, "agree": OK}})
    assert studio.state(A)["agree"]["on"]
    publish.connect(A, KEY)  # 동의가 살아 있으면 열쇠만 바꿔 넣을 수 있다
    assert len(studio._load(A)["agree"]) == 1
    publish.connect(studio.STARTER, KEY)  # 관리자는 자기 계정이라 동의가 없다
    assert studio.state(studio.STARTER)["agree"] is None


def test_agreement_ends_with_connection(folder, meta):  # noqa: F811
    publish.connect(A, KEY, OK)
    publish.send(A, [{"kind": "post", "id": _post()["id"]}])
    publish.tick()
    assert _box()[0]["link"]
    publish.disconnect(A)
    d = studio._load(A)
    assert d["agree"][0]["ended_at"] and _box()[0]["status"] == "done" and not _box()[0]["link"]
    assert "17841" not in str(d) and "my.shop" not in str(d["agree"]) + str(d["outbox"])
    with pytest.raises(studio.StudioError, match="위탁 동의"):
        publish.connect(A, KEY)


def test_new_text_stops_until_agreed(folder, meta, monkeypatch):  # noqa: F811
    publish.connect(A, KEY, OK)
    one, two = _post(big="하나"), _post(big="둘")
    publish.send(A, [{"kind": "post", "id": one["id"]}])
    monkeypatch.setitem(publish.AGREE_TEXTS, "2027-01-01", ("바뀐 글",))
    monkeypatch.setattr(publish, "AGREE_VERSION", "2027-01-01")
    before = len(meta.calls)
    t = studio.now()
    monkeypatch.setattr(publish, "now", lambda: t + timedelta(days=2))
    assert not publish.tick() and len(meta.calls) == before  # 올리지도, 열쇠를 늘리지도 않는다
    with pytest.raises(studio.StudioError, match="위탁 동의"):
        publish.send(A, [{"kind": "post", "id": two["id"]}])
    with pytest.raises(studio.StudioError, match="위탁 동의"):
        studio.act(A, "agree", {"data": {"version": OK}})
    studio.act(A, "agree", {"data": {"version": "2027-01-01"}})
    old, new = studio._load(A)["agree"]
    assert old["ended_at"] and not new["ended_at"]
    assert _box()[0]["status"] == "failed" and "시각이 지났어요" in _box()[0]["error"]
    publish.send(A, [{"kind": "post", "id": two["id"]}])
    assert publish.tick()


def test_every_agreed_text_is_kept():
    assert publish.AGREE_VERSION in publish.AGREE_TEXTS and "2026-12-29" in publish.AGREE_TEXTS


def test_backup_leaves_keys_out():
    text = (studio.ROOT / "scripts" / "backup_data.sh").read_text(encoding="utf-8")
    assert 'rm -f "$DEST"/var/instagram/*/connect.json' in text


def test_page_shows_where_to_put_api_key():
    """사용자가 '올리기' 탭 안의 칸을 찾지 못했다 — 연결 전에는 탭 위에 단추를 보이고, 칸 이름은 'API 키'"""
    page = (studio.ROOT / "app/services/instagram/web/studio.html").read_text(encoding="utf-8")
    assert page.index('id="toLink"') < page.index('role="tablist"')
    assert '<label class="f" for="tk">API 키(액세스 토큰)</label>' in page and "열쇠(액세스 토큰)" not in page
    with pytest.raises(studio.StudioError, match="API 키"):
        publish.connect(studio.STARTER, "짧은 글자")


def test_unified_login_key_from_a_new_meta_app(folder, meta):  # noqa: F811
    """새로 만든 메타 앱은 통합 로그인 키만 받는다 — graph.facebook.com 으로 올리고, 늘리기는 하지 않는다"""
    meta.unified = True
    publish.connect(A, KEY, OK)
    a = studio.state(A)["account"]
    assert (a["username"], a["expires_at"], a["renews"]) == ("my.shop", "", False)
    meta.hosts.clear()
    publish.send(A, [{"kind": "post", "id": _post()["id"]}])
    assert publish.tick() and _box()[0]["status"] == "done" and set(meta.hosts) == {"graph.facebook.com"}
    j = publish._account(A)
    publish._write(A, {**j, "refresh_at": "2020-01-01T00:00:00+09:00"})
    publish.refresh(A)
    assert "refresh_access_token" not in [x for _, x, _ in meta.calls]
    meta.ends = 1_900_000_000
    publish.connect(A, KEY, OK)
    assert studio.state(A)["account"]["expires_at"].startswith("2030-03-1")


def test_wrong_key_tells_what_to_do(meta):
    meta.unified = True
    for fail, accounts, words in (((400, {"error": {"code": 190}}), [], "토큰 생성"), ((400, {"error": {"code": 100}}), [], "통합 로그인"),
                                  (None, [], "계정을 추가"), (None, [{"id": "1"}, {"id": "2"}], "하나만")):  # fmt: skip
        meta.fail = {"assigned_instagram_accounts": fail} if fail else {}
        meta.accounts = accounts
        with pytest.raises(studio.StudioError, match=words):
            publish.connect(A, KEY, OK)
    assert studio.state(A)["account"] is None


def test_each_one_has_its_own_time_and_it_can_be_changed(meta):
    publish.connect(A, KEY, OK)
    one, two = _post(big="하나"), _post(big="둘")
    t = [(studio.now() + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in (3, 50)]
    publish.send(A, [{"kind": "post", "id": x["id"], "at": a} for x, a in zip((one, two), t, strict=True)])
    assert [o["at"][:16] for o in _box()] == t and not publish.tick()
    for bad, words in (("2020-01-01T10:00", "지난"), ("2099-01-01T10:00", "90일"), ("아무 때", "골라")):
        with pytest.raises(studio.StudioError, match=words):
            studio.act(A, "send-at", {"id": _box()[0]["id"], "data": {"at": bad}})
    studio.act(A, "send-at", {"id": _box()[1]["id"], "data": {"at": studio.now().strftime("%Y-%m-%dT%H:%M")}})
    assert publish.tick() and [o["status"] for o in _box()] == ["waiting", "done"]
    with pytest.raises(studio.StudioError, match="기다리는"):
        publish.move(A, _box()[1]["id"], t[0])
