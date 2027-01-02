"""인스타그램 작업실 (2026-12-29) — 그림·릴스 만들기, 관리자·셀러 문, 셀러끼리 자료 분리."""

from __future__ import annotations

import io
import os
import subprocess
import time
import zipfile

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from PIL import Image

os.environ.setdefault("CORPMALL_KEY", Fernet.generate_key().decode())

from app.services.corpmall import store as corp  # noqa: E402
from app.services.instagram import cards, reels, studio  # noqa: E402
from app.services.seller import store as sel  # noqa: E402

A, B = "s_AAA", "s_BBB"


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("INSTAGRAM_DIR", str(tmp_path / "insta"))
    studio._BUSY.clear()
    return tmp_path / "insta"


def _raw(size=(900, 1200), color="red", fmt="JPEG", exif=None) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, fmt, **({"exif": exif} if exif else {}))
    return b.getvalue()


def _photo(owner, **k):
    return studio.add_photo(owner, _raw(**k), "a.jpg")["id"]


# ── 그림 ──
def test_post_sizes_and_emoji_removed():
    p = Image.new("RGB", (1600, 900), "blue")
    for spec in ({"kind": "photo", "big": "딸기 🍓"}, {"kind": "color", "color": "coral", "big": "오늘 뭐 먹지?"},
                 {"kind": "chat", "color": "cream", "big": "물어보세요", "lines": ["네", "아니요"]}):  # fmt: skip
        assert cards.post(spec, p, footer="shop").size == (1080, 1440)
    assert cards.plain("딸기 🍓❤️") == "딸기"


def test_wrap_breaks_at_spaces_then_shrinks_and_never_overflows():
    lines, f = cards.wrap("겨울 과일은 뭐가 좋을까요", 122, 900)
    assert " ".join(lines) == "겨울 과일은 뭐가 좋을까요" and all(f.getlength(x) <= 900 for x in lines)
    lines, f = cards.wrap("띄어쓰기없이아주길게적은상품이름도칸밖으로나가지않아야해요" * 2, 122, 900)
    assert len(lines) <= 5 and all(f.getlength(x) <= 900 for x in lines)


def test_photo_is_turned_upright_and_loses_location():
    ex = Image.Exif()
    ex[0x0112] = 6  # 옆으로 누운 휴대폰 사진
    ex[0x010F] = "SecretPhone"
    row = studio.add_photo(A, _raw((1200, 900), exif=ex))
    assert (row["w"], row["h"]) == (900, 1200)
    raw, _ = studio.media(A, "photo", row["id"])
    assert b"SecretPhone" not in raw and not dict(Image.open(io.BytesIO(raw)).getexif())


@pytest.mark.parametrize("raw", [b"", b"<svg onload=x>", b"\xff\xd8\xff broken", _raw((200, 200)), _raw(fmt="GIF")])
def test_bad_photos_refused(raw):
    with pytest.raises(studio.StudioError):
        studio.add_photo(A, raw)


# ── 게시물·프로필 ──
def test_post_save_edit_move_delete_and_zip_order():
    one = studio.save_post(A, {"kind": "color", "color": "green", "big": "하나", "caption": "첫 글"})["post"]
    two = studio.save_post(A, {"kind": "photo", "photo": _photo(A), "big": "둘", "caption": "둘째 글"})["post"]
    assert [p["id"] for p in studio.state(A)["posts"]] == [two["id"], one["id"]]  # 새 것이 앞
    z = zipfile.ZipFile(io.BytesIO(studio.bundle(A)))
    text = z.read("올릴글.txt").decode("utf-8-sig")
    assert {"게시물/01.jpg", "게시물/02.jpg", "프로필사진.jpg"} <= set(z.namelist()) and text.index(
        "첫 글"
    ) < text.index("둘째 글")
    assert studio.move_post(A, one["id"], -1) == [one["id"], two["id"]]
    assert studio.save_post(A, {"kind": "color", "big": "고침"}, one["id"])["post"]["v"] == 1
    studio.delete_post(A, one["id"])
    assert [p["id"] for p in studio.state(A)["posts"]] == [two["id"]]


def test_profile_rules():
    ok = studio.save_profile(A, {"username": "@My.Shop", "name": "가게", "bio": "당뇨에 최고", "link": "https://a.kr",
                                 "avatar": {"style": "mark"}, "highlights": [{"icon": "shop", "name": "", "color": "x"}, {"icon": "없음"}]})  # fmt: skip
    p = ok["profile"]
    assert p["username"] == "my.shop" and p["avatar"]["style"] == "letter"  # trendguide 로고는 셀러에게 주지 않는다
    assert p["highlights"] == [{"name": "가게", "icon": "shop", "color": "green"}] and len(ok["warnings"]) == 2
    for bad in (
        {"username": "한글"},
        {"bio": "가" * 151},
        {"link": "javascript:alert(1)"},
        {"avatar": {"style": "photo", "photo": "x"}},
    ):
        with pytest.raises(studio.StudioError):
            studio.save_profile(A, bad)


