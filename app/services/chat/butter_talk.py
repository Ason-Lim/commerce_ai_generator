"""버터에 대해 묻는 말 — 종류 · 나라별 · 차이 · 요리에 맞는 버터 · 보관 · 만드는 법 (2026-12-30 사용자가 준 버터 자료 3개).

'db에 저장하고 대화할때 활용해 주세요.'

나눈 일 (rice_cake_talk.py 와 같다)
- 사실은 DB 표 food_report(원본 data/food_reports/butter/)에만 있다. 버터·요리·요령을 더할 때 코드를 고치지 않는다.
- 자료로 답할 수 있는 물음은 AI 없이 바로 답한다 (read → answer). 그 밖의 버터 이야기는 AI(food_talk)가 material() 을 함께 받는다.
- 사려는 말, 건강 이야기, 상했는지, 땅콩버터·버터구이처럼 버터가 아닌 식품, '버터 대신 마가린'은 받지 않는다 — 예전 길 그대로 간다.
"""

from __future__ import annotations

import re

from app.services import food_report
from app.services.chat import mushroom_talk as _mt
from app.services.chat import rice_cake_talk as _rc

TOPIC = "butter"
MOST = 60
PLAIN = "스위트크림 버터"  # '버터와 가공버터 차이'의 그냥 버터

_BUY = re.compile(
    r"찾아|추천|구매|구입|주문|최저가|가격|시세|얼마|파는|파나|팔아|배송|장바구니|살까|살만|사고\s*싶|사\s*(?:줘|야|려)|싼|저렴|비싸|비싼|\d\s*원|만\s*원|할인|리뷰|후기|선물|요즘|뜨는|떴|세트|밀키트|키트"
)
_SHOP = re.compile(r"상품|제품|브랜드|상표")
_NOT = re.compile(
    r"인분|먹어도|상했|상한|상하|곰팡|쩐내|산패|냄새|며칠|언제까지|얼마나\s*오래|유통\s*기한|소비\s*기한|유당|역사|유래|블로그|유튜브|영상|사진|이미지|그림|마가린|쇼트닝|없이|없는|없어|말고|빼고|안\s*(?:들어|넣)"
)
# 버터가 아닌 것과, 버터가 이름에 든 요리·과자
_OTHER = re.compile(
    r"(?:땅콩|피넛|아몬드|캐슈|카카오|코코아|시어|애플|사과|호두|잣|바디)\s*버터|버터\s*(?:구이|쿠키|떡|링|치킨|밀크|와플|스카치|넛|맛|향|볶음|새우|오징어|프레첼|롤|바\b|카레|감자|옥수수|갈릭|소스(?!\S*\s*(?:분리|갈라|안\s*섞|겉돌))|나이프|케이스|커피|헤드|플라이)"
)
_WHICH = re.compile(r"뭐|뭘|무엇|무언|뭔|어떤|어느|무슨|종류")
_FITS = re.compile(r"좋|맞|어울|넣|써|쓰|쓸|발라|나[아은을]")
_ASKS = re.compile(r"제일|가장|더\s|뭐|뭘|무엇|무슨|어떤|어느")
_FILL = re.compile(
    r"그럼|그러면|그리고|혹시|근데|저기|버터|이거|그거|이건|그건|집에서|직접|각각|제대로|맛있게|쉽게|오래|개봉한|개봉|뜯은|먹다|쓰다|남은|방법|종류|특징|차이|순서|과정|요령|어떻게|무엇|어떤|뭐|뭘|좋은|좋아|좋을까|몇\s*도|온도|봐야|볼까|볼\s|알아|확인|되나|되는|해야|하는|하나|하면|하려면|해도|하지|할까|두면|둬|만드는|만들|있어|있나|있는지|알려|설명|궁금|정리|주세요|줘|돼|되|될까|실패\s*없이|실온에|해|법|지|죠|요|은|는|을|를|도|이|가|인지|에서|의|에|와|과|랑|로|으로|들|좀|잘|각|다|게|수|할|때|고|나|까|면|하|및|[\s?.!~,·]"
)
_USE = re.compile(
    r"^(?:은|는|이|가)?\s*(?:어때\S*|(?:주로\s*)?(?:어디에|어디다|어떻게|언제)\s*(?:써|쓰|먹|넣)\S*|(?:쓰임|용도)\S*(?:\s*\S*(?:알려|뭐)\S*)?(?:\s*(?:줘|주세요))?)\s*[?.!~]*$"
)
_CARRY = re.compile(
    r"(?:에는|에선|에|엔|은|는|용은|용|할\s*때는?|구울\s*때는?|만들\s*때는?|에\s*쓸\s*거\S*)\s*(?:요|뭐\S*|어떤\S*|어때\S*)?(?:\s*\S{1,5})?\s*[?.!~]*$"
)


