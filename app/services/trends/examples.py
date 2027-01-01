"""홈 화면 예시 질문 (2026-11-04) — scripts/update_trend_examples.py 가 매일 만든 파일 중 최신 것을 돌려준다.

화면은 빌드할 때 넣은 파일에 머물지 않도록 /api/trend-examples 로 그날 파일을 다시 받는다.
폴더: TREND_EXAMPLES_DIR (기본 frontend/src/data).  형식이 맞지 않는 파일은 건너뛴다 (화면의 isUsable 과 같은 기준).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
_NAME = re.compile(r"^trend_examples_(\d{4}-\d{2}-\d{2})\.json$")
_NIGHT = re.compile(r"^(?:trend|night)_examples_(\d{4}-\d{2}-\d{2})\.json$")   # 저녁 야식 카드까지 (2026-12-31, night.py)
_FIELDS = ("category", "icon", "keyword", "question", "note", "title")   # note: 칸 설명 · title: 카드에 보일 짧은 제목 (없어도 됨, 없으면 question 을 보인다)


def folder() -> Path:
    raw = (os.getenv("TREND_EXAMPLES_DIR") or "").strip()
    path = Path(raw) if raw else ROOT / "frontend" / "src" / "data"
    return path if path.is_absolute() else ROOT / path


def _usable(rows) -> list[dict] | None:
    if not isinstance(rows, list):
        return None
    ok = [{k: str(r[k]).strip() for k in _FIELDS if isinstance(r.get(k), str) and r[k].strip()}
          for r in rows if isinstance(r, dict)]
    ok = [r for r in ok if r.get("question") and r.get("category")]
    keys = {(r.get("keyword") or r["question"]) for r in ok}
    if len(ok) < 3 or len(keys) != len(ok):
        return None
    return ok[:4]


_MEAT = re.compile(r"치킨|통닭|갈비|스테이크")
_COOKED = re.compile(r"레시피|해 먹으려")


def known_art(keyword: str) -> str | None:
    """식품 이름으로 아는 그림 종류. 모르는 이름(상표·상품명)이면 None."""
    from app.services.trends import tags

    if _MEAT.search(keyword):
        return "meat"
    try:
        got = tags.tags_for(keyword) if keyword else []
    except (OSError, ValueError):
        got = []
    return next((t for t in ("fruit", "seafood", "meat", "snack", "cook", "health", "gift") if t in got), None)


def art(row: dict) -> str:
    """사진이 없는 예시 카드에 그릴 그림 종류 (2026-12-23) — 화면 CategoryArt 의 이름. 정하지 못하면 냄비(cook)."""
    if _COOKED.search(row["question"]):
        return "cook"
    return known_art(row.get("keyword") or "") or "cook"


_KEEP_DAYS = 3      # 자정이나 새 카드가 올라온 뒤에도 열려 있던 화면


def card(question: str, path: Path | None = None) -> dict | None:
    """최근 사흘 파일에서 이 질문을 보내는 카드 한 장 (slot·tpl 포함). 우리가 만든 카드가 아니면 None — 2026-12-28 카드 효과 세기."""
    q = (question or "").strip()
    try:
        names = sorted((p for p in (path or folder()).iterdir() if _NIGHT.match(p.name)), key=lambda p: _NIGHT.match(p.name).group(1), reverse=True)
    except OSError:
        return None
    days = sorted({_NIGHT.match(p.name).group(1) for p in names}, reverse=True)[:_KEEP_DAYS]
    for p in [p for p in names if _NIGHT.match(p.name).group(1) in days] if q else []:
        try:
            rows = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for r in rows if _usable(rows) else []:
            if isinstance(r, dict) and str(r.get("question") or "").strip() == q and r.get("category"):
                return {k: str(r[k]).strip() for k in (*_FIELDS, "slot", "tpl") if isinstance(r.get(k), str)}
    return None


def latest(path: Path | None = None) -> dict:
    base = path or folder()
    try:
        names = sorted((p for p in base.iterdir() if _NAME.match(p.name)), key=lambda p: p.name, reverse=True)
    except OSError:
        return {"date": None, "items": []}
    for p in names:
        try:
            items = _usable(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
        if items:
            return {"date": _NAME.match(p.name).group(1), "items": [dict(r, art=art(r)) for r in items]}
    return {"date": None, "items": []}


def current(now=None, path: Path | None = None) -> dict:
    """지금 시각의 카드 — 저녁 6시부터 새벽 2시까지는 그날 밤 야식 카드, 없거나 깨졌으면 낮 카드 (2026-12-31).

    part: 'night' 또는 'day' · next: 다음에 바뀌는 시각 (화면이 그때 다시 받는다)."""
    from app.services.trends import night

    on, day, change = night.evening(now)
    if on:
        try:
            items = _usable(json.loads(((path or folder()) / f"night_examples_{day.isoformat()}.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            items = None
        if items:
            return {"date": day.isoformat(), "items": [dict(r, art=art(r)) for r in items], "part": "night", "next": change.isoformat()}
    return {**latest(path), "part": "day", "next": change.isoformat()}
