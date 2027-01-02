"""인스타그램에 올리기 (2026-12-29) — 계정 연결, 한 번에 올리기, 예약.

사용자: '셀러들도 자신의 백오피스에 api 키를 받아서 입력하면 자신의 인스타그램을 한번에 업데이트'.

* **열쇠는 계정 주인이 메타에서 직접 만들어 붙여 넣는다.** 암호화해 보관하고 화면·기록·답에 다시 내보내지 않는다.
  60일짜리라 서버가 일주일마다 늘린다. 연결을 끊으면 지운다.
* **사람이 '올리기'를 누른 것만 올린다.** 누른 순간의 그림과 글을 따로 떠 두어, 뒤에 고쳐도 확인한 그대로 올라간다.
* 인스타그램이 파일을 가져갈 수 있게, 올리는 동안만 열리는 주소(/ig/…)를 준다. 이 로그인 방식은 파일을 직접 보내지 못한다.
* 올라갔는지 모를 때는 다시 올리지 않는다(같은 게시물이 두 번 올라가는 일을 막는다).
* **셀러는 열쇠를 맡기기 전에 위탁 동의를 한다**(메타 플랫폼 약관 5.a·6.a — 열쇠는 서면으로 약속한 서비스 업체와만 나눈다).
  동의가 없거나 안내문이 바뀌면 올리기와 열쇠 늘리기를 멈춘다. 관리자는 자기 계정이라 동의를 받지 않는다.
* **키는 두 가지다**(메타 문서 2026-10 확인). 새로 만든 앱은 '통합 로그인' 키만 받을 수 있고 graph.facebook.com 을 쓴다.
  예전 앱의 'Instagram 로그인' 키는 graph.instagram.com 을 쓴다. 어느 쪽인지 모양으로 짐작하지 않고 차례로 물어본다.
* 이 파일만 바깥(graph.instagram.com · graph.facebook.com)과 이야기한다.
문서: https://developers.facebook.com/docs/instagram-platform/content-publishing/
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests
from cryptography.fernet import InvalidToken
from PIL import Image, ImageOps

from app.services.instagram import cards, studio
from app.services.instagram.studio import StudioError, now

log = logging.getLogger(__name__)
API = "https://graph.instagram.com/v26.0"
UNIFIED = "https://graph.facebook.com/v26.0"
TOKEN_RE = re.compile(r"[A-Za-z0-9_\-|.]{40,600}")
WAITS = (3, 10, 20, 30, 60, 60, 60, 60)  # 인스타그램이 파일을 받아 가는 동안 — 문서 권장은 5분까지
DAILY, MAX_WAITING, LATE = 50, 60, timedelta(hours=3)
LINK_SECONDS = 7200
OPEN = ("waiting", "sending")
# 글을 바꾸면 날짜도 바꾼다 — 셀러가 다시 읽고 동의한다. 지난 글은 지우지 말고 옛 날짜로 남긴다(무엇에 동의했는지 보일 수 있게)
AGREE_VERSION = "2026-12-29"
AGREE_TEXTS = {
    "2026-12-29": (
        "맡기는 일: 내가 고른 게시물과 릴스를 내 인스타그램 계정에 올리는 일, 연결이 끊기지 않게 열쇠 기간을 늘리는 일",
        "맡기는 것: 내가 메타에서 만든 열쇠, 인스타그램 계정 번호와 아이디, 올린 게시물의 주소",
        "운영사는 내가 시킨 일에만 써요. 운영사의 다른 목적이나 다른 셀러를 위해 쓰지 않아요",
        "열쇠는 암호화해 운영사 서버에 두고 다른 업체에 넘기지 않아요. 다른 업체에 맡겨야 하면 같은 약속을 서면으로 받고 먼저 알려요",
        "연결을 끊으면 동의도 끝나요. 열쇠, 계정 번호와 아이디, 올린 게시물의 주소를 바로 지워요(게시물 주소는 서버 백업에서도 2주쯤 뒤 지워져요). 동의한 날과 끝난 날, 올린 기록의 제목과 날짜는 남아요",
        "앱과 열쇠의 주인은 나예요. 메타가 물으면 이 동의 내용을 보여 줄 수 있어요",
        "동의하지 않아도 파일을 받아 직접 올릴 수 있어요",
    )
}
_WAKE = threading.Event()
_started = False


class ApiError(Exception):
    def __init__(self, text: str, *, sure: bool = True, code=None):
        super().__init__(text)
        self.code = code
        self.sure = sure  # 올라가지 않은 것이 확실한가


# ── 메타와 주고받기 ─────────────────────────────────────────────────────
def _call(method: str, path: str, token: str, api: str = API, **params) -> dict:
    """주소나 오류 내용에 열쇠가 들어갈 수 있어 원래 오류는 기록하지 않는다."""
    params["access_token"] = token
    url = path if path.startswith("https://") else f"{api}/{path}"
    try:
        r = requests.request(
            method,
            url,
            timeout=30,
            allow_redirects=False,
            **({"params": params} if method == "GET" else {"data": params}),
        )
        j = r.json()
    except requests.RequestException, ValueError:
        raise ApiError("인스타그램에 연결하지 못했어요. 잠시 뒤 다시 해 주세요", sure=False) from None
    err = j.get("error") if isinstance(j, dict) else None
    if r.status_code < 400 and isinstance(j, dict) and not err:
        return j
    err = err if isinstance(err, dict) else {}
    code, sub = err.get("code"), err.get("error_subcode")
    log.warning(
        "instagram api %s %s: http=%s code=%s sub=%s", method, path.split("?")[0][:60], r.status_code, code, sub
    )
    if code == 190:
        raise ApiError("인스타그램 연결이 끊겼어요. API 키를 새로 받아 다시 연결해 주세요", code=code)
    if code in (10, 200, 3) or (isinstance(code, int) and 200 <= code < 300):
        raise ApiError(
            "이 API 키에는 게시물을 올릴 권한이 없어요. API 키를 만들 때 content_publish 권한을 켜 주세요", code=code
        )
    if code in (4, 9, 17, 613):
        raise ApiError("인스타그램이 정한 하루 올리기 수를 넘었어요. 내일 다시 해 주세요")
    raise ApiError(studio._txt(err.get("error_user_msg"), 200) or "인스타그램이 받지 않았어요. 내용을 확인하고 다시 해 주세요",
                   sure=r.status_code < 500, code=code)  # fmt: skip


def _one(j: dict) -> dict:
    """문서에 따라 {…} 이거나 {"data": [{…}]} 로 온다"""
    data = j.get("data")
    return data[0] if isinstance(data, list) and data and isinstance(data[0], dict) else j


# ── 연결 ────────────────────────────────────────────────────────────────
def _fernet():
    from app.services.corpmall import store

    return store._fernet()


def _link_file(owner: str) -> Path:
    return studio._dir(owner) / "connect.json"


def _account(owner: str) -> dict | None:
    try:
        return json.loads(_link_file(owner).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except OSError, ValueError:
        log.error("instagram connect.json 읽기 실패: %s", owner)
        return None


def _write(owner: str, a: dict) -> None:
    p = _link_file(owner)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.touch(mode=0o600)
    tmp.write_text(json.dumps(a), encoding="utf-8")
    tmp.replace(p)


def _token(a: dict) -> str:
    try:
        return _fernet().decrypt(a["token"].encode()).decode()
    except InvalidToken:
        raise ApiError("저장한 API 키를 읽지 못했어요. 다시 연결해 주세요") from None


def _agreed(owner: str, d: dict) -> dict | None:
    """지금 살아 있는 위탁 동의 — 안내문이 바뀌면 다시 받는다"""
    last = (d.get("agree") or [None])[-1]
    return last if last and not last["ended_at"] and last["version"] == AGREE_VERSION else None


def _may(owner: str, d: dict) -> bool:
    return owner == studio.STARTER or _agreed(owner, d) is not None


def _in_use(owner: str) -> bool:
    """인스타그램을 멈췄거나 쓰지 않는 가게의 예약은 올리지 않는다. 확인할 수 없으면 올리지 않는다 (2026-12-29)."""
    if owner == studio.STARTER:
        return True
    from app.services.seller import services

    return services.usable(services.engine(), owner.removeprefix("s_"), services.INSTAGRAM)


def _add_agree(d: dict, version) -> None:
    if version != AGREE_VERSION:
        raise StudioError("위탁 동의 내용을 읽고 동의 칸을 눌러 주세요. 칸이 안 보이면 화면을 새로고침해 주세요")
    t = now().isoformat(timespec="seconds")
    for a in d.setdefault("agree", []):
        a["ended_at"] = a["ended_at"] or t
    d["agree"].append({"version": version, "at": t, "ended_at": ""})


def agree(owner: str, version) -> None:
    """이미 연결된 셀러가 (바뀐) 안내문에 동의한다"""
    with studio._LOCK:
        d = studio._load(owner)
        if not _may(owner, d):
            _add_agree(d, version)
            for o in d.get("outbox", []):
                if o["status"] == "waiting" and datetime.fromisoformat(o["at"]) < now():
                    _end(owner, o, "failed", "동의를 기다리는 동안 올릴 시각이 지났어요. 다시 골라 올려 주세요")
            studio._save(owner, d)
    _WAKE.set()


def _who(key: str) -> tuple[str, str, str]:
    """키의 주인 → (쓸 주소, 계정 번호, 아이디)"""
    try:
        me = _one(_call("GET", "me", key, fields="user_id,username,account_type"))
        got = (API, str(me.get("user_id") or ""), me.get("username"))
    except ApiError as e:
        if e.code != 190:
            raise
        try:
            rows = _call("GET", "me/assigned_instagram_accounts", key, UNIFIED, fields="id,username").get("data")
        except ApiError as e2:
            if not e2.sure:
                raise
            if e2.code == 190:
                raise ApiError(
                    "메타가 이 키를 알아보지 못했어요. ‘앱 시크릿 코드’가 아니라 ‘토큰 생성’에서 나온 값인지 보고, 처음부터 끝까지 다시 복사해 주세요"
                ) from None
            raise ApiError(
                "인스타그램용 키가 아니에요. ‘통합 로그인’ 설정 화면의 ‘토큰 생성’에서 받은 키를 넣어 주세요"
            ) from None
        rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
        if len(rows) > 1:
            raise ApiError(
                "이 키에 인스타그램 계정이 여러 개 들어 있어요. 올릴 계정 하나만 골라 키를 다시 만들어 주세요"
            ) from None
        got = (UNIFIED, str(rows[0].get("id") or ""), rows[0].get("username")) if rows else (UNIFIED, "", "")
    if not got[1].isdigit():
        raise ApiError(
            "이 키에 연결된 인스타그램 계정을 찾지 못했어요. 메타 화면에서 계정을 추가한 뒤 키를 다시 만들어 주세요"
        )
    return got


def _ends(key: str) -> str:
    """통합 로그인 키가 끝나는 날. 끝나지 않거나 알 수 없으면 빈 글 — 늘리는 방법이 따로 없다."""
    try:
        at = _one({"data": [_call("GET", "debug_token", key, UNIFIED, input_token=key).get("data")]}).get("expires_at")
        return datetime.fromtimestamp(int(at), studio.KST).isoformat(timespec="seconds") if at else ""
    except ApiError, TypeError, ValueError, OverflowError, OSError:
        return ""


def connect(owner: str, key, version="") -> None:
    if not _may(owner, studio._load(owner)) and version != AGREE_VERSION:
        _add_agree({}, version)  # 동의 전에는 열쇠를 메타에 보내 보지도 않는다
    key = re.sub(r"\s", "", str(key or ""))
    if not TOKEN_RE.fullmatch(key):
        raise StudioError(
            "API 키 모양이 아니에요. 메타 화면에서 ‘액세스 토큰’을 처음부터 끝까지 복사해 붙여 넣어 주세요"
        )
    t = now()
    try:
        api, uid, username = _who(key)
        _call("GET", f"{uid}/content_publishing_limit", key, api, fields="quota_usage")  # 올릴 권한이 있는 열쇠인지
        ends = _ends(key) if api == UNIFIED else (t + timedelta(days=60)).isoformat(timespec="seconds")
    except ApiError as e:
        raise StudioError(str(e)) from None
    a = {"token": _fernet().encrypt(key.encode()).decode(), "api": api, "user_id": uid, "username": studio._txt(username, 30),
         "connected_at": t.isoformat(timespec="seconds"), "expires_at": ends,
         "refresh_at": (t + timedelta(hours=25)).isoformat(timespec="seconds"), "problem": ""}  # fmt: skip
    with studio._LOCK:
        old = _account(owner)
        if old and old["user_id"] != uid and any(o["status"] in OPEN for o in studio._load(owner).get("outbox", [])):
            raise StudioError("기다리는 게시물이 있어 다른 계정으로 바꿀 수 없어요. 먼저 취소해 주세요")
        d = studio._load(owner)
        if not _may(owner, d):
            _add_agree(d, version)
            studio._save(owner, d)
        _write(owner, a)


def disconnect(owner: str) -> None:
    with studio._LOCK:
        d = studio._load(owner)
        if any(o["status"] == "sending" for o in d.get("outbox", [])):
            raise StudioError("지금 올리는 중이에요. 끝난 뒤 끊어 주세요")
        for o in d.get("outbox", []):
            if o["status"] == "waiting":
                _end(owner, o, "failed", "연결을 끊어 올리지 않았어요")
            if owner != studio.STARTER:  # 동의문의 약속 — 메타에서 받은 것은 남기지 않는다
                o["link"] = ""
        for a in d.get("agree", []):
            a["ended_at"] = a["ended_at"] or now().isoformat(timespec="seconds")
        studio._save(owner, d)
        _link_file(owner).unlink(missing_ok=True)


def refresh(owner: str) -> None:
    """60일짜리 열쇠를 늘린다. 실패해도 열쇠는 그대로 두고 다음 날 다시 해 본다.

    통합 로그인 키는 늘릴 수 없고 끝나는 날도 알 수 없는 때가 있어(debug_token code=100), 하루 한 번 살아 있는지만 본다."""
    a = _account(owner)
    if not a or datetime.fromisoformat(a["refresh_at"]) > now() or not _may(owner, studio._load(owner)):
        return
    t = now()
    if a.get("api") == UNIFIED:
        new = {"refresh_at": (t + timedelta(days=1)).isoformat(timespec="seconds")}
        try:
            _call("GET", f"{a['user_id']}/content_publishing_limit", _token(a), UNIFIED, fields="quota_usage")
            new["problem"] = ""
        except ApiError as e:
            if e.code == 190:
                new["problem"] = str(e)
        return _change(owner, a, new)
    try:
        j = _call("GET", "https://graph.instagram.com/refresh_access_token", _token(a), grant_type="ig_refresh_token")
        new = {"token": _fernet().encrypt(str(j["access_token"]).encode()).decode(), "problem": "",
               "expires_at": (t + timedelta(seconds=int(j.get("expires_in") or 5_000_000))).isoformat(timespec="seconds"),
               "refresh_at": (t + timedelta(days=7)).isoformat(timespec="seconds")}  # fmt: skip
    except (ApiError, KeyError, ValueError) as e:
        new = {
            "problem": str(e) if isinstance(e, ApiError) and e.sure else "",
            "refresh_at": (t + timedelta(days=1)).isoformat(timespec="seconds"),
        }
    _change(owner, a, new)


def _change(owner: str, a: dict, new: dict) -> None:
    with studio._LOCK:
        cur = _account(owner)
        if cur and cur["token"] == a["token"]:  # 그사이 끊거나 새로 연결했으면 손대지 않는다
            _write(owner, {**cur, **new})


def view(owner: str, d: dict) -> dict:
    a, ok = _account(owner), _agreed(owner, d)
    return {
        "agree": None if owner == studio.STARTER else {"on": bool(ok), "at": ok["at"] if ok else "", "version": AGREE_VERSION, "text": AGREE_TEXTS[AGREE_VERSION]},
        "account": a and {**{k: a[k] for k in ("username", "connected_at", "expires_at", "problem")}, "renews": a.get("api", API) == API},
        "outbox": [{k: o.get(k, "") for k in ("id", "kind", "ref", "v", "label", "status", "at", "error", "link", "done_at")} for o in d.get("outbox", [])],
    }  # fmt: skip


# ── 올리기 줄 ───────────────────────────────────────────────────────────
def _copy(owner: str, o: dict, part: str = "1") -> Path:
    """part: 몇 번째 장, 또는 cover(릴스 표지)"""
    name = o["id"] if part == "1" else f"{o['id']}_{part}"
    return studio._dir(owner) / "out" / f"{name}{'.mp4' if o['kind'] == 'reel' and part == '1' else '.jpg'}"


def _parts(o: dict) -> list[str]:
    return ["1", "cover"] if o["kind"] == "reel" else [str(n) for n in range(1, o.get("n", 1) + 1)]


def _drop(owner: str, o: dict) -> None:
    for part in _parts(o):
        _copy(owner, o, part).unlink(missing_ok=True)


def _end(owner: str, o: dict, status: str, error: str = "") -> None:
    o.update(status=status, error=error, done_at=now().isoformat(timespec="seconds"))
    _drop(owner, o)


def four_five(raw: bytes) -> bytes:
    """우리 그림은 메인 화면 칸과 같은 3:4 인데 API 는 4:5 부터 받는다 — 양옆을 조금 이어 준다(메인 화면에서는 가운데가 그대로 보인다)."""
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = im.size
    pad = (-(-h * 4 // 5) - w + 1) // 2
    if pad <= 0:
        return raw
    out = Image.new("RGB", (w + pad * 2, h))
    out.paste(im, (pad, 0))
    out.paste(ImageOps.mirror(im.crop((0, 0, pad, h))), (0, 0))
    out.paste(ImageOps.mirror(im.crop((w - pad, 0, w, h))), (w + pad, 0))
    return cards.jpeg(out, 92)


def _check_caption(t: str) -> None:
    if len(re.findall(r"(?<!\S)#\S|(?<=\S)#\w", t)) > 30:
        raise StudioError("해시태그는 한 게시물에 30개까지예요")
    if len(re.findall(r"@[\w.]+", t)) > 20:
        raise StudioError("@로 부르는 계정은 한 게시물에 20개까지예요")


def _when(v) -> datetime:
    try:
        at = datetime.fromisoformat(str(v))
    except ValueError:
        raise StudioError("올릴 날짜와 시각을 골라 주세요") from None
    t = now()
    at = at.replace(tzinfo=studio.KST) if at.tzinfo is None else at.astimezone(studio.KST)
    if at < t - timedelta(minutes=5):
        raise StudioError("이미 지난 시각이 있어요. 올릴 시각을 다시 골라 주세요")
    if at > t + timedelta(days=90):
        raise StudioError("예약은 지금부터 90일 안으로 골라 주세요")
    return max(t, at)


def move(owner: str, oid, at) -> None:
    """기다리는 것의 올릴 시각을 바꾼다"""
    t = _when(at)
    with studio._LOCK:
        d = studio._load(owner)
        o = studio._find(d.get("outbox", []), oid, "게시물")
        if o["status"] != "waiting":
            raise StudioError("기다리는 것만 시각을 바꿀 수 있어요")
        o["at"] = t.isoformat(timespec="seconds")
        studio._save(owner, d)
    _WAKE.set()


def send(owner: str, items, start="", every: int = 0) -> int:
    """고른 것을 순서대로 줄에 세운다. 하나마다 at(올릴 시각, 한국 시각)을 줄 수 있고, 없으면 start 부터 every 일마다."""
    items = [i for i in items or [] if isinstance(i, dict)][:MAX_WAITING]
    if not items:
        raise StudioError("올릴 것을 골라 주세요")
    t = now()
    if start:
        t = _when(start)
    times = [_when(i["at"]) if i.get("at") else None for i in items]
    every = every if every in (0, 1, 2, 3, 7) else 0
    with studio._LOCK:
        d = studio._load(owner)
        if not _account(owner):
            raise StudioError("먼저 인스타그램 계정을 연결해 주세요")
        if not _may(owner, d):
            raise StudioError("위탁 동의를 먼저 해 주세요")
        box = d.setdefault("outbox", [])
        if sum(o["status"] in OPEN for o in box) + len(items) > MAX_WAITING:
            raise StudioError(f"한 번에 {MAX_WAITING}개까지 기다리게 할 수 있어요")
        new: list[tuple[dict, bytes | Path]] = []
        for n, i in enumerate(items):
            kind = i.get("kind")
            if kind not in ("post", "reel"):
                raise StudioError("올릴 것을 골라 주세요")
            row = studio._find(
                d["posts" if kind == "post" else "reels"], i.get("id"), "게시물" if kind == "post" else "릴스"
            )
            v = row.get("v", 0)
            same = [o for o, _ in new] + [o for o in box if o["status"] in (*OPEN, "done", "unsure")]
            if any(o["ref"] == row["id"] and o["v"] == v for o in same):
                raise StudioError("이미 올렸거나 기다리는 것이 들어 있어요. 화면을 새로고침해 주세요")
            _check_caption(row["caption"])
            reel = studio._dir(owner) / "reels" / f"{row['id']}.mp4"
            srcs = studio.post_files(owner, row) if kind == "post" else [reel, reel.with_suffix(".jpg")]
            if kind == "reel":
                if row["status"] != "done":
                    raise StudioError("아직 완성되지 않은 릴스가 있어요")
                if row["seconds"] < 3:
                    raise StudioError("릴스는 3초 이상이어야 올릴 수 있어요")
            if not all(x.exists() for x in (srcs if kind == "post" else srcs[:1])):
                raise StudioError("파일이 없어요. 다시 만들어 주세요")
            label = (
                row["title"]
                if kind == "reel"
                else cards.plain(row["big"]).replace("\n", " ") or row["caption"].split("\n")[0] or "사진 게시물"
            )
            o = {"id": secrets.token_hex(8), "kind": kind, "ref": row["id"], "v": v, "label": label[:40], "caption": row["caption"],
                 "status": "waiting", "at": (times[n] or t + timedelta(days=every * n)).isoformat(timespec="seconds"), "error": "", "link": "", "done_at": "",
                 "n": len(srcs) if kind == "post" else 1, "ai": studio.uses_ai(d, row)}  # fmt: skip
            new.append((o, [four_five(x.read_bytes()) for x in srcs] if kind == "post" else srcs))
        for o, files in new:
            for part, what in zip(_parts(o), files, strict=True):
                to = _copy(owner, o, part)
                if isinstance(what, bytes):
                    studio._put(to, what)
                elif what.exists():
                    to.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(what, to)
        box += [o for o, _ in new]
        old = [o for o in box if o["status"] not in OPEN]
        for o in old[: max(0, len(old) - 200)]:
            box.remove(o)
        studio._save(owner, d)
    _WAKE.set()
    return len(new)


def cancel(owner: str, oid) -> None:
    """기다리는 것은 취소, 끝난 것은 목록에서 지운다(올라간 것을 인스타그램에서 지우지는 않는다)."""
    with studio._LOCK:
        d = studio._load(owner)
        o = studio._find(d.get("outbox", []), oid, "게시물")
        if o["status"] == "sending":
            raise StudioError("지금 올리는 중이라 취소할 수 없어요")
        if o["status"] == "done":
            raise StudioError("이미 올라간 것은 인스타그램에서 지워 주세요")
        _drop(owner, o)
        d["outbox"].remove(o)
        studio._save(owner, d)


# ── 잠깐 열리는 파일 주소 ───────────────────────────────────────────────
def _public(owner: str, o: dict, part: str = "1") -> str:
    site = (os.getenv("SITE_URL") or "https://app.trendguide.kr").rstrip("/")
    return (
        f"{site}/ig/{_fernet().encrypt(f'ig|{owner}|{o["id"]}|{part}'.encode()).decode()}{_copy(owner, o, part).suffix}"
    )


def shared_file(name: str) -> Path | None:
    """주소가 맞고, 두 시간이 안 지났고, 지금 올리는 중인 파일만"""
    try:
        tag, owner, oid, part = _fernet().decrypt(name.rsplit(".", 1)[0].encode(), ttl=LINK_SECONDS).decode().split("|")
        if tag != "ig":
            return None
        with studio._LOCK:
            o = next(
                (x for x in studio._load(owner).get("outbox", []) if x["id"] == oid and x["status"] == "sending"), None
            )
    except InvalidToken, ValueError:
        return None
    p = _copy(owner, o, part) if o and part in _parts(o) else None
    return p if p and p.exists() else None


# ── 뒤에서 도는 일 ──────────────────────────────────────────────────────
def _mark(owner: str, oid: str, **k) -> None:
    with studio._LOCK:
        d = studio._load(owner)
        o = next((x for x in d.get("outbox", []) if x["id"] == oid), None)
        if o is None:
            return
        if k.get("status") in ("done", "failed", "unsure"):
            _end(owner, o, k.pop("status"), k.pop("error", ""))
        o.update(k)
        studio._save(owner, d)


UNSURE = "올라갔는지 확인하지 못했어요. 인스타그램에서 보고, 없으면 이 줄을 지운 뒤 다시 올려 주세요"


def _wait(cid: str, token: str, api: str) -> None:
    """인스타그램이 파일을 다 받을 때까지"""
    for w in WAITS:
        time.sleep(w)
        code = _call("GET", cid, token, api, fields="status_code").get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise ApiError("인스타그램이 파일을 받지 못했어요. 잠시 뒤 다시 올려 주세요")
    raise ApiError("인스타그램이 파일을 받는 데 너무 오래 걸려 멈췄어요. 다시 올려 주세요")


def _what(owner: str, o: dict, token: str, uid: str, api: str) -> dict:
    """올릴 것을 메타가 아는 말로. 여러 장이면 한 장씩 먼저 맡긴다."""
    if o["kind"] == "reel":
        what = {"media_type": "REELS", "video_url": _public(owner, o), "share_to_feed": "true"}
        if _copy(owner, o, "cover").exists():
            what["cover_url"] = _public(owner, o, "cover")
    elif o.get("n", 1) > 1:
        kids = [str(_call("POST", f"{uid}/media", token, api, image_url=_public(owner, o, part), is_carousel_item="true")["id"]) for part in _parts(o)]  # fmt: skip
        for k in kids:
            _wait(k, token, api)
        what = {"media_type": "CAROUSEL", "children": ",".join(kids)}
    else:
        what = {"image_url": _public(owner, o)}
    return {**what, **({"is_ai_generated": "true"} if o.get("ai") else {})}


def _upload(owner: str, o: dict) -> None:
    pushed = False
    try:
        a = _account(owner)
        if not a:
            raise ApiError("인스타그램 계정이 연결되어 있지 않아요")
        token, uid, api = _token(a), a["user_id"], a.get("api", API)
        what = _what(owner, o, token, uid, api)
        cid = str(_call("POST", f"{uid}/media", token, api, caption=o["caption"], **what)["id"])
        _wait(cid, token, api)
        _mark(owner, o["id"], stage="publish")
        pushed = True
        media = str(_call("POST", f"{uid}/media_publish", token, api, creation_id=cid)["id"])
    except (ApiError, KeyError) as e:
        sure = isinstance(e, ApiError) and (e.sure or not pushed)
        if isinstance(e, ApiError) and e.code == 190:
            _change(owner, a, {"problem": str(e)})  # 첫 화면에 바로 알린다
        _mark(owner, o["id"], status="failed" if sure else "unsure", error=str(e) if sure else UNSURE)
        return
    link = ""
    try:
        link = str(_call("GET", media, token, api, fields="permalink").get("permalink") or "")
    except ApiError:
        pass  # 올라간 것은 맞다. 주소만 모른다
    _mark(owner, o["id"], status="done", link=link if link.startswith("https://www.instagram.com/") else "")


def _due(owner: str) -> dict | None:
    """지금 올릴 것 하나를 골라 '올리는 중'으로 바꾼다."""
    if not _in_use(owner):
        return None
    with studio._LOCK:
        d = studio._load(owner)
        if not _may(owner, d):
            return None
        t, changed, pick = now(), False, None
        day = (t - timedelta(days=1)).isoformat()
        done = sum(o["status"] in ("done", "unsure") and o["done_at"] > day for o in d.get("outbox", []))
        for o in d.get("outbox", []):
            if o["status"] != "waiting" or datetime.fromisoformat(o["at"]) > t:
                continue
            if done >= DAILY:  # 하루 수를 채웠다 — 한 시간 뒤에 다시 본다
                o["at"], changed = (t + timedelta(hours=1)).isoformat(timespec="seconds"), True
            elif t - datetime.fromisoformat(o["at"]) > LATE:
                _end(owner, o, "failed", "올릴 시각에 서버가 꺼져 있었어요. 다시 골라 올려 주세요")
                changed = True
            elif pick is None:
                pick = o
        if pick:
            pick.update(status="sending", stage="prepare")
            pick = dict(pick)
        if pick or changed:
            studio._save(owner, d)
        return pick


def _owners() -> list[str]:
    base = studio._dir(studio.STARTER).parent
    return sorted(p.parent.name for p in base.glob("*/connect.json") if studio.OWNER_RE.match(p.parent.name))


def recover() -> None:
    """서버가 올리는 중에 꺼졌다 켜졌을 때 — 게시를 누르기 전이면 다시, 누른 뒤면 사람이 확인"""
    for owner in _owners():
        with studio._LOCK:
            d = studio._load(owner)
            for o in d.get("outbox", []):
                if o["status"] == "sending":
                    if o.get("stage") == "publish":
                        _end(owner, o, "unsure", UNSURE)
                    else:
                        o["status"] = "waiting"
            studio._save(owner, d)


def tick() -> bool:
    """계정마다 하나씩. 하나라도 올렸으면 True"""
    busy = False
    for owner in _owners():
        try:
            refresh(owner)
            if o := _due(owner):
                busy = True
                _upload(owner, o)
        except Exception as e:  # noqa: BLE001 — 한 계정의 문제로 다른 계정이 멈추지 않게. 내용에 열쇠가 있을 수 있어 종류만 남긴다
            log.error("instagram 올리기 문제 %s: %s", owner, type(e).__name__)
    return busy


def _loop() -> None:
    try:
        recover()
    except Exception as e:  # noqa: BLE001
        log.error("instagram 올리기 준비 문제: %s", type(e).__name__)
    while True:
        if not tick():
            _WAKE.wait(20)
            _WAKE.clear()


def start() -> None:
    """서버가 켜질 때 한 번 (app/main.py)"""
    global _started
    if not _started:
        _started = True
        threading.Thread(target=_loop, name="insta-publish", daemon=True).start()