def facts() -> dict:
    return food_report.get(TOPIC)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _full(text: str, live: bool) -> str:
    """'가염이랑 무염 버터 차이' — 버터 이야기에서는 줄여 부른 말도 버터로 읽는다."""
    if "버터" in text or live:
        text = re.sub(r"(가염|무염)(?!\s*(?:발효\s*)?버터)", r"\1 버터", text)
    return text


def names_in(text: str | None) -> list[str]:
    """문장에 적힌 버터 — 적힌 순서대로."""
    t, found = _full(_t(text), False), []
    if _OTHER.search(t):
        return []
    for n, v in facts()["items"].items():
        if m := re.search(v["say"], t):
            found.append((m.start(), n))
    return [n for _a, n in sorted(found)]


def dish_in(text: str | None) -> dict | None:
    t = _t(text)
    return next((d for d in facts()["dishes"] if re.search(d["say"], t)), None)


def talking(topic: str | None) -> bool:
    """바로 앞 이야기가 이 자료의 이야기인가 — 답의 주제에는 늘 '버터'가 들어간다."""
    return bool(topic) and "버터" in topic and not _OTHER.search(topic)


def _pair(names: list[str]) -> dict | None:
    return next((p for p in facts()["pairs"] if set(p["of"]) == set(names)), None)


def _left(text: str, *says: str) -> str:
    """아는 말을 지우고 남은 것 — '버터 넣은 빵 보관법'처럼 다른 식품 이야기면 무언가 남는다."""
    for s in says:
        text = re.sub(s, " ", text)
    return _FILL.sub("", text)


def _how(t: str, names: list[str]) -> str | None:
    """하는 법. '○○ 만드는 법'은 그 버터의 것만 — 이름 없는 '버터 만드는 법'은 집에서 만드는 법이다."""
    says = [facts()["items"][n]["say"] for n in names]
    for n, v in facts()["topics"].items():
        if v["kind"] != "how" or v.get("swap") or not re.search(v["say"], t):
            continue
        named = bool(v.get("names")) and bool(re.search(v["names"], t))
        if v.get("made") or v.get("only"):
            if v["of"] and not (set(names) & set(v["of"]) or named) or not v["of"] and names:
                continue
        extra = [x for x in (v["names"] if named else None, v.get("also")) if x]
        dish = [d["say"] for d in facts()["dishes"]] if v.get("of") == [] and not v.get("made") else []
        if not _left(
            t,
            *extra,
            *says,
            *dish,
            v["say"] if v.get("made") else rf"(?:{v['say']})[가-힣]*",
            r"재료|언제|넣|레시피|소스|살리\S*|면수|치즈",
        ):
            return n
    return None


