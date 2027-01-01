"""떡국 떡과 떡볶이 떡에 대해 묻는 말 — 종류 · 차이 · 요리에 맞는 떡 · 불리기 · 끓이기 · 보관 (2026-12-29 사용자가 준 '떡국 떡 종류' 자료).

'이 데이터도 db에 저장하고 고객이 대화에 사용해 주세요.'

나눈 일
- 사실은 DB 표 food_report(원본 data/food_reports/rice_cake/)에만 있다. 떡·요리·요령을 더할 때 코드를 고치지 않는다.
- 자료로 답할 수 있는 물음은 AI 없이 바로 답한다 (read → answer). 답은 food_talk 의 답과 같은 꼴이라 되묻기와 '네' 잇기가 그대로 된다.
- 그 밖의 떡 이야기는 AI(food_talk)가 답하되 material() 이 고른 자료를 함께 받는다.
- 사려는 말, 레시피, 상했는지, 건강 이야기, 인절미 같은 다른 떡은 받지 않는다 — 예전 길 그대로 간다.
"""

from __future__ import annotations

import re

from app.services import food_report
from app.services.chat import mushroom_talk as _mt
from app.services.commerce import raw_facts

TOPIC = "rice_cake"
KINDS = "떡국 떡 종류"
MOST = 60

_BUY = re.compile(
    r"찾아|구매|구입|주문|최저가|가격|시세|얼마|파는|파나|팔아|상품|제품|배송|장바구니|살까|살만|사고\s*싶|사\s*(?:줘|야|려)|싼|저렴|비싸|비싼|\d\s*원|만\s*원|할인"
    r"|브랜드|리뷰|후기|선물|유행|요즘|뜨는|떴|세트|밀키트|키트"
)
_NOT = re.compile(
    r"레시피|만드는|만들어\s*(?:줘|주|먹)|만들기|인분|먹어도|상했|상한|상하|곰팡|쉰|쉬었|냄새|끈적|며칠|언제까지|얼마나\s*오래|유통기한|소비기한|칼로리"
    r"|글루텐|밀가루\s*(?:없|안|빼|못)|유래|역사|왜\s*먹|블로그|유튜브|영상|에어\s*프라이어|전자\s*레인지"
)
_PIC = re.compile(r"사진|이미지|그림")
_WHICH = re.compile(r"뭐|뭘|무엇|무언|뭔|어떤|어느|무슨|종류")
_KINDS = re.compile(r"종류|어떤\s*(?:게|것|거|떡)|뭐가\s*있|무엇이\s*있|뭐\s*있|무슨\s*떡")
_WITH = re.compile(
    r"떡(?:으로|이랑|랑|하고)\s|요리|음식|재료|같이|함께|곁들|반찬|고명|육수"
)  # '떡국 떡으로 뭐 해 먹지?'는 종류를 묻는 말이 아니다
_DIFF = re.compile(
    r"차이|달라|다른가|다른\s*(?:점|거|건)|다르|비교|vs|중\s*(?:에\s*)?(?:뭐|어)|뭐가|어느|어떤\s*(?:게|것)|아니면",
    re.I,
)
# 떡 이름을 뺀 나머지가 '…이 뭐예요?'·'…은 뭐가 달라요?'·'… 특징 알려줘'뿐일 때
_WHAT = re.compile(
    r"^(?:그럼|그러면|근데|혹시)?\s*(?:이|가|은|는|이란|란|의|에)?\s*"
    r"(?:(?:대체\s*)?(?:뭐|뭔|무엇|무언|무슨|어떤)\S*(?:\s*(?:떡|거|건|달|다르|특별)\S*)?|(?:대해|대해서|특징|설명)\S*(?:\s*\S*(?:알려|설명|소개|궁금|뭐)\S*)?(?:\s*(?:줘|주세요))?)\s*[?.!~]*$"
)
_MORE = re.compile(
    r"그럼|그러면|그리고|혹시|근데|이거|그거|이건|그건|이\s*떡|그\s*떡|떡|은|는|을|를|도|이|가|좀|어떻게|하는|해야|하면|해도|해|하나요|하죠|둬|두면|두나요|방법|법|알려|줘|주세요|돼|되나요|될까요?|요|오래|안|[\s?.!~]"
)
_TTEOK = re.compile(r"(?<![가-힣])떡(?!국|볶|만|라면|꼬치|강정|구이|갈비|튀김|케이크)")
_FITS = re.compile(r"좋|맞|어울|넣|써|쓰|골라|추천|나[아은을]")


