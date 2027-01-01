"""브런치 이야기 — 메뉴 고르기·재료와 분량·나라별 차림·보관·바꿔 쓰기·홀랜다이즈 (2027-01-01 사용자: 'db에 저장해 주세요 그리고 대화에 활용해 주세요').

- 사실은 DB 표 food_report(원본 data/food_reports/brunch/)에만 있다. 답은 food_talk 의 답과 같은 꼴이다 (late_night_talk.py 와 같다).
- '브런치'와 고르는 말만 있는 물음, 이 자료에 있는 메뉴의 '재료', 홀랜다이즈 소스를 맡는다.
- 사람 수나 집에 있는 재료를 말하면 끼니 짜는 대화(meal_talk.py)로, '○○ 만드는 법'·'레시피'는 레시피 카드로, 사려는 말은 상품으로 — 예전 길 그대로 간다.
"""

from __future__ import annotations

import re

from app.services import food_report
from app.services.chat import late_night_talk as _ln
from app.services.chat import mushroom_talk as _mt

TOPIC = "brunch"
PICK, MAKE = "브런치 고르기", "재료와 만드는 법"
KEEP = "고르는 법과 보관 방법"
MOST = 60
_BR = re.compile(r"브런[치지]")
_SAUCE = re.compile(r"[홀올]랜다이[즈제스]|[홀올]란다이[즈제스]")
_NOT = re.compile(
    r"찾아|최저가|가격|시세|주문|배송|배달|장바구니|담아|싼|저렴|파는|얼마(?!나)|\d\s*원|만\s*원|상품|제품|브랜드|키트|세트|맛집|식당|레스토랑|뷔페|예약|근처|카페(?!\s*(?:처럼|스타일|느낌))"
    r"|상했|상한|상하|곰팡|블로그|유튜브|영상|사진|이미지|그림|알레르기|와인|맥주|샴페인|칵테일|강아지|고양이|먹어도|먹여|말고|빼고|없는\s*(?:걸|거|것|메뉴)"
)
# 끼니 짜는 대화가 맡는 말 — 먹을 사람 수, 먹겠다는 말, 집에 있는 재료, 며칠치
_KID = re.compile(
    r"(?:아이|유아)(?:들|랑|와|가|를|도)?(?![가-힣])"
)  # '아이랑 먹을 브런치'는 건강 물음이 아니라 누구와 먹는지다
_MEAL = re.compile(
    r"싶|(?:거|것|건)(?:야|예요|에요)|건데|려고|할래|\d\s*(?:명|인분|일|끼)|(?:둘|셋|넷|다섯)(?:이|만|이서)?(?=\s|$)|짜\s*(?:줘|주|볼)|식단|있어(?:요)?\s*[.!~]*$|밖에\s*없|있는\s*(?:재료|걸|거|것)|재료(?:로|들로)\s|먹을게"
)
_MORE = re.compile(
    r"(?<![가-힣])식(?![가-힣])|식으로|재료|어떻게|해졌|몽글몽글|분리된|됐어|됐는데|어울리는|주말|토요일|일요일|휴일|생신|생일|됐|먹었|먹으면|차림|차리는|차릴|상차림|만드는|만들|끓이는|만에|방법|법|고르기|이야기|먹는|쓰는|쓸|되면|되는|되|돼|그래|하지|홈|목록|하면|하려면|대해|대해서|정보|설명|궁금|해요|나요|할|수|소스|해서|때문|있는|있을|때는|집에서|맛있는|예쁜|요리|비슷한|같은|더|다른|준비|필요한|한국인|한국"
)


def facts() -> dict:
    return food_report.get(TOPIC)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _dish(text: str) -> dict | None:
    """문장에 적힌 메뉴 — 가장 길게 맞는 이름."""
    hits = [(len(m.group()), d) for d in facts()["dishes"] if (m := re.search(d["say"], text))]
    return max(hits, key=lambda x: x[0])[1] if hits else None


def _item(text: str) -> str | None:
    return next((n for n, v in facts()["items"].items() if re.search(v["say"], text)), None)