def read(text: str | None, topic: str | None = None, asked: bool = False) -> dict | None:
    """{'kind': list·pair·how·dish·want·one, ...} 또는 None(맡지 않는 말).

    topic: 바로 앞 이야기 — '보관은 어떻게 해?'처럼 이름 없이 이어 묻는 말을 버터 이야기로 읽는다.
    asked: 방금 우리가 물은 것에 대한 대답인가 — '크루아상'."""
    t, live, doc = _t(text), talking(topic), facts()
    if not 2 <= len(t) <= MOST or _BUY.search(t) or _mt._HEALTH.search(t) or _mt._REPORT.search(t):
        return None
    t = _full(t, live)
    if _OTHER.search(t) or _NOT.search(t):
        return None
    names, dish = names_in(t), dish_in(t)
    if asked and live and dish:
        return {"kind": "dish", "dish": dish["name"]}
    if not (names or live or "버터" in t):
        return None
    if {"가염 버터", "무염 버터"} <= set(names):
        for n, v in doc["topics"].items():
            if v.get("swap") and re.search(v["say"], t):
                return {"kind": "how", "topic": n}
    elif re.search(r"대신|대체", t):
        return None  # '버터 대신 뭐 써?' — 버터가 아닌 것을 묻는다
    for n, v in doc["topics"].items():  # '국가별 버터 상품 및 특징' — 상품이라고 해도 사려는 말이 아니다
        if (
            v.get("wide")
            and re.search(v["say"], t)
            and not names
            and (_WHICH.search(t) or re.search(r"특징|알려|차이|소개", t))
        ):
            if not _left(t, rf"(?:{v['say']})[가-힣]*", _SHOP.pattern, r"별|대표\S*"):
                return {"kind": "list", "topic": n}
    if _SHOP.search(t):
        return None
    if _rc._DIFF.search(t):
        two = names
        if len(names) == 1 and re.search(
            r"(?:^|그냥\s*|\s)버터\s*(?:와|랑|하고|이랑|,|vs)|(?:과|와|랑|하고)\s*(?:그냥\s*)?버터(?=\s|의|는|차|$)", t
        ):
            two = [PLAIN, names[0]]
        if len(two) == 2 and dish is None and _pair(two):
            return {"kind": "pair", "of": two}
    if len(names) <= 1 and (how := _how(t, names)):
        return {"kind": "how", "topic": how}
    if dish and len(names) == 2 and re.search(r"야\b|아니면|중에|좋|맞|[?]", t):  # '스콘에는 무염버터야 가염버터야?'
        return {"kind": "dish", "dish": dish["name"]}
    if dish and (("버터" in t and _WHICH.search(t) and _FITS.search(t)) or re.search(r"맞는\s*버터\s*종류", t)):
        return {"kind": "dish", "dish": dish["name"]}
    if live and dish and "버터" not in t and _CARRY.match(re.sub(dish["say"], "", t, count=1).strip()) and len(t) <= 16:
        return {"kind": "dish", "dish": dish["name"]}
    if len(names) > 1 or dish:
        return None
    if not names and _ASKS.search(t):
        for w in doc["wants"]:
            if re.search(w["say"], t) and not _left(
                t, rf"(?:{w['say']})[가-힣]*", r"제일|가장|더|중에서?|건|것|거|게|야"
            ):
                return {"kind": "want", "want": w["name"]}
    if len(names) == 1:
        rest = re.sub(doc["items"][names[0]]["say"], "", t, count=1).strip()
        return {"kind": "one", "name": names[0]} if rest and (_rc._WHAT.match(rest) or _USE.match(rest)) else None
    for n, v in doc["topics"].items():
        if v["kind"] == "list" and "버터" in t and re.search(v["say"], t) and not _left(t, rf"(?:{v['say']})[가-힣]*"):
            return {"kind": "list", "topic": n}
    return None


def _ga(word: str) -> str:
    return "이" if _mt._jong(word) else "가"


def _title(p: dict) -> str:
    a, b = p["of"]
    return p.get("title") or f"{a}{'과' if _mt._jong(a) else '와'} {b} 차이"