def facts() -> dict:
    return food_report.get(TOPIC)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def names_in(text: str | None) -> list[str]:
    """문장에 적힌 떡 — 적힌 순서대로. '현미 떡국 떡'을 '떡국 떡'으로도 세지 않게 긴 이름이 이긴다."""
    t = _t(text)
    spans = [(m.start(), m.end(), n) for n, v in facts()["items"].items() for m in re.finditer(v["say"], t)]
    kept = [
        s
        for s in spans
        if not any(o is not s and o[0] <= s[0] and s[1] <= o[1] and o[1] - o[0] > s[1] - s[0] for o in spans)
    ]
    return list(dict.fromkeys(n for _a, _b, n in sorted(kept)))


def dish_in(text: str | None) -> dict | None:
    """어떤 요리에 넣는 이야기인가 — 떡 이름에 든 '떡국'·'떡볶이'는 요리로 읽지 않는다."""
    t = _t(text)
    for v in facts()["items"].values():
        t = re.sub(v["say"], " ", t)
    return next((d for d in facts()["dishes"] if re.search(d["say"], t)), None)


_SHOP = re.compile(
    r"찾아|추천|골라\s*(?:줘|주)|최저가|가격|시세|주문|배송|장바구니|담아|싼|저렴|파는\s*(?:곳|데)|얼마(?!나)|\d\s*원|블로그|유튜브|영상|사진|이미지|그림|칼로리|유래|역사"
)
_CARE = re.compile(r"먹어도|상했|상한|곰팡|쉰|냄새|임신|아기|아이|당뇨|알레르기|부작용")


def _craft(text: str, live: bool) -> str | None:
    """만드는 법·덜 굳게 하는 법·고르는 법·주정 (2026-12-30 사용자가 준 조랭이떡 자료). 사려는 말과 먹어도 되는지는 받지 않는다."""
    if _SHOP.search(text) or _CARE.search(text):
        return None
    for n, v in facts()["topics"].items():
        if v.get("about") and (re.search(v["about"], text) or live and v.get("live") and re.search(v["live"], text)):
            return n
    return None


def _title(name: str, v: dict) -> str:
    return v.get("title") or f"{'떡국 떡' if v.get('made') else v['find']} {name}"


def _pair(names: list[str]) -> dict | None:
    return next((p for p in facts()["pairs"] if set(p["of"]) == set(names)), None)


def _how(text: str) -> str | None:
    return next(
        (
            n
            for n, v in facts()["topics"].items()
            if v["kind"] == "how"
            and v.get("say")
            and not v.get("pair")
            and not v.get("made")
            and re.search(v["say"], text)
        ),
        None,
    )


def _tell(text: str) -> str | None:
    return next((n for n, v in facts()["topics"].items() if v.get("pair") and re.search(v["say"], text)), None)


# '떡이 쫀득하려면 어떤 성분이 있어야 하나요? 찹쌀이 들어가나요?' (2026-12-30 사용자 대화)
_STUFF_ASK = re.compile(r"나요|가요|까요|[?]|뭐|뭘|무엇|무슨|어떤|들어가|알려")
_OTHER = re.compile(r"찹쌀떡|찰떡|인절미|송편|꿀떡|경단|백설기|시루떡|절편|약밥|모찌|있어\s*[?]?$|있나요")