def dish_title(d: dict) -> str:
    return f"{d['title']} {MAKE}"


def talking(topic: str | None) -> bool:
    if not topic:
        return False
    doc = facts()
    return (
        any(v["title"] == topic for v in doc["topics"].values())
        or any(dish_title(d) == topic for d in doc["dishes"])
        or topic.startswith("브런치 재료 ")
    )


def _only(text: str, *patterns: str) -> bool:
    """아는 말을 덜어 내면 남는 것이 없는가 — 다른 식품이나 조건이 남으면 이 자료가 맡을 말이 아니다."""
    for p in patterns:
        if p:
            text = re.sub(rf"(?:{p})", " ", text)
    return not re.search(r"[가-힣A-Za-z]", _ln._CARRY.sub("", _MORE.sub(" ", text)))


def _sauce(t: str, on: bool) -> dict | None:
    """홀랜다이즈 — '왜 분리돼?'는 까닭이, '분리됐어'는 되살리는 법이 먼저다."""
    doc = {n: v for n, v in facts()["topics"].items() if v.get("sauce")}
    key = "about" if _SAUCE.search(t) else "live"
    if key == "live" and not on or "추천" in t:
        return None
    hits = [n for n, v in doc.items() if re.search(v[key], t)]
    if not _only(
        t, _SAUCE.pattern, *(v["about"] for v in doc.values()), r"에그\s*베네딕트|달걀|계란|노른자|버터|레몬즙"
    ):
        return None
    if not hits:
        return {"kind": "how", "topic": "홀랜다이즈 만들기"} if key == "about" else None
    order = ["홀랜다이즈 원리", "홀랜다이즈 되살리기", "홀랜다이즈 만들기"]
    if re.search(r"어떻게|살리|살려|됐|했|망", t) and "홀랜다이즈 되살리기" in hits:
        order = order[1:] + order[:1]
    return {"kind": "how", "topic": min(hits, key=order.index)}


def read(text: str | None, topic: str | None = None, asked: bool = False) -> dict | None:
    """{'kind': 'how'|'dish'|'item'|'swap', ...} 또는 None(맡지 않는 말)."""
    t = _t(text)
    if not 2 <= len(t) <= MOST or _NOT.search(t) or _mt._HEALTH.search(_KID.sub(" ", t)) or _mt._REPORT.search(t):
        return None
    doc, on = facts(), talking(topic)
    topics = {n: v for n, v in doc["topics"].items() if not v.get("sauce")}
    named, sauce = bool(_BR.search(t)), bool(_SAUCE.search(t))
    if sauce or (on and "홀랜다이즈" in (topic or "") and not named and not _dish(t)):
        if (got := _sauce(t, on)) or sauce:
            return got
    if (named or on) and not _MEAL.search(t) or re.search(r"재료", t) and not _MEAL.search(t):
        d = _dish(t)
        if d and (named or on or MAKE in t or not d.get("common")):
            asks = bool(re.search(r"재료", t))
            card = bool(re.search(r"레시피|만드는|만들|끓이는", t)) and not asks
            plain = on and not card and len(t) <= 25
            if (asks or plain or named and not card) and _only(
                t, re.escape(d["title"]), _BR.pattern, d["say"], "재료|준비물|분량"
            ):
                return {"kind": "dish", "dish": d["name"]}
            return None
    if not named:
        if not on or len(t) > 25 or _MEAL.search(t):
            return None
        if item := _item(t):
            say = doc["items"][item]["say"]
            if re.search(r"대신|대체|바꿔", t) and _only(t, say, "대신|대체|바꿔|넣|써"):
                return {"kind": "swap", "item": item}
            if re.search(r"보관|고르|얼려|얼리|며칠|오래|냉장|냉동", t) and _only(
                t, say, "보관|고르는|고르|골라|얼려|얼리|며칠|오래|냉장고|냉장|냉동실|냉동|어떻게|둬|두"
            ):
                return {"kind": "item", "item": item}
        name = next(
            (
                n
                for n, v in topics.items()
                if v.get("live") and re.search(v["live"], t) and _only(t, v["live"], v["about"])
            ),
            None,
        )
        return {"kind": "how", "topic": name} if name else None
    if _MEAL.search(t):
        return None
    hits = [n for n, v in topics.items() if n != PICK and re.search(v["about"], t)]
    if hits:
        # '겨울에 아이랑 먹을 간단한 브런치' — 자료에 먼저 적힌 것보다 더 길게 맞은 것이 그 물음의 중심이다
        name = max(hits, key=lambda n: max(len(m.group()) for m in re.finditer(topics[n]["about"], t)))
        return {"kind": "how", "topic": name} if _only(t, _BR.pattern, *(topics[n]["about"] for n in hits)) else None
    return {"kind": "how", "topic": PICK} if _only(t, _BR.pattern, topics[PICK]["about"]) else None