def answer(got: dict, outs: list[str] | None = None) -> dict | None:
    """food_talk 의 답과 같은 꼴. 빼 달라고 한 식품이 든 줄은 적지 않고, 답의 중심이 그것이면 None."""
    outs, doc, kind = [o for o in outs or [] if o], facts(), got["kind"]

    def ok(text: str) -> bool:
        return not any(o in text for o in outs)

    def rows(items: list[dict]) -> list[dict]:
        return [{"name": r["name"], "text": r["text"]} for r in items if ok(r["name"] + r["text"])]

    out = {"foods": [], "groups": [], "points": [], "steps": [], "tip": "", "next": [], "ask": None, "sheet": "버터"}
    if kind in ("list", "how"):
        v = doc["topics"][got["topic"]]
        groups = [
            {
                "name": g["name"],
                "items": rows(
                    [{"name": n, "text": f"{doc['items'][n]['what']} {doc['items'][n]['use']}"} for n in g["rows"]]
                ),
            }
            for g in v.get("groups") or []
        ]
        topic = got["topic"] if "버터" in got["topic"] else f"버터 {got['topic']}"
        out |= {"topic": topic, "answer": v["lead"], "groups": [g for g in groups if g["items"]]}
        out |= {"points": rows(v.get("points") or []), "steps": rows(v.get("steps") or [])}
    elif kind == "pair":
        v = _pair(got["of"])
        out |= {"topic": _title(v), "answer": v["say"], "points": rows(v["points"])}
    elif kind == "dish":
        v = next(d for d in doc["dishes"] if d["name"] == got["dish"])
        if not (pick := [n for n in v["pick"] if ok(n)]):
            return None
        points = [{"name": n, "text": doc["items"][n]["what"]} for n in pick]
        out |= {
            "topic": f"{v['name']}에 맞는 버터",
            "answer": f"**{v['name']}**에는 **{', '.join(pick)}**{_ga(pick[-1])} 잘 어울려요. {v['why']}",
            "points": rows([*points, {"name": "쓰는 요령", "text": v["how"]}]),
            "next": _next_of(v["name"]),
        }
    else:
        w = next(x for x in doc["wants"] if x["name"] == got["want"]) if kind == "want" else None
        name = w["of"] if w else got["name"]
        v = doc["items"][name]
        pair = next((p for p in doc["pairs"] if name in p["of"]), None)
        more = [{"name": "알아 둘 것", "text": v["more"]}] if v.get("more") else []
        first = [{"name": "특징", "text": v["what"]}] if w else []
        out |= {
            "topic": f"{name} 특징",
            "answer": f"**{w['name']}**를 찾으시면 **{name}**{_ga(name)} 잘 맞아요. {w['why']}"
            if w
            else f"**{name}**: {v['what']}",
            "points": rows([*first, {"name": "어울리는 쓰임", "text": v["use"]}, *more]),
            "next": [*([_title(pair)] if pair else []), "버터 고르는 법", "버터 종류"],
        }
        v = dict(v, find=v.get("find") or name)
    if kind in ("list", "pair", "how"):
        out |= {"tip": v["tip"] if ok(v["tip"]) else "", "next": [n for n in v["next"] if ok(n)]}
        if (ask := v.get("ask")) and (picks := [c for c in ask["choices"] if ok(c)]):
            out["ask"] = {"q": ask["q"], "choices": picks}
    out["find"] = v["find"]
    return out if ok(out["answer"]) else None


def _next_of(dish: str) -> list[str]:
    own = {
        "휘낭시에": "태운 버터 만드는 법",
        "스테이크": "스테이크에 버터 끼얹는 법",
        "파스타": "버터 소스 분리됐을 때 살리는 법",
        "쿠키": "버터 부드럽게 녹이는 법",
        "생선구이": "가향 버터 만드는 법",
        "감자구이": "가향 버터 만드는 법",
    }
    return [own.get(dish, "버터 고르는 법"), "버터 보관하는 법"]


def material(text: str | None, topic: str | None = None, most: int = 1900) -> list[str]:
    """AI 가 답할 때 볼 자료 문장들. 버터 이야기가 아니면 빈 목록."""
    t, doc = _t(text), facts()
    live = talking(_t(topic))
    if _OTHER.search(t) or not ("버터" in t or live):
        return []
    t = _full(t, live)
    names, out = names_in(t), []
    if dish := dish_in(t):
        out.append(f"{dish['name']}에 어울리는 버터: {', '.join(dish['pick'])}. {dish['why']} {dish['how']}")
    for p in doc["pairs"]:
        if set(p["of"]) <= set(names):
            out += [p["say"], *(f"{x['name']}: {x['text']}" for x in p["points"])]
    for v in doc["topics"].values():
        if v["kind"] == "how" and not v.get("swap") and re.search(v["say"], t):
            if v.get("of") and not (set(names) & set(v["of"]) or v.get("names") and re.search(v["names"], t)):
                continue
            out += [v["lead"], *(f"{x['name']}: {x['text']}" for x in v.get("steps") or v["points"]), v["tip"]]
            break
    for n in names or [r for g in doc["topics"]["버터 종류"]["groups"] for r in g["rows"]]:
        v = doc["items"][n]
        out.append(" ".join([f"{n}: {v['what']}", v["use"], v.get("more") or ""]).strip())
    kept, size = [], 0
    for r in dict.fromkeys(x.replace("**", "") for x in out):
        if (size := size + len(r)) > most:
            break
        kept.append(r)
    return kept
