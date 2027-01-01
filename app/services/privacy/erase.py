"""손님이 '기록 지우기'를 눌렀을 때 — 대화 상태 말고도 세션 값이 붙은 기록을 함께 지운다 (2026-12-29 사용자 요청).

* 지우는 것: 레시피 보유량·재료 검토, 검색·클릭·노출 원본, 클릭 선호, 실수 신호와 분야 검수의 문장, 답변 의견.
* 연결만 끊는 것: 클릭·노출 측정 기록 (세션 해시를 비움 — 문장 없이 숫자만 남음).
* 남는 것: 세션 값 없는 일별 집계, 글을 지운 문의의 번호·상태, 14일 안의 백업.
* 하나라도 못 지우면 예외를 올린다 — 화면이 '지웠어요'라고 말하지 않고 다시 누를 수 있게.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path

log = logging.getLogger(__name__)
TABLES = (
    "recipe_followup_state",
    "recipe_material_review",
    "search_log",
    "product_click_log",
    "impression_log",
    "user_product_preference",
    "user_fruit_preference",
)
_MISSING = ("no such table", "undefinedtable", "does not exist")


def _tables(db, sids: list[str]) -> None:
    if (
        sql := db.sql
    ) is None:  # 운영은 비워 둔다 (engine_db) — 2027-01-02 사이트에서 그대로 불러 지우기가 모두 실패했다
        from sqlalchemy import text as sql
    for table in TABLES:
        try:
            with db.write() as conn:
                for sid in sids:
                    for key in (sid, "recipe:" + sid):
                        conn.execute(sql(f"DELETE FROM {table} WHERE session_id = :sid"), {"sid": key})  # noqa: S608 — 고정 이름
        except Exception as exc:  # noqa: BLE001
            if not any(w in f"{type(exc).__name__} {exc}".lower() for w in _MISSING):
                raise  # 표가 없는 환경만 넘어간다


def _rewrite(path: Path, drop) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = []
    for line in lines:
        try:
            gone = drop(json.loads(line))
        except ValueError:
            gone = False
        if not gone:
            kept.append(line)
    if len(kept) != len(lines):
        tmp = path.with_suffix(".jsonl.tmp")
        tmp.write_text("".join(x + "\n" for x in kept), encoding="utf-8")
        tmp.replace(path)


def _files(sids: list[str]) -> None:
    from app.services.chat import miss_signals
    from app.services.cs import review

    heads = {s[:8] for s in sids}
    with miss_signals._LOCK:
        for p in miss_signals._dir().glob("????-??-??.jsonl"):
            _rewrite(p, lambda r: r.get("sid") in heads)
    with review._LOCK:  # 검수 줄에는 세션 값이 없다 — 번호가 세션·문장·시각의 해시라 같은 값으로 만들어 견준다
        for p in review._dir().glob("????-??-??.jsonl"):
            _rewrite(
                p,
                lambda r: any(r.get("id") == review.sample_id(s, r.get("text") or "", r.get("at") or "") for s in sids),
            )


def _feedback(sids: list[str]) -> None:
    from app.services.chat import answer_feedback

    path = answer_feedback.default_path()
    if not path.is_file():
        return
    with sqlite3.connect(path, timeout=5) as con:
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in {"asks", "answers"} & have:
            con.executemany(f"DELETE FROM {table} WHERE session_id = ?", [(s,) for s in sids])  # noqa: S608 — 고정 이름


def _measure(sids: list[str]) -> None:
    from sqlalchemy import update

    from app.services import measure

    if not measure.enabled():
        return
    with measure.engine().begin() as conn:
        t = measure.t_event
        conn.execute(update(t).where(t.c.sid_h.in_([measure.sid_hash(s) for s in sids])).values(sid_h=None))


def sessions(db, sids: list[str]) -> None:
    if not sids:
        return
    _tables(db, sids)
    _files(sids)
    _feedback(sids)
    _measure(sids)


__all__ = ["sessions", "TABLES"]