# ── 답 ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
_SAME = (
    ("달걀", "계란", "노른자", "수란", "에그", "마요네즈"),
    ("우유", "유제품", "치즈", "버터", "생크림", "크림", "요거트", "리코타"),
    ("견과", "견과류", "땅콩", "호두", "아몬드", "페스토"),
    ("돼지고기", "햄", "베이컨", "잠봉", "프로슈토", "초리조"),
    ("해산물", "새우", "연어", "전복", "명란"),
)
_WIDE = {"달걀", "계란", "유제품", "견과", "견과류", "돼지고기", "해산물"}


def _outs(outs: list[str] | None) -> list[str]:
    """빼 달라고 한 식품 — '계란'은 '달걀'로 적힌 줄도, '유제품'은 치즈가 든 줄도 가린다."""
    got = [o for o in outs or [] if o]
    for o in list(got):
        if o in _WIDE:
            got += next(s for s in _SAME if o in s)
    return list(dict.fromkeys(got))


_CAN_SKIP = ("더하면 좋은 것", "골라 넣기", "속재료")


def _has(d: dict, outs: list[str]) -> bool:
    """꼭 들어가는 재료에 빼 달라고 한 식품이 있는가."""
    words = " ".join([d["title"], *d.get("has", []), *(n["text"] for n in d["need"] if n["name"] not in _CAN_SKIP)])
    return any(o in words for o in outs)


SAFE = "노른자가 흐르게 익히는 {what}예요. 식약처는 달걀을 속 온도 75도에서 1분 이상 익히라고 권해요. 아이와 어르신, 몸이 약하신 분은 노른자까지 굳게 익혀 드세요."
ROUGH = "분량은 시작값이니 맛을 보며 맞춰요."


def _say(title: str, lead: str, points: list, steps: list, tip: str, nexts: list, find: str | None, ask=None) -> dict:
    return {
        "topic": title,
        "answer": lead,
        "foods": [],
        "groups": [],
        "points": points,
        "steps": steps,
        "tip": tip,
        "next": nexts,
        "ask": ask,
        "sheet": "브런치",
        "find": find or None,
    }


def _dish_answer(d: dict, outs: list[str]) -> dict | None:
    if _has(d, outs):
        return None  # 빼 달라고 한 재료가 든 메뉴 — 그 재료를 빼고 다시 짜는 레시피 길로 간다
    name = d["title"]

    def ok(text: str) -> bool:
        return not any(o in text for o in outs)

    tip = " ".join(
        x
        for x in (
            d["tip"] if ok(d["tip"]) else "",
            ROUGH if d.get("rough") else "",
            SAFE.format(what="요리") if d.get("runny") else "",
        )
        if x
    )
    return _say(
        dish_title(d),
        f"**{name}** {d['serves']} 재료와 순서예요.",
        [dict(x) for x in d["need"] if ok(x["text"])],
        [dict(x) for x in d["steps"]],
        tip,
        [f"{name} 레시피", *d["next"]],
        d["find"],
    )


