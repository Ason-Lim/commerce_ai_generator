"""인스타그램 작업실 (2026-12-29) — 메인 화면 꾸미기 · 게시물 그림 · 사진 릴스.

사용자: '인스타그램 전용 백오피스를 만들고 화면도 꾸미고 동영상도 만들 수 있도록 … 미니샵 회원도 자신들의 백오피스에서도'.

* **주인(owner)마다 폴더 하나.** 관리자는 ``trendguide``, 셀러는 ``s_{셀러 번호}``. 셀러 쪽 API 는 코드로만 주인을 정하고
  번호를 받지 않는다. 사진·게시물·릴스 번호는 늘 그 주인의 목록에서만 찾으므로 남의 번호를 넣어도 '없음'이다.
* 저장: ``var/instagram/{owner}/`` (INSTAGRAM_DIR 로 바꿈) — studio.json + photos/ · videos/ · posts/ · reels/. git 에 올리지 않는다.
* 인스타그램에 올리는 일은 publish.py 가 맡는다. 연결하지 않은 계정은 만든 파일을 내려받아 직접 올린다.
* 게시물·메인 화면을 고칠 때마다 한 버전씩 남긴다(history.py).
* 그림·영상은 이 서버에서만 만든다. 글과 사진을 외부 AI 로 보내지 않는다.
* 릴스는 한 번에 하나씩, 서버와 따로 도는 프로그램으로 만든다(reels.py). 셀러는 하루 10개.
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from PIL import Image

from app.services.instagram import cards, clips, music

log = logging.getLogger(__name__)
KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[3]
STARTER = "trendguide"
OWNER_RE = re.compile(r"^(?:trendguide|s_[A-Za-z0-9_-]{1,20})$")
MAX_PHOTO_BYTES = 15_000_000
MAX_PHOTOS, MAX_POSTS, MAX_REELS, MAX_HIGHLIGHTS = 100, 60, 30, 8
MAX_SLIDES = 10  # 인스타그램이 한 게시물에 받는 장수
DAILY_DRAWINGS, KEEP_DRAWINGS = 20, 20
MAX_SCENES, MAX_SECONDS, DAILY_REELS = 10, 90, 10  # 90초: 사용자 결정 2026-12-29
MAX_VIDEO_BYTES = 95_000_000  # 사이트 앞단(Cloudflare)이 한 번에 100MB 까지만 받는다
MAX_VIDEOS, DAILY_VIDEOS = 10, 20
MAKE_TIMEOUT = 900
_LOCK = threading.RLock()
_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="insta-reel")
_BUSY: set[str] = set()  # 이 서버가 지금 맡고 있는 릴스 — 서버가 꺼졌다 켜지면 비어 '멈춤'을 알 수 있다


class StudioError(ValueError):
    pass


def _commit(owner: str, d: dict, note: str) -> None:
    from app.services.instagram import history

    history.commit(owner, d, note)


def _label(p: dict) -> str:
    return cards.plain(p["big"]).replace("\n", " ")[:20] or "사진 게시물"


def _next_v(d: dict) -> int:
    """그림 번호 — 되돌렸다가 다시 고쳐도 옛 그림과 번호가 겹치지 않게 계정 전체에서 센다."""
    d["vseq"] = 1 + max([d.get("vseq", 0), *(p.get("v", 0) for p in d["posts"])])
    return d["vseq"]


def now() -> datetime:
    return datetime.now(KST)


def seller_owner(seller_id: str) -> str:
    return f"s_{seller_id}"


def _dir(owner: str) -> Path:
    if not OWNER_RE.match(owner or ""):
        raise StudioError("계정을 찾지 못했어요")
    return Path(os.getenv("INSTAGRAM_DIR") or ROOT / "var" / "instagram") / owner


def _txt(v, n: int, *, lines: bool = False) -> str:
    s = str(v or "").replace("\r\n", "\n").replace("\r", "\n")
    s = "".join(ch for ch in s if ch == "\n" or ch >= " ")
    if not lines:
        s = s.replace("\n", " ")
    return s.strip()[:n]


def _default(owner: str, shop: str = "") -> dict:
    letter = re.sub(r"\s", "", cards.plain(shop))[:2] or "가게"
    avatar = (
        {"style": "mark", "color": "green"}
        if owner == STARTER
        else {"style": "letter", "letter": letter, "color": "green"}
    )
    return {
        "profile": {"username": "", "name": _txt(shop, 64), "bio": "", "link": "", "avatar": avatar, "highlights": []},
        "photos": [], "videos": [], "posts": [], "reels": [], "drawings": [], "usage": {},
    }  # fmt: skip


def _load(owner: str, shop: str = "") -> dict:
    p = _dir(owner) / "studio.json"
    if not p.exists():
        return _default(owner, shop)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        d.setdefault("drawings", [])
        d.setdefault("videos", [])  # 영상을 받기 전에 저장한 것
        return d
    except (OSError, ValueError) as e:  # 읽지 못한 파일을 빈 것으로 덮어쓰지 않는다
        log.error("instagram studio.json 읽기 실패: %s", owner)
        raise StudioError("저장된 내용을 읽지 못했어요. 운영팀에 알려 주세요") from e


def _save(owner: str, d: dict) -> None:
    p = _dir(owner) / "studio.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _put(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def _find(rows: list[dict], rid, what: str) -> dict:
    r = next((x for x in rows if x["id"] == rid), None)
    if r is None:
        raise StudioError(f"그 {what}이 없어요" if what in ("사진", "영상", "버전") else f"그 {what}를 찾지 못했어요")
    return r


def _warnings(*texts: str) -> list[str]:
    """식품 광고에서 문제가 되기 쉬운 말 — 막지 않고 알려 준다."""
    from app.services.seller import detail_page

    t, out = "\n".join(x for x in texts if x), []
    for rx, why in ((detail_page.HEALTH, "효능·질병을 말하는 표현"), (detail_page.HYPE, "단정하거나 과장하는 표현")):
        if m := rx.search(t):
            out.append(
                f"‘{m.group(0).strip()}’ — {why}이라 식품 광고에서는 문제가 될 수 있어요. 한 번 더 확인해 주세요."
            )
    return out


# ── 보기 ────────────────────────────────────────────────────────────────
def _reel_view(r: dict) -> dict:
    if r.get("status") == "making" and r["id"] not in _BUSY:
        return {**r, "status": "failed", "error": "만드는 중에 멈췄어요. 다시 만들어 주세요"}
    return r


def _video_view(v: dict) -> dict:
    if v["status"] == "making" and v["id"] not in _BUSY:
        return {**v, "status": "failed", "error": "준비하다가 멈췄어요. 지우고 다시 올려 주세요"}
    return v


def _draw_view(r: dict) -> dict:
    if r["status"] == "making" and r["id"] not in _BUSY:
        return {**r, "status": "failed", "error": "그리다가 멈췄어요. 다시 부탁해 주세요"}
    return r


def state(owner: str, shop: str = "") -> dict:
    with _LOCK:
        d = _load(owner, shop)
    from app.services.instagram import bgm, drawing, plans, publish

    return {
        "plans": plans.view(d),
        **publish.view(owner, d), "versions": [{k: x for k, x in v.items() if k != "photos"} for v in d.get("versions", [])],
        "profile": d["profile"], "photos": d["photos"], "videos": [_video_view(v) for v in d["videos"]], "posts": d["posts"], "reels": [{**_reel_view(r), "bgm": bgm.words(r["song"]) if r.get("song") else ""} for r in d["reels"]],
        "drawings": [_draw_view(r) for r in d["drawings"]],
        "starter": owner == STARTER and not d["posts"],
        "options": {
            "colors": [{"id": k, "bg": v[0], "fg": v[1], "name": v[2]} for k, v in cards.COLORS.items()],
            "icons": [{"id": k, "name": v} for k, v in cards.ICONS.items()],
            "music": [{"id": k, "name": v[0]} for k, v in music.KINDS.items()],
            "mark": owner == STARTER, "ai": drawing.ready(), "max_slides": MAX_SLIDES, "max_scenes": MAX_SCENES, "max_seconds": MAX_SECONDS, "max_clip_seconds": clips.MAX_SECONDS, "max_video_bytes": MAX_VIDEO_BYTES,
            "reels_left": None if owner == STARTER else max(0, DAILY_REELS - d["usage"].get(now().date().isoformat(), 0)),
        },
    }  # fmt: skip


def media(owner: str, kind: str, rid: str, shop: str = "") -> tuple[bytes, str]:
    """{사진·게시물·릴스 파일} → (내용, 형식). 번호는 이 주인의 목록에 있어야 한다."""
    with _LOCK:
        d = _load(owner, shop)
        base = _dir(owner)
        if kind == "avatar":
            return cards.jpeg(_avatar(owner, d)), "image/jpeg"
        if kind == "highlight":
            h = next((x for i, x in enumerate(d["profile"]["highlights"]) if str(i) == rid), None)
            if h is None:
                raise StudioError("그 표지를 찾지 못했어요")
            return cards.jpeg(cards.highlight(h["icon"], h["color"])), "image/jpeg"
        if kind == "photo":
            p = base / "photos" / f"{_find(d['photos'], rid, '사진')['id']}.jpg"
        elif kind == "post":
            p = base / "posts" / f"{_find(d['posts'], rid, '게시물')['id']}.jpg"
        elif kind == "slide":  # {게시물 번호}.{몇 번째 장}
            pid, _, n = rid.partition(".")
            files = post_files(owner, _find(d["posts"], pid, "게시물"))
            if not n.isdigit() or not 1 <= int(n) <= len(files):
                raise StudioError("그 장을 찾지 못했어요")
            p = files[int(n) - 1]
        elif kind in ("clip", "clip-cover"):
            p = base / "videos" / f"{_find(d['videos'], rid, '영상')['id']}{'.small.mp4' if kind == 'clip' else '.jpg'}"
        elif kind in ("reel", "cover"):
            p = base / "reels" / f"{_find(d['reels'], rid, '릴스')['id']}{'.mp4' if kind == 'reel' else '.jpg'}"
        else:
            raise StudioError("알 수 없는 파일이에요")
    try:
        return p.read_bytes(), "video/mp4" if p.suffix == ".mp4" else "image/jpeg"
    except OSError:
        raise StudioError("파일이 없어요. 다시 만들어 주세요") from None


# ── 사진 ────────────────────────────────────────────────────────────────
def _add_photo(owner: str, d: dict, im: Image.Image, name: str, *, ai: bool = False) -> dict:
    if len(d["photos"]) >= MAX_PHOTOS:
        raise StudioError(f"사진은 {MAX_PHOTOS}장까지 둘 수 있어요. 안 쓰는 사진을 지워 주세요")
    row = {
        "id": secrets.token_hex(6),
        "name": _txt(name, 80),
        "w": im.width,
        "h": im.height,
        **({"ai": True} if ai else {}),
    }
    _put(_dir(owner) / "photos" / f"{row['id']}.jpg", cards.jpeg(im, 88))
    d["photos"].insert(0, row)
    return row


def add_photo(owner: str, raw: bytes, name: str = "", shop: str = "") -> dict:
    if len(raw) > MAX_PHOTO_BYTES:
        raise StudioError("사진은 15MB 이하로 올려 주세요")
    try:
        im = cards.load_photo(raw)
    except ValueError as e:
        raise StudioError(str(e)) from None
    with _LOCK:
        d = _load(owner, shop)
        row = _add_photo(owner, d, im, name)
        _save(owner, d)
    return row


def delete_photo(owner: str, pid: str) -> None:
    with _LOCK:
        d = _load(owner)
        _find(d["photos"], pid, "사진")
        used = (any(pid in (p.get("photo"), *p.get("more", [])) for p in d["posts"]) or d["profile"]["avatar"].get("photo") == pid
                or any(s.get("photo") == pid for r in d["reels"] for s in r["scenes"]))  # fmt: skip
        if used:
            raise StudioError("게시물·릴스·프로필에서 쓰는 사진이라 지울 수 없어요")
        d["photos"] = [p for p in d["photos"] if p["id"] != pid]
        _save(owner, d)
        from app.services.instagram import history

        history.drop_photo(owner, d, pid)


def _photo(owner: str, d: dict, pid) -> Image.Image:
    row = _find(d["photos"], pid, "사진")
    with Image.open(_dir(owner) / "photos" / f"{row['id']}.jpg") as im:
        return im.convert("RGB")


# ── 휴대폰 영상 ─────────────────────────────────────────────────────────
def add_video(owner: str, src, name: str = "", shop: str = "") -> dict:
    """올린 영상(열린 파일)을 받아 두고 준비 줄에 세운다. 준비가 끝나면 원본은 지운다."""
    rid = secrets.token_hex(6)
    raw = _dir(owner) / "videos" / f"{rid}.raw"

    def room() -> dict:
        d = _load(owner, shop)
        if len(d["videos"]) >= MAX_VIDEOS:
            raise StudioError(f"영상은 {MAX_VIDEOS}개까지 둘 수 있어요. 안 쓰는 영상을 지워 주세요")
        if owner != STARTER and d.get("usage_video", {}).get(now().date().isoformat(), 0) >= DAILY_VIDEOS:
            raise StudioError(f"영상은 하루 {DAILY_VIDEOS}개까지 올릴 수 있어요. 내일 다시 해 주세요")
        return d

    with _LOCK:
        room()
    head = src.read(12)
    if not clips.is_video(head):
        raise StudioError("MP4·MOV 영상만 올릴 수 있어요")
    try:
        raw.parent.mkdir(parents=True, exist_ok=True)
        with raw.open("wb") as f:
            f.write(head)
            shutil.copyfileobj(src, f, 1 << 20)
        if raw.stat().st_size > MAX_VIDEO_BYTES:
            raise StudioError(
                f"영상은 {MAX_VIDEO_BYTES // 1_000_000}MB 이하로 올려 주세요. 휴대폰에서 필요한 부분만 잘라 주세요"
            )
        try:
            clips.check(raw)
        except clips.ClipError as e:
            raise StudioError(str(e)) from None
        except subprocess.TimeoutExpired:
            raise StudioError("영상을 읽지 못했어요. 다른 영상으로 해 주세요") from None
        with _LOCK:
            d = room()
            row = {"id": rid, "name": _txt(name, 80), "status": "making", "error": ""}
            d["videos"].insert(0, row)
            today = now().date().isoformat()
            d["usage_video"] = {today: d.get("usage_video", {}).get(today, 0) + 1}
            _BUSY.add(rid)
            try:
                _save(owner, d)
            except OSError:
                _BUSY.discard(rid)
                raise
    except BaseException:
        raw.unlink(missing_ok=True)
        raise
    _POOL.submit(_prepare, owner, rid)
    return dict(row)


def _prepare(owner: str, rid: str, src: str = "", edits: dict | None = None) -> None:
    """src: 이미 올린 영상을 고칠 때 그 번호"""
    base = _dir(owner) / "videos"
    got: dict = {}
    try:
        got = {
            **clips.prepare(
                base / (f"{src}.mp4" if src else f"{rid}.raw"),
                base / f"{rid}.mp4",
                base / f"{rid}.small.mp4",
                base / f"{rid}.jpg",
                edits,
            ),
            "status": "done",
        }
    except clips.ClipError as e:
        got = {"status": "failed", "error": str(e)}
    except Exception:  # noqa: BLE001 — 뒤에서 도는 일이라 여기서 끝내고 화면에 알린다
        log.exception("영상 준비 실패 %s/%s", owner, rid)
        got = {"status": "failed", "error": "영상을 준비하지 못했어요. 지우고 다시 올려 주세요"}
    finally:
        (base / f"{rid}.raw").unlink(missing_ok=True)
        with _LOCK:
            try:
                d = _load(owner)
                for v in d["videos"]:
                    if v["id"] == rid:
                        v.update(got)
                        _save(owner, d)
            finally:
                _BUSY.discard(rid)


def delete_video(owner: str, vid: str) -> None:
    with _LOCK:
        d = _load(owner)
        _find(d["videos"], vid, "영상")
        if vid in _BUSY or any(v["id"] in _BUSY and v.get("from") == vid for v in d["videos"]):
            raise StudioError("준비하는 중에는 지울 수 없어요")
        if any(s.get("video") == vid for r in d["reels"] for s in r["scenes"]):
            raise StudioError("릴스에서 쓰는 영상이라 지울 수 없어요")
        d["videos"] = [v for v in d["videos"] if v["id"] != vid]
        _save(owner, d)
        for ext in ("raw", "mp4", "small.mp4", "jpg"):
            (_dir(owner) / "videos" / f"{vid}.{ext}").unlink(missing_ok=True)


# ── 말로 고치기 · AI 로 그리기 ─────────────────────────────────────────
def _source(owner: str, d: dict, data: dict) -> Image.Image:
    """고칠 사진, 또는 고칠 영상의 첫 그림"""
    if not data.get("video"):
        return _photo(owner, d, data.get("photo"))
    v = _find(d["videos"], data["video"], "영상")
    if v["status"] != "done":
        raise StudioError("아직 준비 중인 영상이에요. 준비가 끝난 뒤 눌러 주세요")
    with Image.open(_dir(owner) / "videos" / f"{v['id']}.jpg") as im:
        return im.convert("RGB")


def fix_preview(owner: str, data: dict) -> bytes:
    from app.services.instagram import retouch

    with _LOCK:
        im = _source(owner, _load(owner), data)
    im.thumbnail((1000, 1000), Image.Resampling.LANCZOS)
    return cards.jpeg(retouch.photo(im, data.get("edits")), 85)


def fix_save(owner: str, data: dict) -> dict:
    """고친 것을 새 사진·새 영상으로. 원본은 그대로 둔다."""
    from app.services.instagram import retouch

    edits = retouch.clean(data.get("edits"))
    if edits == retouch.BLANK:
        raise StudioError("아직 고친 것이 없어요. 어떻게 고칠지 적어 주세요")
    with _LOCK:
        d = _load(owner)
        im = _source(owner, d, data)
        if not data.get("video"):
            old = _find(d["photos"], data.get("photo"), "사진")
            im = retouch.photo(im, edits)
            if min(im.size) < 400:
                raise StudioError("자르면 사진이 너무 작아져요. 다른 비율로 해 주세요")
            row = _add_photo(owner, d, im, f"고친 {old['name']}", ai=bool(old.get("ai")))
            _save(owner, d)
            return {"photo": row}
        old = _find(d["videos"], data["video"], "영상")
        if len(d["videos"]) >= MAX_VIDEOS:
            raise StudioError(f"영상은 {MAX_VIDEOS}개까지 둘 수 있어요. 안 쓰는 영상을 지워 주세요")
        today = now().date().isoformat()
        used = d.get("usage_video", {}).get(today, 0)
        if owner != STARTER and used >= DAILY_VIDEOS:
            raise StudioError(f"영상은 하루 {DAILY_VIDEOS}개까지 만들 수 있어요. 내일 다시 해 주세요")
        row = {"id": secrets.token_hex(6), "name": _txt(f"고친 {old['name']}", 80), "status": "making", "error": "", "from": old["id"]}  # fmt: skip
        d["videos"].insert(0, row)
        d["usage_video"] = {today: used + 1}
        _BUSY.add(row["id"])
        try:
            _save(owner, d)
        except OSError:
            _BUSY.discard(row["id"])
            raise
        out = dict(row)
    _POOL.submit(_prepare, owner, out["id"], old["id"], edits)
    return {"video": out}


def draw(owner: str, data: dict) -> dict:
    """글로 새 사진을 그리거나(photo 없음) 가진 사진을 고친다 — drawing.py 의 엔진이 연결되어 있을 때만"""
    from app.services.instagram import drawing

    prompt = _txt(data.get("prompt"), 1000, lines=True)
    if not prompt:
        raise StudioError("어떤 사진을 원하는지 적어 주세요")
    if not drawing.ready()["edit" if data.get("photo") else "make"]:
        raise StudioError("사진 AI가 아직 연결되지 않았어요")
    with _LOCK:
        d = _load(owner)
        photo = _find(d["photos"], data["photo"], "사진")["id"] if data.get("photo") else None
        if len(d["photos"]) >= MAX_PHOTOS:
            raise StudioError(f"사진은 {MAX_PHOTOS}장까지 둘 수 있어요. 안 쓰는 사진을 지워 주세요")
        if any(r["id"] in _BUSY for r in d["drawings"]):
            raise StudioError("지금 그리고 있는 사진이 있어요. 끝난 뒤 다시 눌러 주세요")
        today = now().date().isoformat()
        used = d.get("usage_draw", {}).get(today, 0)
        if owner != STARTER and used >= DAILY_DRAWINGS:
            raise StudioError(f"AI 사진은 하루 {DAILY_DRAWINGS}장까지 만들 수 있어요. 내일 다시 해 주세요")
        row = {"id": secrets.token_hex(6), "prompt": prompt, "photo": photo, "status": "making", "error": "", "result": ""}  # fmt: skip
        d["drawings"] = [row, *d["drawings"]][:KEEP_DRAWINGS]
        d["usage_draw"] = {today: used + 1}
        _BUSY.add(row["id"])
        try:
            _save(owner, d)
        except OSError:
            _BUSY.discard(row["id"])
            raise
        out = dict(row)
    _POOL.submit(_draw, owner, out)
    return {"drawing": out}


def _draw(owner: str, job: dict) -> None:
    from app.services.instagram import drawing

    im, got = None, {"status": "done", "error": ""}
    try:
        raw = (_dir(owner) / "photos" / f"{job['photo']}.jpg").read_bytes() if job["photo"] else None
        im = drawing.draw(job["prompt"], raw)
    except drawing.DrawError as e:
        got = {"status": "failed", "error": str(e)}
    except Exception:  # noqa: BLE001 — 뒤에서 도는 일이라 여기서 끝내고 화면에 알린다
        log.exception("AI 사진 실패 %s/%s", owner, job["id"])
        got = {"status": "failed", "error": "그림을 만들지 못했어요. 다시 부탁해 주세요"}
    with _LOCK:
        try:
            d = _load(owner)
            if im is not None:
                try:
                    got["result"] = _add_photo(owner, d, im, f"AI 사진: {job['prompt'][:40]}", ai=True)["id"]
                except StudioError as e:
                    got = {"status": "failed", "error": str(e)}
            for r in d["drawings"]:
                if r["id"] == job["id"]:
                    r.update(got)
            _save(owner, d)
        finally:
            _BUSY.discard(job["id"])


def uses_ai(d: dict, row: dict) -> bool:
    """AI 로 그린 사진이 들어 있나 — 올릴 때 인스타그램의 AI 표시를 켠다"""
    ids = {row.get("photo"), *row.get("more", []), *(s.get("photo") for s in row.get("scenes", []))}
    return any(p.get("ai") and p["id"] in ids for p in d["photos"])


# ── 메인 화면(프로필) ───────────────────────────────────────────────────
def _avatar(owner: str, d: dict) -> Image.Image:
    a = d["profile"]["avatar"]
    return cards.avatar(a, _photo(owner, d, a["photo"]) if a.get("style") == "photo" else None)


def _color(v, default: str = "green") -> str:
    return v if v in cards.COLORS else default


def save_profile(owner: str, raw: dict, shop: str = "") -> dict:
    with _LOCK:
        d = _load(owner, shop)
        a = raw.get("avatar") if isinstance(raw.get("avatar"), dict) else {}
        style = a.get("style")
        if style == "photo":
            avatar = {
                "style": "photo",
                "photo": _find(d["photos"], a.get("photo"), "사진")["id"],
                "color": _color(a.get("color")),
            }
        elif style == "mark" and owner == STARTER:
            avatar = {"style": "mark", "color": _color(a.get("color"))}
        else:
            avatar = {
                "style": "letter",
                "letter": cards.plain(_txt(a.get("letter"), 4)) or "가게",
                "color": _color(a.get("color")),
            }
        username = _txt(raw.get("username"), 30).lstrip("@").lower()
        if username and not re.fullmatch(r"[a-z0-9._]{1,30}", username):
            raise StudioError("인스타그램 아이디는 영문·숫자·마침표·밑줄만 쓸 수 있어요")
        bio = _txt(raw.get("bio"), 1000, lines=True)
        if len(bio) > 150:
            raise StudioError(f"소개글은 150자까지예요 (지금 {len(bio)}자)")
        link = _txt(raw.get("link"), 300)
        if link and not re.fullmatch(r"https?://[^\s\"'<>]+", link):
            raise StudioError("링크는 https:// 로 시작하게 적어 주세요")
        hs = [{"name": _txt(h.get("name"), 15) or cards.ICONS[h["icon"]], "icon": h["icon"], "color": _color(h.get("color"))}
              for h in (raw.get("highlights") or []) if isinstance(h, dict) and h.get("icon") in cards.ICONS][:MAX_HIGHLIGHTS]  # fmt: skip
        old = d["profile"]["username"]
        d["profile"] = {
            "username": username,
            "name": _txt(raw.get("name"), 64),
            "bio": bio,
            "link": link,
            "avatar": avatar,
            "highlights": hs,
        }
        if old != username:  # 색 바탕 게시물 아래에 아이디가 들어간다
            for p in d["posts"]:
                if p["kind"] not in ("raw", "photo"):
                    draw_post(owner, d, p)
                    p["v"] = _next_v(d)
        _commit(owner, d, "메인 화면을 고쳤어요")
        _save(owner, d)
        return {"profile": d["profile"], "warnings": _warnings(d["profile"]["name"], bio)}


# ── 게시물 ──────────────────────────────────────────────────────────────
def _post_spec(d: dict, raw: dict) -> dict:
    kind = raw.get("kind")
    if kind not in ("raw", "photo", "color", "chat"):
        raise StudioError("게시물 모양을 골라 주세요")
    s = {"kind": kind, "color": _color(raw.get("color")), "small": _txt(raw.get("small"), 40), "big": _txt(raw.get("big"), 60, lines=True),
         "caption": _txt(raw.get("caption"), 2200, lines=True), "photo": None, "lines": [], "more": []}  # fmt: skip
    s["more"] = [_find(d["photos"], x, "사진")["id"] for x in (raw.get("more") or [])[:MAX_SLIDES]]
    if len(s["more"]) >= MAX_SLIDES:
        raise StudioError(f"한 게시물에는 {MAX_SLIDES}장까지 넣을 수 있어요")
    if kind in ("raw", "photo"):
        if not raw.get("photo"):
            raise StudioError("사진을 먼저 올리고 골라 주세요")
        s["photo"] = _find(d["photos"], raw.get("photo"), "사진")["id"]
        for k in ("cx", "cy"):
            try:
                s[k] = min(1.0, max(0.0, float(raw.get(k, 0.5))))
            except TypeError, ValueError:
                s[k] = 0.5
        if kind == "raw":  # 그림에 글을 얹지 않는다
            s["small"] = s["big"] = ""
    elif not cards.plain(s["big"]):
        raise StudioError("큰 글을 적어 주세요")
    if kind == "chat":
        s["lines"] = [x for x in (_txt(v, 60) for v in (raw.get("lines") or [])[:4]) if x]
        if not s["lines"]:
            raise StudioError("대화를 한 줄 이상 적어 주세요")
    return s


def _render(owner: str, d: dict, spec: dict) -> Image.Image:
    return cards.post(spec, _photo(owner, d, spec["photo"]) if spec["kind"] in ("raw", "photo") else None,
                      footer=d["profile"]["username"], brand=owner == STARTER)  # fmt: skip


def post_files(owner: str, row: dict) -> list[Path]:
    """첫 장, 그다음 장들"""
    base = _dir(owner) / "posts"
    return [base / f"{row['id']}.jpg", *(base / f"{row['id']}_{n}.jpg" for n in range(2, len(row.get("more", [])) + 2))]


def draw_post(owner: str, d: dict, row: dict) -> None:
    """게시물 그림을 파일로. 뒤에 붙는 사진은 첫 장과 같은 크기로 자른다(인스타그램도 첫 장에 맞춰 자른다)."""
    first = _render(owner, d, row)
    files = post_files(owner, row)
    _put(files[0], cards.jpeg(first))
    for f, pid in zip(files[1:], row.get("more", []), strict=True):
        _put(f, cards.jpeg(cards.cover(_photo(owner, d, pid), first.size)))
    for old in (_dir(owner) / "posts").glob(f"{row['id']}_*.jpg"):
        if old not in files:
            old.unlink(missing_ok=True)


def preview_post(owner: str, raw: dict, shop: str = "") -> bytes:
    with _LOCK:
        d = _load(owner, shop)
        spec = _post_spec(d, raw)
        im = _render(owner, d, spec)
    return cards.jpeg(im.resize((540, round(im.height / 2)), Image.Resampling.LANCZOS), 85)


def save_post(owner: str, raw: dict, pid: str | None = None, shop: str = "") -> dict:
    with _LOCK:
        d = _load(owner, shop)
        spec = _post_spec(d, raw)
        if pid:
            row = _find(d["posts"], pid, "게시물")
            v = _next_v(d)
            row.clear()
            row.update(spec, id=pid, v=v)
        else:
            if len(d["posts"]) >= MAX_POSTS:
                raise StudioError(f"게시물은 {MAX_POSTS}개까지 둘 수 있어요. 안 쓰는 것을 지워 주세요")
            row = {**spec, "id": secrets.token_hex(6), "v": 0}
            d["posts"].insert(0, row)
        draw_post(owner, d, row)
        _commit(owner, d, f"‘{_label(row)}’ 게시물을 {'고쳤어요' if pid else '만들었어요'}")
        _save(owner, d)
    return {"post": row, "warnings": _warnings(row["small"], row["big"], *row["lines"], row["caption"])}


def delete_post(owner: str, pid: str) -> None:
    with _LOCK:
        d = _load(owner)
        gone = _find(d["posts"], pid, "게시물")
        d["posts"] = [p for p in d["posts"] if p["id"] != pid]
        _commit(owner, d, f"‘{_label(gone)}’ 게시물을 지웠어요")
        _save(owner, d)
        for f in post_files(owner, gone):
            f.unlink(missing_ok=True)


def move_post(owner: str, pid: str, step: int) -> list[str]:
    """step -1: 앞으로(왼쪽 위로), +1: 뒤로"""
    with _LOCK:
        d = _load(owner)
        i = d["posts"].index(_find(d["posts"], pid, "게시물"))
        j = min(max(i + (1 if step > 0 else -1), 0), len(d["posts"]) - 1)
        d["posts"].insert(j, d["posts"].pop(i))
        _commit(owner, d, "게시물 순서를 바꿨어요")
        _save(owner, d)
        return [p["id"] for p in d["posts"]]


def load_starter(owner: str) -> None:
    """trendguide 첫 화면 초안(게시물 9장) — 게시물이 하나도 없을 때만."""
    if owner != STARTER:
        raise StudioError("이 계정에는 준비된 초안이 없어요")
    src = json.loads((Path(__file__).with_name("starter.json")).read_text(encoding="utf-8"))
    with _LOCK:
        d = _load(owner)
        if d["posts"]:
            raise StudioError("이미 만든 게시물이 있어 초안을 넣지 않았어요")
        d["profile"] = src["profile"]
        ids = {}
        for p in src["posts"]:
            if n := p.get("photo"):
                with Image.open(cards.ASSETS / "starter" / f"{n}.jpg") as im:
                    ids[n] = _add_photo(owner, d, im.convert("RGB"), n)["id"]
        for p in src["posts"]:
            row = {**_post_spec(d, {**p, "photo": ids.get(p.get("photo"))}), "id": secrets.token_hex(6), "v": 0}
            _put(_dir(owner) / "posts" / f"{row['id']}.jpg", cards.jpeg(_render(owner, d, row)))
            d["posts"].append(row)
        _commit(owner, d, "준비된 초안 9장을 불러왔어요")
        _save(owner, d)


def bundle(owner: str) -> bytes:
    """올릴 그림과 글을 한 묶음으로. 번호 순서대로 올리면 화면의 배치와 같아진다."""
    with _LOCK:
        d = _load(owner)
        if not d["posts"] and not d["profile"]["highlights"]:
            raise StudioError("아직 만든 것이 없어요")
        pr, b = d["profile"], io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("프로필사진.jpg", cards.jpeg(_avatar(owner, d)))
            for i, h in enumerate(pr["highlights"], 1):
                z.writestr(
                    f"하이라이트표지/{i}_{re.sub(r'[^0-9A-Za-z가-힣]', '', h['name'])}.jpg",
                    cards.jpeg(cards.highlight(h["icon"], h["color"])),
                )
            text = [
                f"이름: {pr['name']}",
                f"링크: {pr['link']}",
                "소개글:",
                pr["bio"],
                "",
                "1번부터 차례로 올려 주세요.",
                "",
            ]
            for n, p in enumerate(reversed(d["posts"]), 1):
                for i, f in enumerate(post_files(owner, p), 1):
                    z.write(f, f"게시물/{n:02d}{f'_{i}' if i > 1 else ''}.jpg")
                text += [f"── {n:02d}.jpg ──", p["caption"], ""]
            z.writestr("올릴글.txt", "\ufeff" + "\n".join(text))
    return b.getvalue()


# ── 릴스 ────────────────────────────────────────────────────────────────
def _num(v, default: float, low: float, high: float) -> float:
    try:
        x = float(default if v is None else v)
    except TypeError, ValueError:
        return default
    return min(high, max(low, x)) if x == x else default


def _video_scene(d: dict, s: dict) -> dict:
    v = _find(d["videos"], s["video"], "영상")
    if v["status"] != "done":
        raise StudioError("아직 준비 중인 영상이 있어요. 준비가 끝난 뒤 눌러 주세요")
    start = round(_num(s.get("start"), 0.0, 0.0, max(0.0, v["sec"] - 1.5)), 1)
    return {
        "video": v["id"],
        "text": _txt(s.get("text"), 60, lines=True),
        "start": start,
        "sec": round(_num(s.get("sec"), 3.0, 1.5, max(1.5, v["sec"] - start)), 1),
        "whole": s.get("whole") is True,
        "sound": s.get("sound") is True and v["sound"],
    }


def _reel_spec(d: dict, raw: dict) -> dict:
    scenes = []
    for s in (raw.get("scenes") or [])[: MAX_SCENES + 1]:
        if not isinstance(s, dict):
            continue
        if s.get("video"):
            scenes.append(_video_scene(d, s))
            continue
        scenes.append(
            {
                "photo": _find(d["photos"], s.get("photo"), "사진")["id"],
                "text": _txt(s.get("text"), 60, lines=True),
                "sec": _num(s.get("sec"), 3.0, 1.5, 8.0),
            }
        )
    if not scenes:
        raise StudioError("사진이나 영상을 하나 이상 골라 주세요")
    if len(scenes) > MAX_SCENES:
        raise StudioError(f"장면은 {MAX_SCENES}개까지예요")
    total = round(sum(s["sec"] for s in scenes), 1)
    if total > MAX_SECONDS:
        raise StudioError(
            f"릴스는 {MAX_SECONDS}초까지 만들 수 있어요. 지금 {total:g}초라 {round(total - MAX_SECONDS, 1):g}초를 줄여야 해요. "
            "덜 중요한 장면을 빼거나 긴 장면을 짧게 해 이야기를 줄여 주세요"
        )
    from app.services.instagram import bgm

    song = bgm.clean(raw.get("song")) if raw.get("music") else None
    m = song["mood"] if song else raw.get("music") or ""
    return {"title": _txt(raw.get("title"), 40) or "이름 없는 릴스", "scenes": scenes, "music": m if m in music.KINDS else "",
            "song": song, "talk": [_txt(x, 200) for x in (raw.get("talk") or [])[-8:] if isinstance(x, str)],  # 어떤 말로 부탁한 곡인지
            "plan": _txt(raw.get("plan"), 20),  # 어느 기획에서 왔는지
            "caption": _txt(raw.get("caption"), 2200, lines=True), "seconds": total}  # fmt: skip


def make_reel(owner: str, raw: dict, rid: str | None = None, shop: str = "") -> dict:
    """저장하고 만들기 줄에 세운다."""
    with _LOCK:
        d = _load(owner, shop)
        spec = _reel_spec(d, raw)
        today = now().date().isoformat()
        used = d["usage"].get(today, 0)
        if owner != STARTER and used >= DAILY_REELS:
            raise StudioError(f"릴스는 하루 {DAILY_REELS}개까지 만들 수 있어요. 내일 다시 해 주세요")
        if any(r["id"] in _BUSY for r in d["reels"]):
            raise StudioError("지금 만들고 있는 릴스가 있어요. 끝난 뒤 다시 눌러 주세요")
        if rid:
            row = _find(d["reels"], rid, "릴스")
            v = row.get("v", 0) + 1
            row.clear()
        else:
            if len(d["reels"]) >= MAX_REELS:
                raise StudioError(f"릴스는 {MAX_REELS}개까지 둘 수 있어요. 안 쓰는 것을 지워 주세요")
            row, v = {}, 0
            d["reels"].insert(0, row)
        row.update(spec, id=rid or secrets.token_hex(6), v=v, status="making", error="", made_at="")
        d["usage"] = {today: used + 1}
        _BUSY.add(row["id"])
        try:
            _save(owner, d)
        except OSError:
            _BUSY.discard(row["id"])
            raise
        out = dict(row)
    _POOL.submit(_run, owner, row["id"])
    return {"reel": out, "warnings": _warnings(out["caption"], *(s["text"] for s in out["scenes"]))}


def _run(owner: str, rid: str) -> None:
    error = ""
    base = _dir(owner)
    job_file = base / "reels" / f"{rid}.json"
    try:
        with _LOCK:
            row = next((r for r in _load(owner)["reels"] if r["id"] == rid), None)
        if row is None:
            return
        job = {"scenes": [{**s, "video": str((base / "videos" / f"{s['video']}.mp4").resolve())} if s.get("video")
                          else {**s, "photo": str((base / "photos" / f"{s['photo']}.jpg").resolve())} for s in row["scenes"]],
               "music": row["music"], "song": row.get("song"), "out": str((base / "reels" / f"{rid}.mp4").resolve()), "cover": str((base / "reels" / f"{rid}.jpg").resolve())}  # fmt: skip
        _put(job_file, json.dumps(job, ensure_ascii=False).encode())
        r = subprocess.run([sys.executable, "-m", "app.services.instagram.reels", str(job_file.resolve())], cwd=ROOT,
                           capture_output=True, text=True, timeout=MAKE_TIMEOUT)  # fmt: skip
        if r.returncode != 0:
            log.error("릴스 만들기 실패 %s/%s: %s", owner, rid, (r.stderr or "")[-600:])
            error = "영상을 만들지 못했어요. 다시 만들어 주세요"
    except subprocess.TimeoutExpired:
        error = "너무 오래 걸려 멈췄어요. 장면을 줄여 다시 만들어 주세요"
    except Exception:  # noqa: BLE001 — 뒤에서 도는 일이라 여기서 끝내고 화면에 알린다
        log.exception("릴스 만들기 실패 %s/%s", owner, rid)
        error = "영상을 만들지 못했어요. 다시 만들어 주세요"
    finally:
        job_file.unlink(missing_ok=True)
        with _LOCK:
            try:
                d = _load(owner)
                for r in d["reels"]:
                    if r["id"] == rid:
                        r.update(
                            status="failed" if error else "done",
                            error=error,
                            made_at=now().isoformat(timespec="seconds"),
                        )
                        _save(owner, d)
            finally:
                _BUSY.discard(rid)


def delete_reel(owner: str, rid: str) -> None:
    with _LOCK:
        d = _load(owner)
        _find(d["reels"], rid, "릴스")
        if rid in _BUSY:
            raise StudioError("만드는 중에는 지울 수 없어요")
        d["reels"] = [r for r in d["reels"] if r["id"] != rid]
        _save(owner, d)
        for ext in ("mp4", "jpg"):
            (_dir(owner) / "reels" / f"{rid}.{ext}").unlink(missing_ok=True)


@lru_cache(maxsize=16)
def _sample(song: str) -> bytes:
    """들어 보기 — 15초. 릴스에 들어가는 곡의 앞부분과 같다."""
    spec = json.loads(song)
    with tempfile.TemporaryDirectory() as t:
        music.write_wav(spec["mood"], 15, Path(t) / "s.wav", spec)
        return (Path(t) / "s.wav").read_bytes()


def _music(b: dict) -> bytes:
    from app.services.instagram import bgm

    data = b.get("data") if isinstance(b.get("data"), dict) else {}
    song = bgm.clean(data.get("song"))
    if song is None:
        raise StudioError("그 음악을 찾지 못했어요")
    return _sample(json.dumps(song, sort_keys=True))


# ── 화면이 부르는 일 (관리자·셀러 공용) ─────────────────────────────────
def act(owner: str, action: str, b: dict, shop: str = "") -> dict:
    rid = b.get("id") if isinstance(b.get("id"), str) else None
    data = b.get("data") if isinstance(b.get("data"), dict) else {}
    out: dict = {}
    from app.services.instagram import bgm, history, plans, publish

    if action in ("profile", "post", "post-delete", "post-move"):
        with _LOCK:
            d = _load(owner, shop)
            if not d.get("versions"):
                history.baseline(owner, d)
                if d.get("versions"):
                    _save(owner, d)
    if action == "state":
        pass
    elif action == "connect":
        publish.connect(owner, data.get("token"), data.get("agree"))
    elif action == "agree":
        publish.agree(owner, data.get("version"))
    elif action == "disconnect":
        publish.disconnect(owner)
    elif action == "send":
        out = {
            "count": publish.send(
                owner,
                data.get("items") if isinstance(data.get("items"), list) else [],
                data.get("start") or "",
                data.get("every") or 0,
            )
        }
    elif action == "send-cancel":
        publish.cancel(owner, rid)
    elif action == "send-at":
        publish.move(owner, rid, data.get("at"))
    elif action == "restore":
        history.restore(owner, rid)
    elif action == "version-name":
        history.name(owner, rid, data.get("name"))
    elif action == "profile":
        out = {"warnings": save_profile(owner, data, shop)["warnings"]}
    elif action == "post":
        out = save_post(owner, data, rid, shop)
    elif action == "post-delete":
        delete_post(owner, rid or "")
    elif action == "post-move":
        move_post(owner, rid or "", 1 if data.get("step") == 1 else -1)
    elif action == "photo-delete":
        delete_photo(owner, rid or "")
    elif action == "video-delete":
        delete_video(owner, rid or "")
    elif action == "starter":
        load_starter(owner)
    elif action == "reel":
        out = make_reel(owner, data, rid, shop)
    elif action == "plan":
        out = plans.save(owner, data, rid, shop)
    elif action == "draft":
        out = plans.draft(owner, data)
    elif action == "bgm":
        out = {"bgm": bgm.ask(data.get("text"), data.get("song"))}
    elif action == "fix":
        from app.services.instagram import retouch

        out = {"fix": retouch.ask(data.get("text"), data.get("edits"))}
    elif action == "fix-save":
        out = fix_save(owner, data)
    elif action == "draw":
        out = draw(owner, data)
    elif action == "plan-delete":
        plans.delete(owner, rid or "")
    elif action == "reel-delete":
        delete_reel(owner, rid or "")
    else:
        raise StudioError("알 수 없는 요청이에요")
    return {**out, "state": state(owner, shop)}


def todo(owner: str) -> dict:
    """가게 첫 화면에 보일 숫자 — 다 만들었는데 아직 올리지 않은 릴스, 올리다 멈춘 것, 올릴 차례를 기다리는 것."""
    s = state(owner)
    sent = {o["ref"] for o in s["outbox"] if o["kind"] == "reel"}
    return {
        "ready": [
            {"id": r["id"], "title": r["title"]} for r in s["reels"] if r["status"] == "done" and r["id"] not in sent
        ],
        "failed": sum(o["status"] in ("failed", "unsure") for o in s["outbox"]),
        "waiting": sum(o["status"] == "waiting" for o in s["outbox"]),
        "made": len(s["posts"]) + len(s["reels"]),
    }


def file(owner: str, kind: str, b: dict, shop: str = "") -> tuple[bytes, str]:
    if kind == "version":
        from app.services.instagram import history

        return history.sheet(owner, b.get("id")), "image/jpeg"
    if kind == "zip":
        return bundle(owner), "application/zip"
    if kind == "preview":
        return preview_post(owner, b.get("data") if isinstance(b.get("data"), dict) else {}, shop), "image/jpeg"
    if kind == "fix":
        return fix_preview(owner, b.get("data") if isinstance(b.get("data"), dict) else {}), "image/jpeg"
    if kind == "music":
        return _music(b), "audio/wav"
    return media(owner, kind, str(b.get("id") or ""), shop)
