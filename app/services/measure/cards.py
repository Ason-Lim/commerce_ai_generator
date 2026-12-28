"""첫 화면 카드 효과 (2026-12-28 사용자 '3번 시작') — 카드가 보인 수·누른 수와 누른 뒤 이어진 정도를 하루 숫자로만 센다.

**측정용이다. 추천 순위에 쓰지 않는다.**

세는 것(step)
* ``shown``    카드가 화면에 절반 이상 1초 넘게 보임 (첫 화면을 한 번 열 때 카드마다 한 번)
* ``pressed``  카드를 눌러 답을 받음 (다시 시도로 같은 답을 받으면 한 번)
* ``products`` 누른 뒤 그 대화에서 상품이 나옴 · ``talked`` 버튼이나 글로 대화를 이어 감 · ``clicked`` 상품 링크를 누름
  — 셋 다 한 번 누른 데서 많아야 한 번씩 센다. 그래서 늘 pressed 이하이고 비율로 볼 수 있다.

누가 눌렀는지는 남기지 않는다. 표에는 날짜·채널·카드·숫자만 있고 세션 값이 없다. 어느 카드에서 시작한 대화인지는
이 서버 프로세스 메모리에만 세 시간 두므로, 서버를 다시 켜면 그때 이어지던 대화의 뒤 단계는 세지 못한다.
카드 문장은 우리가 만든 그날 파일에 있는 것만 받는다 — 손님이 쓴 글이나 지어 보낸 문장은 들어오지 못한다.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from datetime import date, datetime

from sqlalchemy import Column, Date, Integer, String, Table, and_, func, select, update

from app.services import measure

log = logging.getLogger(__name__)
STEPS = ("shown", "pressed", "products", "talked", "clicked")
TTL = 3 * 3600.0
MAX = 5000

t_card = Table(
    "measure_card",
    measure.meta,
    Column("day", Date, primary_key=True),
    Column("channel", String(8), primary_key=True),
    Column("question", String(200), primary_key=True),
    Column("title", String(200), primary_key=True),  # 카드에 보인 짧은 제목 — 질문을 그대로 보였으면 ''
    Column("step", String(10), primary_key=True),
    Column("slot", String(40), nullable=False),
    Column("category", String(40), nullable=False),
    Column("keyword", String(80), nullable=False),
    Column("tpl", String(40), nullable=False),  # 문장 틀 (card_plan.Tpl.id)
    Column("n", Integer, nullable=False),
)

_lock = threading.Lock()
_from: OrderedDict[str, dict] = OrderedDict()  # 세션 → {card, at, done} — 메모리에만


def reset() -> None:  # 시험용
    _from.clear()


def _engine():
    eng = measure.engine()
    t_card.create(eng, checkfirst=True)  # 이 모듈보다 먼저 만들어진 측정 DB 에도 표를 더한다
    return eng


def _add(card: dict, ch: str, step: str, at: datetime | None = None) -> None:
    day = (at or measure.now()).astimezone(measure.KST).date()
    key = {"day": day, "channel": ch if ch in measure.CHANNELS else "site", "question": card["question"][:200],
           "title": card.get("title", "")[:200], "step": step}  # fmt: skip
    with _engine().begin() as c:
        hit = c.execute(
            update(t_card).where(and_(*(t_card.c[k] == v for k, v in key.items()))).values(n=t_card.c.n + 1)
        )
        if not hit.rowcount:
            c.execute(t_card.insert().values(**key, slot=card.get("slot", "")[:40], category=card["category"][:40],
                                             keyword=card.get("keyword", "")[:80], tpl=card.get("tpl", "")[:40], n=1))  # fmt: skip


def shown(questions: list[str], ch: str, *, at: datetime | None = None) -> int:
    """화면에 보인 카드들. 그날 파일에 없는 문장은 세지 않는다."""
    if not measure.enabled():
        return 0
    from app.services.trends import examples

    n = 0
    try:
        for q in dict.fromkeys(questions):
            card = examples.card(q)
            if card:
                with _lock:
                    _add(card, ch, "shown", at)
                n += 1
    except Exception:  # noqa: BLE001 — 기록이 화면을 막지 않는다
        log.warning("card shown not recorded", exc_info=True)
    return n


def turn(sid: str | None, ch: str, response: dict, *, card_question: str | None = None, fresh: bool = False,
         at: datetime | None = None) -> None:  # fmt: skip
    """대화 한 차례가 끝났을 때. card_question 은 카드를 눌러 보낸 질문, fresh 는 첫 화면에서 새로 시작한 질문."""
    if not measure.enabled() or not sid:
        return
    try:
        with _lock:
            now = time.monotonic()
            while _from and (len(_from) > MAX or next(iter(_from.values()))["at"] < now - TTL):
                _from.popitem(last=False)
            if card_question or fresh:  # 새로 시작한 대화는 앞 카드에 이어 세지 않는다
                _from.pop(sid, None)
            if card_question:
                from app.services.trends import examples

                card = examples.card(card_question)
                if not card:
                    return
                _add(card, ch, "pressed", at)
                _from[sid] = {"card": card, "at": now, "done": set()}
            elif sid in _from:
                _once(sid, ch, "talked", at)
            if sid in _from and any(b.get("type") == "product_list" and (b.get("data") or {}).get("items")
                                    for b in response.get("blocks") or []):  # fmt: skip
                _once(sid, ch, "products", at)
    except Exception:  # noqa: BLE001 — 기록이 대화를 막지 않는다
        log.warning("card turn not recorded", exc_info=True)


def clicked(sid: str | None, ch: str) -> None:
    """대화에 나온 상품의 판매처 링크를 눌렀을 때."""
    if not measure.enabled() or not sid:
        return
    try:
        with _lock:
            got = _from.get(sid)
            if got and got["at"] >= time.monotonic() - TTL:
                _once(sid, ch, "clicked")
    except Exception:  # noqa: BLE001 — 기록이 이동을 막지 않는다
        log.warning("card click not recorded", exc_info=True)


def _once(sid: str, ch: str, step: str, at: datetime | None = None) -> None:
    done = _from[sid]["done"]
    if step not in done:
        _add(_from[sid]["card"], ch, step, at)
        done.add(step)


# ── 관리자 화면 ──
def _rate(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def _sum(rows: list[dict], label) -> list[dict]:
    out: dict[tuple, dict] = {}
    for r in rows:
        head = label(r)
        got = out.setdefault(tuple(head.values()), {**head, **dict.fromkeys(STEPS, 0), "days": set()})
        got[r["step"]] += r["n"]
        got["days"].add(r["day"])
    for g in out.values():
        g["days"] = len(g["days"])
        g["press_rate"] = _rate(g["pressed"], g["shown"])
        g["talk_rate"] = _rate(g["talked"], g["pressed"])
        g["click_rate"] = _rate(g["clicked"], g["pressed"])
    return sorted(out.values(), key=lambda g: (-g["pressed"], -g["shown"]))


def report(start: date, end: date, channel: str = "site") -> dict:
    """[start, end] 의 카드 숫자 — 합계·칸별·제목 방식별·카드별."""
    if end < start or (end - start).days > 400:
        raise ValueError("range")
    with _engine().connect() as c:
        rows = [dict(r._mapping) for r in c.execute(
            select(t_card).where(and_(t_card.c.day >= start, t_card.c.day <= end, t_card.c.channel == channel))).all()]  # fmt: skip
        first = c.execute(select(func.min(t_card.c.day))).scalar()
    return {
        "range": [start.isoformat(), end.isoformat()],
        "channel": channel,
        "first_day": first.isoformat() if first else None,
        "total": next(iter(_sum(rows, lambda r: {"name": "전체"})), None),
        "by_slot": _sum(rows, lambda r: {"name": r["slot"] or r["category"]}),
        "by_title": _sum(rows, lambda r: {"name": "짧은 제목" if r["title"] else "질문을 그대로"}),
        "cards": _sum(
            rows,
            lambda r: {
                "category": r["category"],
                "keyword": r["keyword"],
                "text": r["title"] or r["question"],
                "question": r["question"],
                "tpl": r["tpl"],
            },
        ),  # fmt: skip
    }
