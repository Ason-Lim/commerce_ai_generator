"""버전 기록 (2026-12-29) — 게시물과 메인 화면을 고칠 때마다 그때 모습을 남기고, 골라서 되돌린다.

사용자: '깃허브 처럼 우리 서버에서 커밋 관리도 가능하면 좋을 것 같습니다'.

* 남기는 것: 메인 화면 내용, 게시물의 글·모양·순서. 그림은 그 내용으로 다시 그린다. 릴스는 완성본이 따로 있어 넣지 않는다.
* 되돌리기는 이 서버의 내용만 바꾼다. 인스타그램에 이미 올라간 것은 그대로다.
* 되돌리는 것도 한 버전으로 남아, 되돌리기 전으로 다시 갈 수 있다. 이름을 붙인 버전은 오래돼도 남긴다.
"""

from __future__ import annotations

import json
import secrets

from PIL import Image

from app.services.instagram import cards, studio

KEEP = 100


def _file(owner: str, vid: str):
    return studio._dir(owner) / "history" / f"{vid}.json"


def _photos(d: dict) -> list[dict]:
    used = {p.get("photo") for p in d["posts"]} | {d["profile"]["avatar"].get("photo")}
    return [p for p in d["photos"] if p["id"] in used]


def commit(owner: str, d: dict, note: str) -> None:
    """d 의 지금 모습을 한 버전으로. 저장(_save)은 부른 쪽이 한다. 순서를 잇달아 바꾼 것은 하나로 묶는다."""
    rows = d.setdefault("versions", [])
    last = rows[0] if rows else None
    if last and last["note"] == note == "게시물 순서를 바꿨어요" and not last["name"]:
        rows.pop(0)
        _file(owner, last["id"]).unlink(missing_ok=True)
    vid = secrets.token_hex(6)
    photos = _photos(d)
    snap = {"profile": d["profile"], "posts": d["posts"], "photos": photos}
    studio._put(_file(owner, vid), json.dumps(snap, ensure_ascii=False).encode())
    rows.insert(0, {"id": vid, "at": studio.now().isoformat(timespec="seconds"), "note": studio._txt(note, 80), "name": "",
                    "posts": len(d["posts"]), "photos": [p["id"] for p in photos]})  # fmt: skip
    for old in [r for r in rows[KEEP:] if not r["name"]]:
        rows.remove(old)
        _file(owner, old["id"]).unlink(missing_ok=True)
        for pid in old["photos"]:
            drop_photo(owner, d, pid)


def baseline(owner: str, d: dict) -> None:
    """이 기능이 생기기 전부터 쓰던 계정 — 고치기 전 모습부터 남긴다."""
    if not d.get("versions") and (d["posts"] or d["profile"]["username"] or d["profile"]["bio"]):
        commit(owner, d, "기록을 시작한 때의 모습")


def drop_photo(owner: str, d: dict, pid: str) -> None:
    """어디에서도 쓰지 않을 때만 사진 파일을 지운다. 옛 버전이 쓰면 목록에서만 빠진다."""
    if any(p["id"] == pid for p in d["photos"]) or any(pid in v["photos"] for v in d.get("versions", [])):
        return
    (studio._dir(owner) / "photos" / f"{pid}.jpg").unlink(missing_ok=True)


def _snap(owner: str, d: dict, vid) -> tuple[dict, dict]:
    row = studio._find(d.get("versions", []), vid, "버전")
    try:
        return row, json.loads(_file(owner, row["id"]).read_text(encoding="utf-8"))
    except OSError, ValueError:
        raise studio.StudioError("그 버전의 내용을 읽지 못했어요") from None


def name(owner: str, vid, text) -> None:
    with studio._LOCK:
        d = studio._load(owner)
        studio._find(d.get("versions", []), vid, "버전")["name"] = studio._txt(text, 40)
        studio._save(owner, d)


def restore(owner: str, vid) -> None:
    with studio._LOCK:
        d = studio._load(owner)
        row, snap = _snap(owner, d, vid)
        have = {p["id"] for p in d["photos"]}
        d["photos"] += [p for p in snap["photos"] if p["id"] not in have]
        d["profile"], d["posts"] = snap["profile"], snap["posts"]
        for p in d["posts"]:
            studio._put(studio._dir(owner) / "posts" / f"{p['id']}.jpg", cards.jpeg(studio._render(owner, d, p)))
        when = row["name"] or f"{row['at'][5:16].replace('T', ' ')} 모습"
        commit(owner, d, f"‘{when}’으로 되돌렸어요")
        studio._save(owner, d)


def sheet(owner: str, vid) -> bytes:
    """그 버전의 메인 화면 칸(앞 9개)을 한 장으로"""
    with studio._LOCK:
        d = studio._load(owner)
        _, snap = _snap(owner, d, vid)
        old = {**d, **snap}
        w, h, gap = 240, 320, 4
        im = Image.new("RGB", (w * 3 + gap * 2, h * 3 + gap * 2), "#eceff2")
        for i, p in enumerate(snap["posts"][:9]):
            cell = studio._render(owner, old, p).resize((w, h), Image.Resampling.LANCZOS)
            im.paste(cell, ((w + gap) * (i % 3), (h + gap) * (i // 3)))
    return cards.jpeg(im, 85)
