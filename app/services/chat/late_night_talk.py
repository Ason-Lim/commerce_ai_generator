"""야식 이야기 — 좋아하는 야식·철·날씨·행사·배달·습관 (2026-12-31 사용자: '야식 보고서도 db 에 저장하고 대화에 반영해 주세요').

- 사실은 DB 표 food_report(원본 data/food_reports/late_night/)에만 있다. 답은 food_talk 의 답과 같은 꼴이다 (table_talk.py 와 같다).
- '야식'과 고르는 말만 있는 물음을 맡는다. 식품 이름이나 다른 조건이 남으면(두부로 만들 수 있는 야식, 야식으로 먹을 만두) 예전 길로 간다.
- '요즘 뜨는 야식'은 아침에 잰 검색량(app/services/trends/night.py)으로 답한다. 잰 것이 없으면 이 철의 야식으로 답한다.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from app.services import food_report
from app.services.chat import mushroom_talk as _mt

TOPIC = "late_night"
PICK, HOT, LIKED = "야식 고르기", "뜨는 야식", "좋아하는 야식"
MOST = 60
SEASONS = {3: "봄", 4: "봄", 5: "봄", 6: "여름", 7: "여름", 8: "여름", 9: "가을", 10: "가을", 11: "가을"}
_NIGHT = re.compile(r"야식|밤참|밤에\s*(?:먹을|먹기\s*좋은)\s*(?:거|것|음식|간식|메뉴)")
_HOT = re.compile(r"요즘|요새|최근|이번\s*주|뜨는|유행|트렌드|급상승|핫한")
_NOT = re.compile(
    r"찾아|최저가|가격|시세|주문|배송|장바구니|담아|싼|저렴|파는|\d\s*원|상품|제품|키트|맛집|식당|상했|상한|블로그|유튜브|영상|사진|이미지|그림"
    r"|알레르기|안주|술|맥주|소주|와인|먹어도|괜찮|아이|강아지|말고|빼고|없는|안\s*매운"
)
_CARRY = re.compile(
    r"그럼|그러면|그리고|근데|혹시|이거|그거|오늘|지금|이따|내일|저녁|밤|새벽|늦은|늦게|에서|에는|에|엔|은|는|을|를|도|이|가|로|으로|좀|거|것|게|걸|건|의|만|나|요|들|때|날|철|좋아하는|좋은|좋아|좋을까|좋지"
    r"|먹는|먹을까|먹을래|먹을|먹기|먹지|먹고|먹으면|먹어|먹|시켜|시킬|보면서|보는|볼|하면서|싶어|싶은데|싶다|해|할까|하지|한|인데|데|추천|부탁|알려|골라|줘|주세요|줄래|뭐|뭘|무엇|어떤|무슨|어때|수|있는|어|있어|있나요|있을까|얼마나|정도|일까|야|예요|인가요|될까"
    r"|종류|메뉴|음식|간식|간식거리|먹거리|요리|[1-9]\s*(?:가지|개)|(?:한|두|세|네|몇)\s*가지|제일|가장|많이|자주|잘|어울리는|어울려|와|과|랑|하고|주로|보통|사람|[\s?.!~,'\"]"
)
_NOW: list[date] = []  # 시험에서 날짜를 고정한다


def facts() -> dict:
    return food_report.get(TOPIC)


def today() -> date:
    return _NOW[0] if _NOW else datetime.now(timezone(timedelta(hours=9))).date()


def season(d: date | None = None) -> str:
    return SEASONS.get((d or today()).month, "겨울")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def talking(topic: str | None) -> bool:
    return bool(topic) and (topic == HOT or any(v["title"] == topic for v in facts()["topics"].values()))


def _only(text: str, *patterns: str) -> bool:
    """아는 말을 덜어 내면 남는 것이 없는가 — '두부'나 '만두'가 남으면 이 자료가 맡을 말이 아니다."""
    for p in patterns:
        text = re.sub(p, " ", text)
    left = _CARRY.sub("", text)
    return not re.search(r"[가-힣A-Za-z]{1,}", left)


def read(text: str | None, topic: str | None = None, asked: bool = False) -> dict | None:
    """{'kind': 'how'|'hot', 'topic'} 또는 None(맡지 않는 말)."""
    t = _t(text)
    if not 2 <= len(t) <= MOST or _NOT.search(t) or _mt._HEALTH.search(t) or _mt._REPORT.search(t):
        return None
    doc = facts()["topics"]
    on = talking(topic)
    if not _NIGHT.search(t):
        if not on or len(t) > 25:
            return None
        name = next(
            (
                n
                for n, v in doc.items()
                if v.get("live") and re.search(v["live"], t) and _only(t, v["live"], v["about"])
            ),
            None,
        )
        return {"kind": "how", "topic": name} if name else None
    if _HOT.search(t) and _only(t, _NIGHT.pattern, _HOT.pattern, "인기"):
        return {"kind": "hot", "topic": HOT}
    hits = [n for n, v in doc.items() if n != PICK and re.search(v["about"], t)]
    if hits:
        # '한국인이 겨울에 좋아하는 야식' — 철·날씨·행사처럼 더 좁은 말이 먼저다
        wide = ["야식 습관", "집에서 만드는 야식", LIKED]
        name = min(hits, key=lambda n: wide.index(n) if n in wide else -1)
        return {"kind": "how", "topic": name} if _only(t, _NIGHT.pattern, *(doc[n]["about"] for n in hits)) else None
    if _only(t, _NIGHT.pattern, doc[PICK]["about"]):
        return {"kind": "how", "topic": PICK}
    return None


def _hot(outs: list[str]) -> dict:
    from app.services.trends import night

    got = night.rising()
    rows = [r for r in (got or {}).get("rows") or [] if not any(o in r["name"] for o in outs)][:5]
    now = season()
    v = facts()["topics"][f"{now} 야식"]
    if rows:
        _, m, d = map(int, got["until"].split("-"))
        lead = f"요즘 검색이 가장 많이 늘어난 야식은 **{rows[0]['name']}**{'이에요' if _mt._jong(rows[0]['name']) else '예요'}."
        points = [
            {
                "name": r["name"],
                "text": f"앞선 4주의 {r['ratio']:.1f}배" + (". 작년 이맘때도 늘었어요" if r["yearly"] else ""),
            }
            for r in rows
        ]
        tip = f"네이버 검색을 {m}월 {d}일까지 최근 7일과 앞선 4주로 견줬어요. 하루 전체 검색이라 밤에만 찾은 숫자는 아니에요."
        find = next((r["name"] for r in rows if r["find"]), None)
    else:
        lead = (
            f"이번 주에 검색이 눈에 띄게 늘어난 야식은 확인하지 못했어요. 대신 {now}에 어울리는 야식을 알려 드릴게요."
        )
        points, tip, find = v["points"], v["tip"], v["find"]
    return {
        "title": HOT,
        "lead": lead,
        "points": points,
        "tip": tip,
        "next": [f"{now} 야식 종류", "한국인이 좋아하는 야식 종류"],
        "find": find,
    }


def answer(got: dict, outs: list[str] | None = None) -> dict | None:
    """food_talk 의 답과 같은 꼴. 빼 달라고 한 식품이 든 줄은 적지 않고, 답의 중심이 그것이면 None."""
    outs, doc = [o for o in outs or [] if o], facts()
    v = _hot(outs) if got["kind"] == "hot" else doc["topics"][got["topic"]]
    points = v["points"]
    if points == "items":
        points = [{"name": n, "text": f"{x['share']}%"} for n, x in doc["items"].items()][:8]
    if got["topic"] == PICK:
        points = [*points, {"name": "이 철에는", "text": doc["topics"][f"{season()} 야식"]["now"]}]

    def ok(text: str) -> bool:
        return not any(o in text for o in outs)

    lead, points = v["lead"], [{"name": p["name"], "text": p["text"]} for p in points if ok(p["name"] + p["text"])]
    if not ok(lead) and got["topic"] != LIKED or not points:
        return None
    if not ok(lead):
        lead = "2023년 11월 성인 2,366명에게 자주 먹는 야식을 여러 개 고르게 한 결과예요."
    return {
        "topic": v["title"],
        "answer": lead,
        "foods": [],
        "groups": [],
        "points": points,
        "steps": [],
        "tip": v["tip"] if ok(v["tip"]) else "",
        "next": [n for n in v["next"] if ok(n)],
        "ask": v.get("ask"),
        "sheet": "야식",
        "find": v["find"] if v["find"] and ok(v["find"]) else None,
    }


def material(text: str | None, topic: str | None = None) -> list[str]:
    """AI 가 답할 때 볼 자료 문장들. 야식 이야기가 아니면 빈 목록."""
    t, doc = _t(text), facts()["topics"]
    if not _NIGHT.search(t) and not talking(_t(topic)):
        return []
    hits = [v for n, v in doc.items() if n != PICK and (re.search(v["about"], t) or v["title"] == topic)]
    hits = hits or [doc[LIKED], doc[f"{season()} 야식"]]
    out: list[str] = []
    for v in hits[:3]:
        out += [v["lead"], *(f"{p['name']}: {p['text']}" for p in v["points"] if v["points"] != "items"), v["tip"]]
    return [x.replace("**", "") for x in out if x]