def _made(text: str, names: list[str], live: bool) -> str | None:
    """떡이 무엇으로 만들어지는지, 왜 쫀득한지 묻는 말. 쌀떡·밀떡의 차이는 그 답이 따로 있다."""
    if not (names or live or _TTEOK.search(text)) or set(names) - {"떡국 떡", "조랭이떡", "가래떡"}:
        return None
    if _OTHER.search(text) or not _STUFF_ASK.search(text):
        return None
    return next((n for n, v in facts()["topics"].items() if v.get("made") and re.search(v["say"], text)), None)


_ASKS = re.compile(r"제일|가장|더\s|뭐|뭘|무엇|무슨|어떤|어느|[?]")
_METHOD = re.compile(r"방법|법(?![가-힣])|어떻게|하려면|게\s*(?:끓|삶|하|만|먹)")
_AMONG = re.compile(r"제일|가장|더|잘|중|에서|에|뭐|뭘|무엇|무슨|어떤|어느|거|것|게|건|식감|예|이에|인|야|죠")


def _want(text: str, names: list[str], topic: str | None) -> dict | None:
    """'그럼 어떤 게 제일 쫄깃해?' — 원하는 식감에 맞는 떡. 떡국 이야기인지 떡볶이 이야기인지에 따라 다르다."""
    if not _ASKS.search(text) or _METHOD.search(text) or re.search(r"추천|골라", text):
        return None
    for w in facts()["wants"]:
        say = rf"(?:{w['say']})[가-힣]*"
        if not re.search(say, text):
            continue
        rest = re.sub(say, "", text)
        for v in facts()["items"].values():
            rest = re.sub(v["say"], "", rest)
        if _MORE.sub("", _AMONG.sub("", re.sub(r"떡국|떡볶이", "", rest))):
            return None
        about = text if names or re.search(r"떡국|떡볶이", text) else topic or ""
        side = "fry" if re.search(r"떡볶이|쌀\s?떡|밀\s?떡", about) and "떡국" not in about else "soup"
        return {
            "kind": "want",
            "want": w["name"],
            "side": side if side in w else next(s for s in ("soup", "fry") if s in w),
        }
    return None


def _only(text: str, how: str) -> bool:
    """'보관은 어떻게 해?' — 다른 식품 이름이 없는 말만 앞의 떡 이야기로 잇는다."""
    return not _MORE.sub("", re.sub(facts()["topics"][how]["say"], "", text))


def talking(topic: str | None) -> bool:
    """바로 앞 이야기가 이 자료의 이야기인가."""
    return bool(topic) and bool(names_in(topic) or topic in {d["name"] + "에 맞는 떡" for d in facts()["dishes"]})


def read(text: str | None, topic: str | None = None, asked: bool = False) -> dict | None:
    """{'kind': list·pair·how·dish·want·one, ...} 또는 None(맡지 않는 말).

    topic: 바로 앞 이야기 — '보관은 어떻게 해?'처럼 이름 없이 이어 묻는 말을 떡 이야기로 읽는다.
    asked: 방금 우리가 물은 것에 대한 대답인가 — '사골 떡국'."""
    t = _t(text)
    if 2 <= len(t) <= MOST and not _mt._HEALTH.search(t) and not _mt._REPORT.search(t):
        if craft := _craft(t, talking(topic)):
            return {"kind": "how", "topic": craft}
    if not 2 <= len(t) <= MOST or _BUY.search(t) or _NOT.search(t) or _mt._HEALTH.search(t) or _mt._REPORT.search(t):
        return None
    names, dish, live = names_in(t), dish_in(t), talking(topic)
    if asked and live and dish:
        return {"kind": "dish", "dish": dish["name"]}
    if {"쌀떡", "밀떡"} <= set(names) and (tell := _tell(t)):
        return {"kind": "how", "topic": tell}
    if _PIC.search(t):
        return None
    if re.search(r"원재료|재료|성분|뭐로|뭘로|무엇으로", t) and names and (line := raw_facts.line(t)):
        return {"kind": "filed", "line": line, "name": names[0]}  # '맛찬들백미식품 조랭이떡 원재료가 뭐야?'
    if made := _made(t, names, live):
        return {"kind": "how", "topic": made}
    if (names or live or _TTEOK.search(t) and dish) and (want := _want(t, names, topic)):
        return want
    if len(names) == 2 and (_DIFF.search(t) or dish and _FITS.search(t)):
        if dish and _FITS.search(t):
            return {"kind": "dish", "dish": dish["name"]}
        return {"kind": "pair", "of": names} if _pair(names) else None
    if len(names) > 1:
        return None
    if (how := _how(t)) and (names and not _WITH.search(t) or live and not names and _only(t, how)):
        return {"kind": "how", "topic": how}
    if _WITH.search(t):
        return None
    if names == ["떡볶이 떡"] and _KINDS.search(t):
        return {"kind": "pair", "of": ["쌀떡", "밀떡"]}
    if names == ["떡국 떡"] and _KINDS.search(t):
        return {"kind": "list"}
    if not names and dish and _TTEOK.search(t) and _WHICH.search(t) and _FITS.search(t):
        return (
            {"kind": "list"}
            if dish["name"] == "떡국" and re.search(r"들어가|넣는|종류", t)
            else {"kind": "dish", "dish": dish["name"]}
        )
    if len(names) == 1 and _WHAT.match(re.sub(facts()["items"][names[0]]["say"], "", t).strip()):
        return {"kind": "one", "name": names[0]}
    return None


