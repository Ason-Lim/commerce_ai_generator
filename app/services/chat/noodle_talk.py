"""파스타 삶는 양(물·소금·냄비·면수)과 남은 치즈 껍질 카레 우동 (2026-12-30 사용자가 준 제미나이 대화 '대화 계속하기').

'이것도 추가해서 db에 저장하고 대화에 활용해 주세요.'

- 사실은 DB 표 food_report(원본 data/food_reports/noodle/)에만 있다. 답은 food_talk 의 답과 같은 꼴이다 (butter_talk.py 와 같다).
- 사려는 말, 건강 이야기, 버터 소스 이야기, 이름 있는 파스타 레시피는 받지 않는다 — 예전 길 그대로 간다.
"""

from __future__ import annotations

import re

from app.services import food_report
from app.services.chat import butter_talk as _bt
from app.services.chat import mushroom_talk as _mt

TOPIC = "noodle"
AMOUNT = "파스타 계량"
SAUCE = "모양별 소스"
MOST = 70

_PASTA = re.compile(r"파스타|스파게티|링귀니|링귀네|페투치네|펜네|푸실리|탈리아텔레")
_NOT = re.compile(
    r"먹어도|상했|상한|곰팡|냄새|며칠|언제까지|유통\s*기한|소비\s*기한|보관|냉동|냉장|블로그|유튜브|영상|사진|이미지|그림|버터|샐러드|불[었어]|몇\s*분|칼로리"
)
_COUNT = {"한": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6}
_PEOPLE = re.compile(r"(\d{1,2}|한|두|세|네|다섯|여섯)\s*(?:인분|명|사람|인(?![가-힣]))|(둘|셋|넷)이|(혼자)")
# '어울리는 소스 추천해줘'는 상품이 아니라 짝을 묻는 말이다 ('스파게티 소스 추천해줘'는 상품)
_MATCH = re.compile(r"((?:어울리는|어울릴|맞는|맞을)\s*소스)\S*\s*(?:좀\s*)?추천\S*(?:\s*(?:줘|주세요|줄래))?")
_JUST = re.compile(
    r"^(?:그럼|그러면|그리고)?\s*(?:\d{1,2}|한|두|세|네|다섯|여섯)\s*(?:인분|명|사람)\s*(?:은|는|이면|이라면|으로는?|일\s*때는?)?\s*(?:요|어때\S*|얼마\S*)?\s*[?.!~]*$"
)
# 물은 것 하나를 앞에 — (문장에서 찾을 말, 부르는 이름, 칸)
_ONE = (
    (re.compile(r"면수"), "덜어 둘 면수", "keep"),
    (re.compile(r"소금|염도"), "소금", "salt"),
    (re.compile(r"냄비"), "냄비", "pot"),
    (re.compile(r"(?<![가-힣])물(?![가-힣]{2})|물\s*양"), "물", "water"),
    (re.compile(r"면|몇\s*(?:g|그램|그람)"), "면", "dry"),
)


def facts() -> dict:
    return food_report.get(TOPIC)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def talking(topic: str | None) -> bool:
    """바로 앞 이야기가 파스타 삶는 이야기인가."""
    return bool(topic) and "버터" not in topic and topic in {_title(n) for n in facts()["topics"]}


def _title(name: str) -> str:
    if title := facts()["topics"][name].get("title"):
        return title
    return name if re.search(r"파스타|면수|우동", name) else f"파스타 {name}"


def _shape(text: str, topic: str) -> dict:
    """{'shape': '링귀니'} — 면 하나를 짚어 소스를 물었으면 그 면. 여럿이거나 자료에 없는 면이면 빈 사전."""
    if topic != SAUCE:
        return {}
    t = text.replace("링귀네", "링귀니")
    said = [p["name"] for p in facts()["topics"][SAUCE]["points"] if any(w in t for w in p["name"].split("와 "))]
    return {"shape": said[0]} if len(said) == 1 else {}


def people_in(text: str | None) -> int | None:
    m = _PEOPLE.search(_t(text))
    if not m or re.search(r"\d\s*(?:~|-|에서|부터)\s*$", _t(text)[: m.start()]):  # '1~4인분 계량표'는 모두
        return None
    if m[3]:
        return 1
    w = m[1] or m[2]
    n = int(w) if w.isdigit() else _COUNT[w]
    return n if 1 <= n <= 20 else None


def read(text: str | None, topic: str | None = None, asked: bool = False) -> dict | None:
    """{'kind': 'amount', 'people', 'ask'} · {'kind': 'how', 'topic'} 또는 None(맡지 않는 말)."""
    t, live, doc = _MATCH.sub(r"\1 알려줘", _t(text)), talking(topic), facts()["topics"]
    if not 2 <= len(t) <= MOST or _bt._SHOP.search(t) or _mt._HEALTH.search(t) or _mt._REPORT.search(t):
        return None
    for n, v in doc.items():  # 면 모양과 소스, 뭉친 치즈 — '불·버터'가 든 말도 받는다 (2026-12-30)
        if v.get("title") and re.search(v["about"], t) and not _bt._BUY.search(t):
            return {"kind": "how", "topic": n} | _shape(t, n)
    # '물은 얼마나'의 '얼마'는 값이 아니다. '소금 싼 거'처럼 사려는 말은 그대로 거른다
    if _bt._BUY.search(re.sub(r"얼마(?!예|에|야|인)", "", t)) or _NOT.search(t):
        return None
    for n, v in doc.items():  # 다른 말 없이도 알아듣는 것 — 면수, 치즈 껍질 카레 우동
        if v.get("about") and re.search(v["about"], t) and re.search(v["say"], t):
            return {"kind": "how", "topic": n}
    pasta_live = live and "우동" not in topic
    if not (_PASTA.search(t) or pasta_live or "면수" in t) or re.search(r"소스\S*\s*(?:만|레시피)|레시피", t):
        return None
    if pasta_live and _JUST.match(t):
        return {"kind": "amount", "people": people_in(t), "ask": None}
    how = next(
        (n for n, v in doc.items() if v["kind"] == "how" and not v.get("about") and re.search(v["say"], t)), None
    )
    amount = re.search(doc[AMOUNT]["say"], t)
    if how and (not amount or how != "파스타 소금"):
        return {"kind": "how", "topic": how} if _cooks(t) or how != "파스타 소금" else None
    one = next((k for rx, _n, k in _ONE if rx.search(t)), None)
    if amount and one:
        return {"kind": "amount", "people": people_in(t), "ask": one}
    if re.search(r"계량|비율", t):
        return {"kind": "amount", "people": people_in(t), "ask": None}
    return None


