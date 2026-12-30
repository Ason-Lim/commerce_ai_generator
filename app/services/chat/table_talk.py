"""스테이크 굽기 · 남은 와인 · 평일 10분 저녁 (2026-12-30 사용자: 제미나이 대화의 '스테이크, 와인, 식단 내용도 넣어 주세요').

- 사실은 DB 표 food_report(원본 data/food_reports/home_table/)에만 있다. 답은 food_talk 의 답과 같은 꼴이다 (noodle_talk.py 와 같다).
- 사려는 말, 먹어도 되는지, 건강 이야기, 와인 추천은 받지 않는다 — 예전 길 그대로 간다.
"""

from __future__ import annotations

import re

from app.services import food_report
from app.services.chat import mushroom_talk as _mt

TOPIC = "home_table"
HEAT = "스테이크 굽기 온도"
MOST = 70
_NOT = re.compile(
    r"찾아|추천|골라\s*(?:줘|주)|최저가|가격|시세|주문|배송|장바구니|담아|싼|저렴|파는|얼마(?!나)|\d\s*원|상품|제품|키트|맛집|식당"
    r"|먹어도|마셔도|상했|상한|곰팡|블로그|유튜브|영상|사진|이미지|그림|알레르기"
    r"|함박|햄버그|돼지|닭|오리|양\s*고기|참치|연어\s*스테이크|두부\s*스테이크|콜리플라워|와인\s*(?:잔|냉장고|셀러|랙|오프너|식초|비네거|삼겹살)"
)
_CARRY = re.compile(
    r"그럼|그러면|그리고|근데|혹시|이거|그거|이건|그건|고기|스테이크|와인|소고기|은|는|을|를|도|이|가|로|좀|어떻게|언제|왜|하는|하려면|해야|하면|해도|해|하나요|굽는|구울|구워|때|방법|법|알려|줘|주세요"
    r"|돼|되나요|될까요?|요|얼마나|몇|분|번|도|정도|며칠|까지|안|덜|나게|나|수|있어|있나요|만드는|만들|뭐|뭘|써|쓰|집에서|[\s?.!~]"
)


def facts() -> dict:
    return food_report.get(TOPIC)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _group(topic: str | None) -> str | None:
    """바로 앞 이야기가 이 자료의 어느 무리인가."""
    return next((v["group"] for v in facts()["topics"].values() if v["title"] == topic), None)


def talking(topic: str | None) -> bool:
    return bool(topic) and _group(topic) is not None


def _done(text: str) -> str | None:
    return next((n for n, v in facts()["items"].items() if re.search(v["say"], text)), None)


def read(text: str | None, topic: str | None = None, asked: bool = False) -> dict | None:
    """{'kind': 'how', 'topic', 'done'} 또는 None(맡지 않는 말). done: 말한 굽기 정도."""
    t = _t(text)
    if not 2 <= len(t) <= MOST or _NOT.search(t) or _mt._HEALTH.search(t) or _mt._REPORT.search(t):
        return None
    doc = facts()["topics"]
    name = next((n for n, v in doc.items() if re.search(v["about"], t)), None)
    if name is None and (group := _group(topic)):  # '레스팅은 얼마나 해?' — 다른 식품 이름이 없는 말만 잇는다
        name = next(
            (
                n
                for n, v in doc.items()
                if v["group"] == group
                and v.get("live")
                and re.search(v["live"], t)
                and not _CARRY.sub("", re.sub(v["live"], "", t))
            ),
            None,
        )
    return {"kind": "how", "topic": name, "done": _done(t) if name == HEAT else None} if name else None


def _row(v: dict) -> str:
    return f"속 온도 {v['take']}에 내려 쉬면 {v['serve']}가 돼요. {v['look']}."


def answer(got: dict, outs: list[str] | None = None) -> dict | None:
    """food_talk 의 답과 같은 꼴. 빼 달라고 한 식품이 든 줄은 적지 않고, 답의 중심이 그것이면 None."""
    outs, doc = [o for o in outs or [] if o], facts()
    v = doc["topics"][got["topic"]]
    lead, points = v["lead"], v.get("points") or []
    if got["topic"] == HEAT:
        points = [{"name": n, "text": _row(x)} for n, x in doc["items"].items()]
        if one := got.get("done"):
            x = doc["items"][one]
            lead = f"**{one}**{'은' if _mt._jong(one) else '는'} **속 온도 {x['take']}에 불에서 내려 {x['serve']}**에 먹는 굽기예요. 공식 권장은 63도로 굽고 3분 쉬게 하는 것이에요."

    def ok(text: str) -> bool:
        return not any(o in text for o in outs)

    def rows(items: list[dict]) -> list[dict]:
        return [{"name": r["name"], "text": r["text"]} for r in items if ok(r["name"] + r["text"])]

    steps = rows(v.get("steps") or [])
    if not ok(lead) or not ok(v["title"]) or len(steps) != len(v.get("steps") or []):
        return None  # 순서에서 한 단계가 빠지면 요리가 안 된다
    return {
        "topic": v["title"],
        "answer": lead,
        "foods": [],
        "groups": [],
        "points": rows(points),
        "steps": steps,
        "tip": v["tip"] if ok(v["tip"]) else "",
        "next": [n for n in v["next"] if ok(n)],
        "ask": None,
        "sheet": "집밥",
        "find": v["find"] if ok(v["find"]) else None,
    }


def material(text: str | None, topic: str | None = None) -> list[str]:
    """AI 가 답할 때 볼 자료 문장들. 스테이크 굽기나 남은 와인 이야기가 아니면 빈 목록."""
    t, doc = _t(text), facts()
    group = (
        "스테이크"
        if re.search(r"스테이크", t) and not _NOT.search(t)
        else "와인"
        if re.search(r"(?:남은|남았).*와인|와인.*(?:남은|남았)", t)
        else _group(_t(topic))
    )
    out: list[str] = []
    for v in doc["topics"].values():
        if v["group"] == group and group != "식단":
            out += [v["lead"], v["tip"]]
    if group == "스테이크":
        out += [f"{n}: {_row(x)}" for n, x in doc["items"].items()]
    return [x.replace("**", "") for x in out]
