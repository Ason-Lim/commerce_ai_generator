"""릴스 기획 (2026-12-29) — 프롬프트 방식과 파이프라인 방식.

사용자: '릴스 동영상 만드는 방식이 프롬프트 방식이네요. 파이프 방식도 함께 만들어 주세요 … 맥미니가 오면 우리 엔진은 wan'.

* 프롬프트(prompt): 가진 사진·영상 여러 개 + 컨셉 글 → 영상. 파이프라인(pipe): 자료 조사 → 스토리보드 → 콘티 → 영상 생성.
* 두 방식 모두 끝은 같은 장면 목록이라 릴스 편집기와 만드는 프로그램을 함께 쓴다.
* 컨셉 글은 규칙으로 읽는다(길이·장면 빠르기·따옴표 자막·소리·음악). 외부 AI 로 보내지 않는다. 맥미니의 Gemma 가 이 일을 이어받고,
  가진 것에 없는 장면을 새로 그리는 일은 Wan 2.2 5B 가 맡을 예정이다.
* studio.json 의 plans 에 저장한다. 사진·영상은 번호만 적고, 지워진 것은 빈 칸으로 본다.
"""

from __future__ import annotations

import re
import secrets

from app.services.instagram import bgm, studio
from app.services.instagram.studio import StudioError, _num, _txt

MAX_PLANS = 30
STEPS = 4
GOALS = ("product", "recipe", "season", "shop")
LENGTHS = (15, 30, 60, 90)


def _media(d: dict, s: dict) -> dict:
    """사진이나 영상 하나. 이 주인의 목록에 없으면(지웠거나 남의 것) 빈 칸."""
    photo = s.get("photo") if any(p["id"] == s.get("photo") for p in d["photos"]) else None
    video = s.get("video") if any(v["id"] == s.get("video") for v in d["videos"]) else None
    return {"photo": None if video else photo, "video": video}


def _files(d: dict, raw: dict) -> list[dict]:
    rows = [_media(d, s) for s in (raw.get("media") or [])[: studio.MAX_SCENES] if isinstance(s, dict)]
    return [r for r in rows if r["photo"] or r["video"]]


def _clean(d: dict, raw: dict) -> dict:
    title = _txt(raw.get("title"), 40)
    if raw.get("mode") == "prompt":
        prompt = _txt(raw.get("prompt"), 1000, lines=True)
        if not prompt:
            raise StudioError("어떤 영상을 만들지 적어 주세요")
        return {
            "mode": "prompt",
            "title": title or _txt(prompt, 40),
            "prompt": prompt,
            "media": _files(d, raw),
        }
    if raw.get("mode") != "pipe":
        raise StudioError("만드는 방식을 골라 주세요")
    scenes = [
        {"what": _txt(s.get("what"), 80), "sec": round(_num(s.get("sec"), 3.0, 1.5, 8.0), 1), "text": _txt(s.get("text"), 60, lines=True),
         "prompt": _txt(s.get("prompt"), 400, lines=True), **_media(d, s)}
        for s in (raw.get("scenes") or [])[: studio.MAX_SCENES] if isinstance(s, dict)
    ]  # fmt: skip
    return {
        "mode": "pipe", "title": title or "이름 없는 기획", "step": int(_num(raw.get("step"), 1, 1, STEPS)),
        "notes": _txt(raw.get("notes"), 3000, lines=True), "links": _txt(raw.get("links"), 1000, lines=True),
        "goal": raw.get("goal") if raw.get("goal") in GOALS else GOALS[0], "say": _txt(raw.get("say"), 200, lines=True),
        "length": raw.get("length") if raw.get("length") in LENGTHS else LENGTHS[0], "scenes": scenes,
    }  # fmt: skip


def view(d: dict) -> list[dict]:
    out = []
    for p in d.get("plans", []):
        if p["mode"] == "prompt":
            out.append({**p, "media": _files(d, p)})
        else:
            out.append({**p, "scenes": [{**s, **_media(d, s)} for s in p["scenes"]]})
    return out


def save(owner: str, raw: dict, pid: str | None = None, shop: str = "") -> dict:
    with studio._LOCK:
        d = studio._load(owner, shop)
        row = _clean(d, raw)
        rows = d.setdefault("plans", [])
        if pid:
            old = studio._find(rows, pid, "기획")
            old.clear()
            old.update(row, id=pid)
            row = old
        else:
            if len(rows) >= MAX_PLANS:
                raise StudioError(f"기획과 프롬프트는 {MAX_PLANS}개까지 둘 수 있어요. 안 쓰는 것을 지워 주세요")
            row = {**row, "id": secrets.token_hex(6)}
            rows.insert(0, row)
        studio._save(owner, d)
    words = [row["prompt"]] if row["mode"] == "prompt" else [row["say"], *(s["text"] for s in row["scenes"])]
    return {"plan": row, "warnings": studio._warnings(*words)}


def delete(owner: str, pid: str) -> None:
    with studio._LOCK:
        d = studio._load(owner)
        gone = studio._find(d.get("plans", []), pid, "기획")
        d["plans"].remove(gone)
        studio._save(owner, d)


# ── 컨셉 글 → 장면 ──────────────────────────────────────────────────────
_QUOTE = re.compile(r"[‘“'\"「]([^‘’“”'\"「」\n]{1,60})[’”'\"」]")