def _ok(text: str, outs: list[str]) -> bool:
    return not any(o in text for o in outs)


def answer(got: dict, outs: list[str] | None = None) -> dict | None:
    """food_talk 의 답과 같은 꼴. 빼 달라고 한 식품이 든 줄은 적지 않고, 답의 중심이 그것이면 None."""
    outs, doc = [o for o in outs or [] if o], facts()
    kind = got["kind"]
    out = {"foods": [], "groups": [], "points": [], "steps": [], "tip": "", "next": [], "ask": None, "sheet": "떡"}

    def rows(items: list[dict]) -> list[dict]:
        return [dict(name=r["name"], text=r["text"]) for r in items if _ok(r["name"] + r["text"], outs)]

    if kind == "filed":
        v = {}
        out |= {
            "topic": f"{got['name']} 원재료",
            "answer": got["line"],
            "next": [f"{got['name']} 고르는 법", "떡국 떡 종류"],
        }
    elif kind == "list":
        v = doc["topics"][KINDS]
        groups = [
            {
                "name": g["name"],
                "items": rows(
                    [{"name": n, "text": f"{doc['items'][n]['what']} {doc['items'][n]['use']}"} for n in g["rows"]]
                ),
            }
            for g in v["groups"]
        ]
        out |= {"topic": KINDS, "answer": v["lead"], "groups": [g for g in groups if g["items"]]}
    elif kind == "pair":
        v = _pair(got["of"])
        out |= {"topic": f"{v['of'][0]} {v['of'][1]} 차이", "answer": v["say"], "points": rows(v["points"])}
    elif kind == "how":
        v = doc["topics"][got["topic"]]
        if v.get("about") and len(rows(v.get("steps") or [])) != len(v.get("steps") or []):
            return None  # 순서에서 한 단계가 빠지면 떡이 안 된다
        out |= {
            "topic": _title(got["topic"], v),
            "answer": v["lead"],
            "points": rows(v.get("points") or []),
            "steps": rows(v.get("steps") or []),
        }
    elif kind == "dish":
        v = next(d for d in doc["dishes"] if d["name"] == got["dish"])
        pick = [n for n in v["pick"] if _ok(n, outs)]
        if not pick:
            return None
        points = [{"name": n, "text": doc["items"][n]["what"]} for n in pick]
        out |= {
            "topic": f"{v['name']}에 맞는 떡",
            "answer": f"**{v['name']}**에는 **{', '.join(pick)}**{'이' if _mt._jong(pick[-1]) else '가'} 잘 어울려요. {v['why']}",
            "points": rows(
                [
                    *points,
                    {
                        "name": "끓이는 요령" if "국" in v["name"] or "라면" in v["name"] else "조리 요령",
                        "text": v["how"],
                    },
                ]
            ),
            "next": ["떡국 떡 퍼지지 않게 끓이는 법", "굳은 떡 불리는 법"]
            if "떡국 떡" in pick
            else ["쌀떡과 밀떡 차이", "떡볶이 떡 보관하는 법"],
        }
    elif kind == "want":
        w = next(x for x in doc["wants"] if x["name"] == got["want"])[got["side"]]
        v, soup = doc["items"][w["of"]], got["side"] == "soup"
        got = dict(got, name=w["of"])
        out |= {
            "topic": f"{'떡국' if soup else '떡볶이'} 떡 고르기",
            "answer": f"{'떡국에 넣는' if soup else '떡볶이에 넣는'} 떡 가운데 **{got['want']}**을 찾으시면 **{w['of']}**{'이' if _mt._jong(w['of']) else '가'} 잘 맞아요. {w['why']}",
            "points": rows([{"name": "특징", "text": v["what"]}, {"name": "어울리는 요리", "text": v["use"]}]),
            "next": ["떡국 떡 퍼지지 않게 끓이는 법", "떡국 떡 종류"]
            if soup
            else ["쌀떡과 밀떡 차이", "떡볶이 떡 보관하는 법"],
        }
    else:
        name, v = got["name"], doc["items"][got["name"]]
        pair = next((p for p in doc["pairs"] if name in p["of"]), None)
        out |= {
            "topic": f"{name} 특징",
            "answer": f"**{name}**: {v['what']}",
            "points": rows(
                [
                    {"name": "어울리는 요리", "text": v["use"]},
                    *([{"name": "알아 둘 것", "text": v["more"]}] if v.get("more") else []),
                ]
            ),
            "next": [*([_diff(pair["of"])] if pair else []), "떡국 떡 종류", "떡국 떡 보관하는 법"],
        }
    if kind in ("list", "pair", "how"):
        ask = v.get("ask")
        out |= {
            "foods": [f for f in v.get("foods") or [] if _ok(f, outs)],
            "tip": v["tip"] if _ok(v["tip"], outs) else "",
            "next": [n for n in v["next"] if _ok(n, outs)],
            "ask": {"q": ask["q"], "choices": [c for c in ask["choices"] if _ok(c, outs)]} if ask else None,
        }
    out["find"] = v.get("find") or got.get("name")
    return out if _ok(out["answer"], outs) else None