def answer(got: dict, outs: list[str] | None = None) -> dict | None:
    """food_talk 의 답과 같은 꼴. 빼 달라고 한 식품이 든 줄과 메뉴는 적지 않고, 답의 중심이 그것이면 None."""
    outs, doc = _outs(outs), facts()

    def ok(text: str) -> bool:
        return not any(o in text for o in outs)

    dishes = {d["name"]: d for d in doc["dishes"]}
    if got["kind"] == "dish":
        return _dish_answer(dishes[got["dish"]], outs)
    if got["kind"] in ("item", "swap"):
        n, v = got["item"], doc["items"][got["item"]]
        if not ok(n) and got["kind"] == "item":
            return None
        if got["kind"] == "swap":
            lead = f"**{n}** 대신이라면, {v['swap']}"
            title, nexts = f"브런치 재료 {n} 바꿔 쓰는 방법", ["브런치 재료 바꿔 쓰는 방법", "간단한 브런치 종류"]
            return (
                _say(title, lead, [], [], "짠맛과 물기가 달라지니 맛을 보며 간을 맞춰요.", nexts, None)
                if ok(v["swap"])
                else None
            )
        points = [{"name": "고를 때", "text": v["pick"]}, {"name": "보관", "text": v["keep"]}]
        nexts = ["브런치 재료 보관 방법", "브런치 남은 재료 쓰는 법"]
        tip = "포장에 적힌 기한이 더 짧으면 그쪽을 따라요."
        return _say(
            f"브런치 재료 {n} {KEEP}",
            f"**{n}**{'은' if _mt._jong(n) else '는'} 이렇게 고르고 두면 돼요.",
            points,
            [],
            tip,
            nexts,
            None,
        )
    v = doc["topics"][got["topic"]]
    if not ok(v["lead"]) or any(_has(dishes[n], outs) for n in v.get("fixed", [])):
        return None
    points = []
    for p in v["points"]:
        names = [dishes[n]["title"] for n in p.get("dishes", []) if not _has(dishes[n], outs)]
        text = p.get("text") or ", ".join(names)
        if text and ok(p["name"] + text):
            points.append({"name": p["name"], "text": text + ("" if text.endswith((".", "요")) else ".")})
    if got["topic"] == PICK:
        now = doc["topics"][f"{_ln.season()} 브런치"]["now"]
        points += [{"name": "이 철에는", "text": now}] if ok(now) else []
    if not points:
        return None

    def fits(n: str) -> bool:
        d = _dish(n) if n.endswith(MAKE) else None
        return ok(n) and not (d and _has(d, outs))

    tip = " ".join(
        x for x in (v["tip"] if ok(v["tip"]) else "", SAFE.format(what="소스") if v.get("runny") else "") if x
    )
    return _say(v["title"], v["lead"], points, [dict(x) for x in v.get("steps", [])], tip, [n for n in v["next"] if fits(n)],
                v["find"] if v["find"] and ok(v["find"]) else None, v.get("ask"))  # fmt: skip


def material(text: str | None, topic: str | None = None) -> list[str]:
    """AI 가 답할 때 볼 자료 문장들. 브런치 이야기가 아니면 빈 목록."""
    t, doc = _t(text), facts()
    if not (_BR.search(t) or _SAUCE.search(t) or talking(_t(topic))):
        return []
    out: list[str] = []
    if d := _dish(t) or _dish(_t(topic)):
        out += [
            f"{d['title']} {d['serves']}",
            *(f"{x['name']}: {x['text']}" for x in [*d["need"], *d["steps"]]),
            d["tip"],
        ]
        out += [SAFE.format(what="요리")] if d.get("runny") else []
    sauce = bool(_SAUCE.search(t + _t(topic)))
    hits = [
        v
        for n, v in doc["topics"].items()
        if n != PICK and bool(v.get("sauce")) == sauce and (re.search(v["about"], t) or v["title"] == topic)
    ]
    for v in hits[:3] or ([] if d else [doc["topics"]["간단한 브런치"], doc["topics"][f"{_ln.season()} 브런치"]]):
        out += [v["lead"], *(f"{p['name']}: {p.get('text') or ', '.join(p['dishes'])}" for p in v["points"]), v["tip"]]
    return [x.replace("**", "") for x in out if x]