def test_used_photo_not_deleted():
    pid = _photo(A)
    studio.save_post(A, {"kind": "photo", "photo": pid})
    with pytest.raises(studio.StudioError, match="쓰는 사진"):
        studio.delete_photo(A, pid)


def test_starter_only_for_trendguide_and_only_when_empty():
    with pytest.raises(studio.StudioError):
        studio.load_starter(A)
    studio.load_starter(studio.STARTER)
    s = studio.state(studio.STARTER)
    assert len(s["posts"]) == 9 and len(s["photos"]) == 5 and not s["starter"]
    with pytest.raises(studio.StudioError):
        studio.load_starter(studio.STARTER)


def test_broken_file_not_overwritten(folder):
    studio.save_post(A, {"kind": "color", "big": "하나"})
    f = folder / A / "studio.json"
    f.write_text("{깨짐", encoding="utf-8")
    with pytest.raises(studio.StudioError):
        studio.save_post(A, {"kind": "color", "big": "둘"})
    assert f.read_text(encoding="utf-8") == "{깨짐"


# ── 릴스 ──
def test_reel_really_made_with_picture_and_sound(folder):
    a, b = _photo(A), _photo(A, color="blue")
    r = studio.make_reel(
        A,
        {
            "title": "시험",
            "music": "bright",
            "scenes": [{"photo": a, "text": "안녕", "sec": 1.5}, {"photo": b, "sec": 1.5}],
        },
    )["reel"]
    assert studio.state(A)["reels"][0]["status"] == "making"
    with pytest.raises(studio.StudioError, match="만들고 있는"):
        studio.make_reel(A, {"scenes": [{"photo": a}]})
    with pytest.raises(studio.StudioError, match="만드는 중"):
        studio.delete_reel(A, r["id"])
    end = time.time() + 120
    while r["id"] in studio._BUSY and time.time() < end:
        time.sleep(0.2)
    got = studio.state(A)["reels"][0]
    assert got["status"] == "done", got["error"]
    raw, kind = studio.media(A, "reel", r["id"])
    assert kind == "video/mp4" and raw[4:8] == b"ftyp"
    info = subprocess.run(
        [reels.ffmpeg_exe(), "-i", str(folder / A / "reels" / f"{r['id']}.mp4")], capture_output=True, text=True
    ).stderr
    assert "1080x1920" in info and "Audio: aac" in info and "Duration: 00:00:03" in info
    assert sorted(p.suffix for p in (folder / A / "reels").iterdir()) == [".jpg", ".mp4"]  # 중간 파일은 남지 않는다


def test_reel_limits(monkeypatch):
    monkeypatch.setattr(studio._POOL, "submit", lambda *a: studio._BUSY.clear())
    pid = _photo(A)
    for bad in (
        {"scenes": []},
        {"scenes": [{"photo": pid}] * 11},
        {"scenes": [{"photo": "x"}]},
    ):
        with pytest.raises(studio.StudioError):
            studio.make_reel(A, bad)
    for _ in range(studio.DAILY_REELS):
        studio.make_reel(A, {"scenes": [{"photo": pid}]})
    with pytest.raises(studio.StudioError, match="하루"):
        studio.make_reel(A, {"scenes": [{"photo": pid}]})
    # 서버가 꺼졌다 켜져 맡은 것이 사라지면 '만드는 중'에 멈춰 있지 않는다
    assert {r["status"] for r in studio.state(A)["reels"]} == {"failed"}


# ── 문 (관리자·셀러) ──
@pytest.fixture
def web(monkeypatch):
    monkeypatch.setenv("ADMIN_ACCESS_TOKEN", "t")
    corp.reset_limits()
    eng = sel.engine()
    with eng.begin() as c:
        for t in (sel.t_event, sel.t_key, sel.t_seller):
            c.execute(t.delete())
    from app.main import app

    keys = []
    for n in ("가농장", "나농장"):
        s = sel.create_seller(eng, name=n, kind="direct", contact={"name": "김", "email": "k@a.kr"}, by="operator")
        keys.append(sel.issue_key(eng, s["seller_id"], by="operator")["code"])
    return TestClient(app), keys