def _diff(of: list[str]) -> str:
    return f"{of[0]}{'과' if _mt._jong(of[0]) else '와'} {of[1]} 차이"


def material(text: str | None, topic: str | None = None, most: int = 1900) -> list[str]:
    """AI 가 답할 때 볼 자료 문장들. 떡국 떡·떡볶이 떡 이야기가 아니면 빈 목록."""
    t = _t(text)
    names, live, doc = names_in(t), talking(_t(topic)), facts()
    if not names and not live:
        return []
    out: list[str] = []
    if dish := dish_in(t):
        out.append(f"{dish['name']}에 어울리는 떡: {', '.join(dish['pick'])}. {dish['why']} {dish['how']}")
    for p in doc["pairs"]:
        if set(p["of"]) <= set(names):
            out += [p["say"].replace("**", ""), *(f"{x['name']}: {x['text']}" for x in p["points"])]
    if how := _craft(t, live) or _how(t):
        v = doc["topics"][how]
        out += [
            v["lead"].replace("**", ""),
            *(f"{x['name']}: {x['text']}" for x in v.get("steps") or v["points"]),
            v["tip"],
        ]
    for n in names or list(doc["items"]):  # '그럼 어떤 게 제일 쫄깃해?' — 앞에서 보여 준 떡 모두에서 고른다
        v = doc["items"][n]
        out.append(" ".join([f"{n}: {v['what']}", v["use"], v.get("more") or ""]).strip())
    kept, size = [], 0
    for r in dict.fromkeys(out):
        if (size := size + len(r)) > most:
            break
        kept.append(r)
    return kept