def _length(t: str) -> float | None:
    for m in re.finditer(r"(\d{1,3}) ?분(?: ?(\d{1,2}) ?초)?|(\d{1,3}) ?초", t):
        return int(m.group(1)) * 60 + int(m.group(2) or 0) if m.group(1) else int(m.group(3))
    return None


def draft(owner: str, raw: dict) -> dict:
    """가진 사진·영상과 컨셉 글로 릴스 초안(장면·자막·음악)을 짠다. 저장하지 않는다 — 편집기에서 보고 고친 뒤 만든다."""
    with studio._LOCK:
        d = studio._load(owner)
    files, text = _files(d, raw), _txt(raw.get("prompt"), 1000, lines=True)
    if not files:
        raise StudioError("가지고 있는 사진이나 영상을 먼저 골라 주세요")
    if not text:
        raise StudioError("어떤 영상을 만들지 적어 주세요")
    clips = {v["id"]: v for v in d["videos"]}
    if any(f["video"] and clips[f["video"]]["status"] != "done" for f in files):
        raise StudioError("아직 준비 중인 영상이 있어요. 준비가 끝난 뒤 눌러 주세요")
    caps = [m.strip() for m in _QUOTE.findall(text)]
    plain = _QUOTE.sub(" ", text)  # 자막에 적은 '30초'나 '신나는'은 부탁이 아니다
    fast = bool(re.search(r"빠르|빨리|빠른|속도감|짧게 ?짧게|휙휙", plain)) and not re.search(r"빠르지 ?않", plain)
    slow = bool(re.search(r"천천|느긋|여유|느리|느린", plain)) and not re.search(r"느리지 ?않", plain)
    each = 2.0 if fast and not slow else 5.0 if slow and not fast else 3.5
    asked, notes = _length(plain), []
    limits = [min(8.0, clips[f["video"]]["sec"]) if f["video"] else 8.0 for f in files]
    if asked and asked > studio.MAX_SECONDS:
        notes.append(
            f"릴스는 {studio.MAX_SECONDS}초까지라 {studio.MAX_SECONDS}초에 맞췄어요. 이야기를 조금 줄여 주세요."
        )
    goal = min(max(asked or 0, 0), studio.MAX_SECONDS)
    order = list(range(len(files)))
    want = max(len(caps), min(studio.MAX_SCENES, round(goal / each)) if goal else 0)
    while len(order) < min(studio.MAX_SCENES, want) or (
        goal and len(order) < studio.MAX_SCENES and sum(limits[i] for i in order) < goal
    ):
        order.append(order[len(order) - len(files)])
    if len(order) > len(files):
        notes.append("고른 것이 장면 수보다 적어 같은 사진이나 영상을 번갈아 써요.")
    # 짧은 영상은 있는 만큼만, 남는 시간은 다른 장면이 나눠 갖는다
    secs = [min(limits[i], goal / len(order) if goal else each) for i in order]
    for _ in range(6):
        left, room = goal - sum(secs), [k for k, i in enumerate(order) if secs[k] < limits[i] - 0.01]
        if not goal or left < 0.05 or not room:
            break
        secs = [min(limits[order[k]], x + left / len(room)) if k in room else x for k, x in enumerate(secs)]
    voice = bool(re.search(r"(?:영상|현장|원래|말) ?소리", plain)) and not re.search(
        r"소리(?:는|를|도)? ?(?:빼|없|끄|지우)", plain
    )
    seen: dict[str, float] = {}
    scenes = []
    for k, i in enumerate(order):
        f, sec, cap = files[i], max(1.5, int(secs[k] * 10) / 10), caps[k] if k < len(caps) else ""
        if f["video"]:
            v = clips[f["video"]]
            start = seen.get(v["id"], 0.0)  # 같은 영상을 또 쓰면 다음 부분부터
            start = start if start + sec <= v["sec"] else 0.0
            seen[v["id"]] = start + sec
            scenes.append({"video": v["id"], "text": cap, "start": round(start, 1), "sec": sec, "whole": v["w"] > v["h"] * 0.8, "sound": voice and v["sound"]})  # fmt: skip
        else:
            scenes.append({"photo": f["photo"], "text": cap, "sec": sec})
    total = round(sum(s["sec"] for s in scenes), 1)
    if goal and total < goal - 1:
        notes.append(f"고른 것으로는 {total:g}초까지 만들 수 있어요. 사진이나 영상을 더 고르면 길어져요.")
    if len(caps) > len(scenes):
        notes.append(f"자막은 장면 수만큼 {len(scenes)}개만 넣었어요.")
    mute = re.search(r"(?:음악|bgm|배경음악)(?:은|는|을|를|이)? ?(?:없|빼|넣지)", plain.lower())
    song = None if mute else bgm.ask(re.sub(r"빠르게|빠른|천천히|느리게", " ", plain) if not re.search(r"음악|bgm|곡", plain.lower()) else plain)["spec"]  # fmt: skip
    read = [f"{total:g}초", f"장면 {len(scenes)}개", f"자막 {min(len(caps), len(scenes))}개", "영상 소리 넣기" if voice else "", f"음악 {bgm.words(song)}" if song else "음악 없음"]  # fmt: skip
    reel = {"title": _txt(raw.get("title"), 40) or _txt(text, 40), "scenes": scenes, "music": song["mood"] if song else "", "song": song,
            "talk": [], "caption": ""}  # fmt: skip
    return {
        "draft": reel,
        "read": " · ".join(x for x in read if x),
        "notes": notes,
        "warnings": studio._warnings(*caps),
    }