def test_sellers_cannot_reach_each_other(web):
    c, (k1, k2) = web
    api = "/seller/api/instagram/"
    r = c.post(api + "photo", data={"key": k1}, files={"file": ("a.jpg", _raw(), "image/jpeg")}).json()
    pid = r["photo"]["id"]
    post = c.post(api + "act", json={"key": k1, "action": "post", "data": {"kind": "photo", "photo": pid}}).json()[
        "post"
    ]
    assert r["state"]["profile"]["name"] == "가농장"
    assert (
        c.post(api + "file", json={"key": k1, "action": "post", "id": post["id"]}).headers["content-type"]
        == "image/jpeg"
    )
    other = c.post(api + "act", json={"key": k2, "action": "state"}).json()["state"]
    assert other["photos"] == other["posts"] == [] and other["profile"]["name"] == "나농장"
    for kind, rid in (("photo", pid), ("post", post["id"]), ("photo", "../../s_x/photos/a")):
        assert c.post(api + "file", json={"key": k2, "action": kind, "id": rid}).status_code in (400, 422)
    for action, rid in (("post-delete", post["id"]), ("photo-delete", pid)):
        assert c.post(api + "act", json={"key": k2, "action": action, "id": rid}).status_code == 400
    assert (
        c.post(api + "act", json={"key": k2, "action": "post", "data": {"kind": "photo", "photo": pid}}).status_code
        == 400
    )
    assert c.post(api + "act", json={"key": k2, "action": "state", "seller_id": "x"}).status_code == 422
    assert c.post(api + "act", json={"key": "x" * 24, "action": "state"}).status_code == 400
    assert (
        c.post(api + "photo", data={"key": "x" * 24}, files={"file": ("a.jpg", _raw(), "image/jpeg")}).status_code
        == 400
    )


def test_admin_door_and_pages(web):
    c, _ = web
    h = {"X-Access-Token": "t"}
    assert c.get("/admin/instagram", follow_redirects=False).status_code == 303
    assert c.post("/admin/api/instagram/act", json={"action": "state"}).status_code == 401
    assert c.post("/admin/api/instagram/photo", files={"file": ("a.jpg", _raw(), "image/jpeg")}).status_code == 401
    page = c.get("/admin/instagram", headers=h).text
    assert 'aria-current="page">인스타그램</a>' in page
    assert c.post("/admin/api/instagram/act", headers=h, json={"action": "starter"}).json()["state"]["posts"]
    seller = c.get("/seller/instagram")
    assert (
        "/admin/seller" not in seller.text
        and "<aside>" not in seller.text
        and "noindex" in seller.headers["x-robots-tag"]
    )
    assert "/seller/menu.js" in c.get("/seller").text and "/seller/menu.js" in seller.text
    assert "/seller/instagram#reels" in c.get("/seller/menu.js").text


def test_nothing_leaves_this_server_except_publishing():
    from pathlib import Path

    files = [
        p for p in Path(studio.__file__).parent.glob("*.py") if p.name not in ("publish.py", "drawing.py")
    ]  # drawing.py 는 집 안의 엔진만 부른다(test_instagram_retouch)
    src = "".join(p.read_text(encoding="utf-8") for p in files)
    assert not any(w in src for w in ("requests", "httpx", "urllib", "openai", "LLMClient"))


def test_page_helps_when_instagram_web_fails():
    page = (studio.ROOT / "app/services/instagram/web/studio.html").read_text(encoding="utf-8")
    for word in ("앱으로 보내기", "‘원본’", "문제가 발생했습니다", 'getContext("webgl")', "navigator.share({files"):
        assert word in page


def test_reel_up_to_90_seconds_then_told_to_shorten(monkeypatch):
    monkeypatch.setattr(studio._POOL, "submit", lambda *a: studio._BUSY.clear())
    d = studio._load(A)
    d["videos"] = [
        {"id": "aaaaaaaaaaaa", "name": "a.mov", "status": "done", "sec": 90.0, "w": 1080, "h": 1920, "sound": False}
    ]
    studio._save(A, d)
    pid = _photo(A)
    clip = {"video": "aaaaaaaaaaaa", "start": 0, "sec": 85}
    assert studio.make_reel(A, {"scenes": [clip, {"photo": pid, "sec": 5}]})["reel"]["seconds"] == 90
    with pytest.raises(studio.StudioError, match="지금 91초라 1초를 줄여야 해요.*이야기를 줄여"):
        studio.make_reel(A, {"scenes": [clip, {"photo": pid, "sec": 6}]})
    assert studio.state(A)["options"]["max_clip_seconds"] == studio.MAX_SECONDS == 90