def _cooks(t: str) -> bool:
    """'파스타가 짜요'(산 음식 이야기)가 아니라 삶는 소금 이야기인가."""
    return bool(re.search(r"소금|천일염|면수|삶", t))


def _row(v: dict) -> str:
    return (
        f"면 {v['dry']}, {v['pot']}, 물 {v['water']}(적게 잡으면 {v['least']}), "
        f"소금 {v['salt']}(고운 소금 {v['spoon']}), 덜어 둘 면수 {v['keep']}"
    )


def _amount(got: dict) -> tuple[str, list[dict]]:
    doc, n = facts(), got.get("people")
    v = doc["topics"][AMOUNT]
    rows = {x["people"]: x for x in doc["items"].values()}
    if n is None:
        return v["lead"], [{"name": f"{k}인분", "text": _row(x)} for k, x in sorted(rows.items())]
    if n not in rows:
        dry = f"{80 * n}~{100 * n}g"
        return f"**파스타 {n}인분은 면 {dry}, 물 {n}L, 소금 {10 * n}g**이 기본이에요. {v['many']}", [
            {"name": f"{k}인분씩 삶을 때", "text": _row(rows[k])} for k in (2, 3)
        ]
    x = rows[n]
    name = next((name for _rx, name, k in _ONE if k == got.get("ask")), None)
    lead = f"**파스타 {n}인분**은 "
    if name:
        more = f"(고운 소금으로 {x['spoon']})" if got["ask"] == "salt" else ""
        lead += f"**{name} {x[got['ask']]}**{more}{'가' if x[got['ask']].endswith('비') else '이'} 알맞아요."
    else:
        lead += f"**면 {x['dry']}, 물 {x['water']}, 소금 {x['salt']}**이 기본이에요."
    return lead, [
        {"name": "면", "text": x["dry"]},
        {"name": "냄비", "text": x["pot"]},
        {"name": "물", "text": f"{x['water']}, 면수를 진하게 쓰려면 {x['least']}까지 줄여요."},
        {"name": "소금", "text": f"물 {x['water']}에 {x['salt']}, 고운 소금으로 {x['spoon']}"},
        {"name": "덜어 둘 면수", "text": f"{x['keep']}, 오일이나 치즈 파스타 기준이에요."},
    ]


def answer(got: dict, outs: list[str] | None = None) -> dict | None:
    """food_talk 의 답과 같은 꼴. 빼 달라고 한 식품이 든 줄은 적지 않고, 답의 중심이 그것이면 None."""
    outs = [o for o in outs or [] if o]
    name = AMOUNT if got["kind"] == "amount" else got["topic"]
    v = facts()["topics"][name]
    lead, points = _amount(got) if got["kind"] == "amount" else (v["lead"], v.get("points") or [])

    def ok(text: str) -> bool:
        return not any(o in text for o in outs)

    def rows(items: list[dict]) -> list[dict]:
        return [{"name": r["name"], "text": r["text"]} for r in items if ok(r["name"] + r["text"])]

    one = next((p for p in points if p["name"] == got.get("shape")), None)
    if one and ok(one["name"] + one["text"]):  # 물은 면을 맨 앞에, 나머지는 그 아래
        lead, points = f"**{one['name']}**는 {one['text']} {lead}", [p for p in points if p is not one]
    if not ok(lead) or not ok(_title(name)) or outs and len(rows(v.get("steps") or [])) != len(v.get("steps") or []):
        return None  # 순서에서 한 단계가 빠지면 요리가 안 된다
    return {
        "topic": _title(name),
        "answer": lead,
        "foods": [],
        "groups": [],
        "points": rows(points),
        "steps": rows(v.get("steps") or []),
        "tip": v["tip"] if ok(v["tip"]) else "",
        "next": [n for n in v["next"] if ok(n)],
        "ask": None,
        "sheet": "면 요리",
        "find": v["find"],
    }


def material(text: str | None, topic: str | None = None) -> list[str]:
    """AI 가 답할 때 볼 자료 문장들. 파스타를 삶는 이야기가 아니면 빈 목록."""
    t, doc = _t(text), facts()
    if not (_PASTA.search(t) or talking(_t(topic))) or not re.search(
        r"삶|면수|소금|냄비|물\s*(?:양|을|은|에)|알\s*덴테", t
    ):
        return []
    v = doc["topics"]
    out = [v[AMOUNT]["lead"], v[AMOUNT]["tip"], *(f"{n}: {_row(x)}" for n, x in doc["items"].items())]
    for n in ("면수 쓰는 법", "작은 냄비로 삶기"):
        out += [v[n]["lead"], *(f"{p['name']}: {p['text']}" for p in v[n]["points"])]
    return [x.replace("**", "") for x in out]
