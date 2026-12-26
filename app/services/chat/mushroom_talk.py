"""버섯에 대해 묻는 말 — 차이 · 맛 · 쓰임 · 익히는 법 · 요리별 선택 · 손질 · 보관 (2026-12-26 사용자 요청).

'버섯(참송이 버섯 포함)에 대한 전문가 리포트와 요리에 활용하는 방법을 DB 에 저장하고 대화에 사용할 수 있게.'

나눈 일
- 사실은 DB 표 food_report(원본 data/food_reports/mushroom/)에만 있다. 여기는 말을 읽고 답을 엮는다 (services/food_report.py).
- AI 호출과 상품 검색은 없다. 표에 없는 버섯이나 읽지 못한 말은 받지 않는다 — 예전 길 그대로 간다.
- '참송이버섯 추천해줘'처럼 사려는 말, '버섯볶음 레시피'처럼 레시피를 여는 말, '같이 먹을 고기'처럼 함께 먹을 것을 묻는 말은 받지 않는다.
- 직접 딴 버섯·독버섯, 상한 버섯, 건강·임신·아기·알레르기 이야기도 받지 않는다 (domain.py · eat_safe.py 가 맡는다).
"""

from __future__ import annotations

import re

from app.services import food_report

TOPIC = STAGE = "mushroom"
MOST = 90


def facts() -> dict:
    return food_report.get(TOPIC)


def _about(name: str) -> dict:
    return facts()["items"][name]


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
_MUSHROOM = re.compile(r"(?<![가-힣])버섯(?!\s*(?:돌이|머리|구름|모양|집|마을))|(?<=[가-힣])버섯")
_SHOP = re.compile(
    r"찾아|구매|구입|주문|최저가|가격|시세|얼마|파는|파나|상품|배송|장바구니|살까|살만|살\s*만|사고\s*싶|사\s*(?:줘|야|려)|싼|\d\s*원|만\s*원|할인"
    r"|브랜드|리뷰|후기|직구|선물|저렴|비싸|비싼|추천해|골라\s*(?:줘|주)|보여\s*(?:줘|주)|유행|요즘|뜨는|떴"
)
_RECIPE = re.compile(r"레시피|만드는\s*(?:법|방법)|만들(?:어|려|고)|인분|밀키트|키트")
_HEALTH = re.compile(
    r"임산부|임신|수유|아기|아이|유아|이유식|혈압|당뇨|콜레스테롤|신장|통풍|복용|병원|다이어트|살\s*(?:이\s*)?(?:찌|쪄|찔|빠)|칼로리|열량|건강|효능|영양"
    r"|단백질|베타\s*글루칸|비타민|면역|항암|암\s*(?:에|예방|환자)|강아지|고양이|배\s*아[프파]|탈\s*났|설사|토했|발진|두드러기"
)
_WILD = re.compile(
    r"독\s*버섯|야생|(?:딴|캔|채취|주운)\s|따\s*(?:왔|온|도)|캐\s*(?:왔|온|도)|산에서|식용|영지|상황\s*버섯|동충하초|차가\s*버섯|환각"
)
_REPORT = re.compile(r"받은|받았|배송|환불|교환|신고|산\s*지|샀는데")
_WITH = re.compile(
    r"같이|함께|곁들|궁합|어울리는\s*(?:고기|소고기|돼지|닭|생선|해산물|술|와인|재료|음식|소스|양념)|에\s*어울리는(?!\s*버섯)"
)
_OTHER_FOOD = re.compile(
    r"^\s*(?:(?:맛|향)\s*)?(?:과자|라면|스낵|칩|분말|가루|진액|즙|환\b|소스|키트|농장|재배|종균|배지|모양|인형|도감)"
)

_DIFF = re.compile(
    r"차이|다른\s*(?:점|거|건|가)|뭐가\s*(?:더\s*)?(?:다|달|나|좋|맛)|어떻게\s*(?:다|달)|달라|다르|\bvs\b|비교|같은\s*(?:거|건|것|버섯)|똑같|어느\s*(?:쪽|게)",
    re.I,
)
_SUB = re.compile(r"대신|대체|없으면|없을\s*때|없는데|바꿔|바꾸")
_MAY = re.compile(r"(?:써도|쓰면|넣어도|넣으면|바꿔도|바꾸면|대신|대체)")
_KEEP = re.compile(r"보관|냉장고에\s*(?:넣|둬|두)|얼마나\s*(?:가|둬|두)|며칠|오래\s*(?:두|먹)")
_FREEZE = re.compile(r"얼려|얼리|얼릴|냉동\s*(?:해|보관|실에|시켜|하면|할)")
_WASH = re.compile(r"씻|헹[궈구]|세척|닦아|물에\s*(?:담|씻)")
_SOAK = re.compile(r"불리|불려|불린|불릴")
_RAW = re.compile(r"생으로|회로\s*(?:도\s*)?먹|날\s*(?:로|것)|생식|안\s*익(?:히|혀)|익혀\s*(?:야|먹어야)|덜\s*익")
_OTHER_RAW = re.compile(
    r"굴|조개|회(?!로)|해산물|생선|연어|계란|달걀|고기|육회|나물|열매"
)  # 함께 물으면 버섯 답만 하고 넘어가지 않는다
_BURNT = re.compile(
    r"(?:겉|바깥)\S{0,2}\s*(?:\S+\s*)?(?:탔|타고|타는|탄|타서|익었).{0,12}(?:속|안)|속\S{0,2}\s*(?:덜|안)\s*익"
)
_NO_AROMA = re.compile(r"향\S{0,2}\s*(?:왜\s*)?(?:안\s*(?:나|느껴)|약해|없어|못\s*느)")
_DUXELLES = re.compile(r"뒥셀|뒥쉘|듁셀")
# 트러플은 향으로 먹는 버섯이라 익히는 법·보관이 다른 버섯과 다르다 — 버섯 공통 답(노릇하게 굽기 등)을 쓰지 않는다
_TRUFFLE = "트러플"
_TRUFFLE_OIL = re.compile(r"^\s*(?:오일|기름)")
_OIL_ASK = re.compile(
    r"진짜|가짜|들었|들어\s*(?:있|가)|원료|원재료|성분|향료|차이|뭐(?:야|예요|에요|로|지|죠)|뭔가|집에서|만드는\s*(?:법|방법)|만들어도|어떻게\s*(?:써|쓰|먹|만)"
)
_TRUFFLE_GOODS = re.compile(
    r"^\s*(?:맛\s*)?(?:오일|기름|소금|솔트|초콜릿|초콜렛|초코|감자|칩|과자|팝콘|마요|버터|페스토|소스|크림|치즈|김|꿀|짜파|파스타|피자|버거|라면|리소토|리조또|스테이크|뇨끼|페이스트|살사|간장|머스터드|케첩|와인|술|향\s*(?:오일|소금))"
)
_HEAT = re.compile(
    r"익혀|익히|익힐|가열|데워|데우|구워|굽|볶|끓|튀기|생으로|날\s*(?:로|것)|생식|향\S{0,2}\s*(?:왜|안|약|날아|없)"
)
_WATERY = re.compile(
    r"물\S{0,2}\s*(?:\S+\s*)?(?:나와|나오|생겨|생기|흥건|많이)|질척|축축|물컹|노릇하게\s*안|기름\S{0,2}\s*(?:\S+\s*)?(?:먹|흡수|빨아)"
)
_TOUGH = re.compile(r"질겨|질긴|질기|고무")
_STEM = re.compile(r"기둥|꼭지|밑동|밑둥|줄기")
_UMAMI = re.compile(r"감칠맛|구아닐")
_SEASON = re.compile(r"제철|언제\s*(?:나|맛|먹|부터)|몇\s*월|철이")
_CHOOSE = re.compile(
    r"고르는|고를\s*때|고르려|골라야|뭘\s*보고|볼\s*점|싱싱한\s*(?:거|건|것|버섯)|신선한\s*(?:거|건|것|버섯)"
)
_PREP = re.compile(r"손질|다듬")
_EGG = re.compile(r"(?:계란|달걀)\s*찜|안\s*굳|안\s*익는")
_TYPES = re.compile(r"종류|어떤\s*(?:게|것|버섯들?이|거)\s*있|뭐\s*(?:가\s*)?있|뭐뭐|분류")
_WAYS = {
    "굽는 법": r"굽는|구워\s*먹는|굽는\s*방법|구울\s*때|구우려|맛있게\s*(?:굽|구)|어떻게\s*(?:구워|굽)|구이\s*(?:하는\s*)?(?:법|방법)",
    "볶는 법": r"볶는|볶아\s*먹는|볶을\s*때|어떻게\s*볶|맛있게\s*볶",
    "데치는 법": r"데치는|데쳐\s*먹는|데칠\s*때|어떻게\s*데|데쳐야",
    "끓이는 법": r"끓이는|끓여\s*먹는|끓일\s*때|언제\s*넣|넣는\s*순서|먼저\s*넣",
    "튀기는 법": r"튀기는|튀겨\s*먹는|튀길\s*때|어떻게\s*튀",
    "찌는 법": r"찌는\s*(?:법|방법)|쪄\s*먹는|찔\s*때",
}
_WAY = {k: re.compile(v) for k, v in _WAYS.items()}
_HOW = re.compile(r"법|방법|어떻게|때|요령|팁|순서|언제|먼저|맛있게|데쳐야")
_USE = re.compile(
    r"어디\S{0,2}\s*(?:써|쓰|넣|어울|좋)|어떻게\s*(?:먹|써|쓰|요리)|뭐\S{0,2}\s*(?:해\s*먹|만들|먹어|먹으면)|뭘\s*(?:해\s*먹|만들)|활용|용도|쓰임|먹는\s*(?:법|방법)|(?:무슨|어떤)\s*요리|요리\s*(?:법|방법)|요리\s*(?:뭐|추천|알려)|맛있게\s*먹"
)
_TASTE = re.compile(
    r"(?:무슨|어떤)\s*(?:맛|향)|맛\S{0,2}\s*(?:어때|어떤|어떻|뭐|알려|설명)|향\S{0,2}\s*(?:어때|어떤|나)|식감"
)
_WHAT = re.compile(
    r"뭐(?:야|예요|에요|죠|지|니|냐|임|길래)|뭔(?:가|지|데)|무엇|어떤\s*(?:버섯|거|건|음식)|알려|설명|특징|궁금|소개|정체|에\s*대해|(?:이?란|가)\s*\?$"
)
_ASK_WHICH = re.compile(
    r"(?:무슨|어떤|뭔)\s*버섯|버섯\S{0,3}\s*(?:뭐|뭘|어떤|무엇|무슨)|어울리는\s*버섯|맞는\s*버섯|좋은\s*버섯|버섯\S{0,3}\s*(?:써야|넣어야|쓰면|넣으면|좋을까|좋아\s*\?)"
)
_NOT_ASK = re.compile(r"빼|싫|질려|말고|제외|먹었|먹고\s*싶|왔어|있어요?$")
_HAVE = re.compile(
    r"있는데|(?<!뭐\s)(?<!뭐가\s)(?<!게\s)(?<!뭐)있어|있고|있음|남았|남은|남아"
)  # 집에 있는 버섯으로 해 먹을 것은 끼니 짜는 대화가 맡는다
_ASKING = re.compile(r"\?|뭐|뭘|어떤|어떻게|무슨|차이|대신|대체|없으면|왜|돼|되나|될까|알려|법|언제")


def _spans(text: str) -> list[tuple[int, int, str]]:
    found = [(m.start(), m.end(), n) for n, v in facts()["items"].items() for m in re.finditer(v["say"], text)]
    kept: list[tuple[int, int, str]] = []
    for a, b, n in sorted(found, key=lambda s: s[0] - s[1]):
        if not any(a < y and x < b for x, y, _n in kept):
            kept.append((a, b, n))
    return sorted(kept)


def names_in(text: str | None) -> list[str]:
    """문장에 나온 버섯 — 앞에 나온 순서. 겹치면 긴 이름만 ('말린 표고버섯')."""
    return list(dict.fromkeys(n for _a, _b, n in _spans(text or "")))


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _row(table: str, text: str) -> dict | None:
    return next((d for d in facts()[table] if re.search(d["say"], text)), None)


def way_in(text: str) -> str | None:
    return next((k for k, rx in _WAY.items() if rx.search(text)), None) if _HOW.search(text) else None


def _blocked(t: str) -> bool:
    return bool(_HEALTH.search(t) or _WILD.search(t) or _REPORT.search(t))


def read(text: str | None, memo: dict | None = None) -> dict | None:
    """{'kind', 'names', ...} 또는 None(버섯 이야기가 아니거나 맡지 않는 말).

    memo: 바로 앞 차례에 답한 버섯 {'names'} — '어떻게 보관해?'처럼 이름을 뺀 말에 이어 붙인다."""
    from app.services.chat import eat_safe

    t = _t(text)
    if not 2 <= len(t) <= MOST:
        return None
    spans = _spans(t)
    names = list(dict.fromkeys(n for _a, _b, n in spans))
    follow = not spans and not _MUSHROOM.search(t) and bool((memo or {}).get("names")) and len(t) <= 25
    if not (spans or _MUSHROOM.search(t) or _DUXELLES.search(t) or follow):  # 뒥셀은 버섯으로만 만드는 소
        return None
    if _blocked(t) or eat_safe.read(t):
        return None
    if any(_OTHER_FOOD.search(t[b:]) for _a, b, _n in spans):
        return None
    if _TRUFFLE in names and not _SHOP.search(t):
        tails = [t[b:] for _a, b, n in spans if n == _TRUFFLE]
        if any(_TRUFFLE_OIL.search(x) for x in tails) and _OIL_ASK.search(t):
            return {"kind": "topic", "names": [_TRUFFLE], "topic": "truffle_oil"}
        if any(_TRUFFLE_GOODS.search(x) for x in tails):  # '트러플 초콜릿'·'트러플 소금'은 버섯이 아니라 제품 이야기
            return None
    if _SHOP.search(t) or _RECIPE.search(t) or _WITH.search(t):
        return None
    if _NOT_ASK.search(t) and not _ASKING.search(t):
        return None
    if not names and not follow and _unknown(t):  # '싸리버섯 뭐야?' — 모르는 버섯을 버섯 전체 이야기로 답하지 않는다
        return None
    if follow:
        names = list(memo["names"])
    rest = t
    for a, b, _n in reversed(spans):
        rest = rest[:a] + " " + rest[b:]
    return _truffle(rest, names) if names == [_TRUFFLE] else _kind(t, rest, names, follow)


def _truffle(rest: str, names: list[str]) -> dict | None:
    """트러플만 물었을 때 — 좁은 물음부터."""

    def got(kind: str, **kw) -> dict:
        return {"kind": kind, "names": names, **kw}

    if _FREEZE.search(rest) or _KEEP.search(rest):
        return got("topic", topic="truffle_keep")
    if _WASH.search(rest) or _PREP.search(rest):
        return got("prep")
    if _SUB.search(rest):
        return got("sub")
    if _TYPES.search(rest) or _SEASON.search(rest) or re.search(r"(?:흰|검은|화이트|블랙|여름|겨울|서머|윈터)", rest):
        return got("topic", topic="truffle_types")
    if _HEAT.search(rest) and _ASKING.search(rest):
        return got("topic", topic="truffle_heat")
    if _HAVE.search(rest):
        return None
    if _USE.search(rest):
        return got("use")
    if (
        _TASTE.search(rest)
        or _WHAT.search(rest)
        or _DIFF.search(rest)
        or re.fullmatch(r"\W*(?:이?란|은|는)?\s*\?\W*", rest)
    ):
        return got("what")
    return None


_KNOWN_HEAD = re.compile(
    r"(?:이|그|저|무슨|어떤|뭔|좋은|맞는|어울리는|맛있는|순한|진한|쫄깃한|말린|마른|건|생|냉동|싱싱한|신선한|모둠|모듬|국물용|자연산|재배|여러|다른|볶은|구운|한|는|은|을|의|에)$"
)


def _unknown(t: str) -> bool:
    return any(not _KNOWN_HEAD.search(m[1]) for m in re.finditer(r"([가-힣]+)버섯", t))


def _kind(t: str, rest: str, names: list[str], follow: bool) -> dict | None:
    """무엇을 묻나 — 좁은 물음부터. rest 는 버섯 이름을 뗀 문장('새송이버섯'의 '송이' 같은 글자에 걸리지 않게)."""

    def got(kind: str, **kw) -> dict:
        return {"kind": kind, "names": names, **kw}

    one = names[0] if len(names) == 1 else None
    dish = _row("dishes", rest)
    if _DUXELLES.search(rest):
        return got("topic", topic="duxelles")
    if _BURNT.search(rest):
        return got("topic", topic="burnt")
    if _RAW.search(rest):
        return got("topic", topic="raw") if not _OTHER_RAW.search(rest) else None
    if _SOAK.search(rest):
        return (
            got("topic", topic="soak") if not names or set(names) & {"표고버섯", "말린 표고버섯", "목이버섯"} else None
        )
    if _FREEZE.search(rest):
        return got("topic", topic="freeze")
    if len(names) >= 2 and _DIFF.search(rest):
        return got("compare")
    if len(names) >= 2 and _MAY.search(rest):
        return got("may")
    if _WASH.search(rest):
        return got("topic", topic="wash")
    if _KEEP.search(rest):
        return got("topic", topic="keep")
    if _STEM.search(rest) and re.search(r"먹|버려|버리|잘라|떼|질겨|어떻게|써", rest):
        return got("topic", topic="stem")
    if (
        _EGG.search(rest)
        and (one == "잎새버섯" or re.search(r"왜|안\s*굳", rest))
        and (not names or "잎새버섯" in names)
    ):
        return got("topic", topic="egg")
    if _UMAMI.search(rest):
        return got("topic", topic="umami")
    if _TOUGH.search(rest) and _ASKING.search(rest):
        return got("topic", topic="tough")
    if _WATERY.search(rest):
        return got("topic", topic="watery")
    if _NO_AROMA.search(rest) and not _ASK_WHICH.search(t):
        return got("topic", topic="aroma")
    if _SEASON.search(rest):
        return got("topic", topic="season")
    if one and _SUB.search(rest):
        return got("sub")
    if _CHOOSE.search(rest):
        return got("choose") if one and _about(one).get("choose") else got("topic", topic="choose")
    if _PREP.search(rest):
        return got("prep") if one else got("topic", topic="wash")
    if way := way_in(rest):
        return got("cook", way=way)
    if _HAVE.search(rest):
        return None
    if one:
        if _USE.search(rest):
            return got("use")
        if _TASTE.search(rest) or _WHAT.search(rest) or re.fullmatch(r"\W*(?:이?란|은|는)?\s*\?\W*", rest):
            return got("what")
        return None
    if follow or len(names) >= 2:
        return None
    if dish and _ASK_WHICH.search(t):
        return got("dish", dish=dish)
    if (want := _row("wants", rest)) and re.search(r"뭐|어떤|무슨|있|알려|\?", t):
        return got("want", want=want)
    if _TYPES.search(rest):
        return got("topic", topic="types")
    return None


# ── 답 ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _jong(word: str) -> bool:
    c = ord((word or " ")[-1]) - 0xAC00
    return 0 <= c < 11172 and c % 28 > 0


def _is(phrase: str) -> str:
    return phrase + ("이에요" if _jong(phrase.rstrip("*")) else "예요")


def _dot(line: str) -> str:
    return line if line.endswith(".") else line + "."


def _bullets(rows: list) -> str:
    return "\n".join(f"- **{n}**: {_dot(why)}" for n, why in rows)


def _how_chip(name: str) -> str:
    return f"{name} 익혀 먹어도 돼?" if name == _TRUFFLE else f"{name} 굽는 법"


def _find(names: list[str]) -> list[str]:
    return [f"{_about(n)['search']} 찾아줘" for n in names[:2]]


def _short(name: str) -> str:
    return name.removesuffix("버섯").strip() if name not in ("잎새버섯", "목이버섯", "능이버섯") else name


def _what(n: str) -> str:
    v = _about(n)
    lines = [
        f"**{n}**은 {_is(v['what'])}.",
        "",
        f"- **맛과 식감**: {_dot(v['taste'])}",
        f"- **쓰는 곳**: {_dot(_is(v['use']))}",
    ]
    if v.get("season"):
        lines.append(f"- **나는 때**: {v['season']}")
    if v.get("pair"):
        lines.append(f"- **어울리는 재료**: {_is(', '.join(v['pair']))}.")
    if v.get("note"):
        lines.append(f"- **알아 두기**: {v['note']}")
    return "\n".join(lines)


def _compare(names: list[str]) -> str:
    names = names[:3]
    pair = next((p for p in facts()["pairs"] if set(p["of"]) == set(names)), None)
    lines = [pair["say"] if pair else f"**{' · '.join(names)}**의 차이를 정리했어요.", ""]
    for n in names:
        v = _about(n)
        lines += [
            f"**{n}**",
            f"- {_is(v['what'])}.",
            f"- 맛과 식감: {_dot(v['taste'])}",
            f"- 쓰는 곳: {_is(v['use'])}.",
            "",
        ]
    if pair:
        lines += ["**고를 때**", pair["pick"]]
    return "\n".join(lines).strip()


def cook_of(name: str | None, way: str) -> dict | None:
    """{'prep','heat','steps','done'} — 그 버섯만의 순서가 있으면 그것, 없으면 버섯 공통 순서."""
    own = (_about(name).get("cook") or {}).get(way) if name else None
    return own or facts()["ways"].get(way)


def _cook_md(name: str | None, way: str) -> str:
    c = cook_of(name, way)
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(c["steps"], 1))
    md = f"**{name or '버섯'} {way}**이에요.\n\n**손질** {c['prep']}\n\n**불 세기** {c['heat']}\n\n**순서**\n{steps}\n\n**다 익은 모습** {c['done']}"
    v = _about(name) if name else {}
    if v.get("note") and "익혀" in v["note"]:
        md += f"\n\n{v['note']}"
    return md


def answer(got: dict) -> tuple[str, list[str]]:
    """(답, 이어서 누를 말)"""
    md, chips = _answer(got)
    if got.get("out"):
        note = "앞에서 **버섯**은 빼 달라고 하셔서 상품은 권하지 않고 설명만 드릴게요."
        return f"{note}\n\n{md}", [c for c in chips if not c.endswith("찾아줘")]
    return md, chips


def _answer(got: dict) -> tuple[str, list[str]]:
    kind, names = got["kind"], got["names"]
    one = names[0] if len(names) == 1 else None
    if kind == "topic":
        t = facts()["topics"][got["topic"]]
        return t["md"], list(t.get("chips") or [])
    if kind == "what":
        return _what(one), [f"{one} 어떻게 먹어?", _how_chip(one), *_find([one])]
    if kind == "compare":
        return _compare(names), _find(names)
    if kind == "use":
        v = _about(one)
        rows = _bullets(v["dishes"])
        return f"**{one}**은 이렇게 먹으면 좋아요.\n\n{rows}\n\n**어울리는 재료**는 {_is(', '.join(v['pair']))}.", [
            f"{v['dishes'][0][0]} 레시피 알려줘",
            _how_chip(one),
            *_find([one]),
        ]
    if kind == "cook":
        more = (
            [f"{_about(one)['dishes'][0][0]} 레시피 알려줘", *_find([one])] if one else ["버섯 볶을 때 물이 왜 나와?"]
        )
        return _cook_md(one, got["way"]), more
    if kind == "prep":
        return f"**{one}** 손질법이에요.\n\n{_about(one)['prep']}", [f"{one} 어떻게 보관해?", _how_chip(one)]
    if kind == "choose":
        return f"**{one}** 고르는 법이에요.\n\n{_about(one)['choose']}", [f"{one} 어떻게 보관해?", *_find([one])]
    if kind == "sub":
        rows = _about(one)["swap"]
        return f"**{one}** 대신 이렇게 쓸 수 있어요.\n\n{_bullets(rows)}", _find([r[0] for r in rows])
    if kind == "may":
        a, b = names[:2]
        near = any(r[0] == b for r in _about(a)["swap"]) or any(r[0] == a for r in _about(b)["swap"])
        head = (
            "네, 바꿔 쓸 수 있어요. 맛과 식감은 조금 달라져요." if near else "쓸 수는 있지만 맛과 식감이 꽤 달라져요."
        )
        return f"{head}\n\n{_bullets([(n, _about(n)['taste']) for n in (a, b)])}", _find([a, b])
    d = got[kind]
    head = (
        f"**{d['name']}**에는 이런 버섯이 어울려요."
        if kind == "dish"
        else f"**{d['name']}**을 찾으시면 이 종류를 보세요."
    )
    return f"{head}\n\n{_bullets(d['picks'])}" + (f"\n\n{d['tip']}" if d.get("tip") else ""), _find(
        [p[0] for p in d["picks"]]
    )


def left(got: dict, outs: list[str]) -> dict | None:
    """빼 달라고 한 버섯을 권하지 않는다. 권할 것이 없으면 None. 버섯을 통째로 뺀 대화면 설명만 하고 상품은 권하지 않는다."""
    if any(re.fullmatch(r"버섯류?", o) for o in outs):
        return dict(got, out="버섯")
    if got["kind"] not in ("dish", "want", "sub") or not outs:
        return got
    bad = {n for o in outs for n in names_in(o)}
    if got["kind"] == "sub":
        return got if not bad & {s[0] for s in _about(got["names"][0])["swap"]} else None
    d = got[got["kind"]]
    picks = [p for p in d["picks"] if p[0] not in bad]
    return dict(got, **{got["kind"]: dict(d, picks=picks)}) if picks else None


# ── 사진 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def photos(got: dict) -> list[dict]:
    """답 위에 보여 줄 사진 — 그 버섯의 사진만. 다른 버섯으로 대신할 때는 사진 이름에 그 버섯 이름을 적는다."""
    if got.get("out"):
        return []
    kind, most = got["kind"], 3
    if kind in ("dish", "want"):
        names = [p[0] for p in got[kind]["picks"]]
    elif kind == "sub":
        names = [s[0] for s in _about(got["names"][0])["swap"]]
    elif kind == "topic":
        names, most = facts()["topics"][got["topic"]].get("photos") or [], 6
    else:
        names = got["names"]
    out: dict[str, dict] = {}
    for n in names:
        if (v := facts()["photos"].get(n)) and v["photo"] not in out:
            out[v["photo"]] = {
                "name": n,
                **{k: v[k] for k in ("photo", "by", "license", "url")},
                "license_url": v.get("license_url"),
            }
            if v.get("name"):
                out[v["photo"]]["name"] = v["name"]
    return [*list(out.values())[:most], *_scenes(got)]


def _scenes(got: dict) -> list[dict]:
    """요리 예시 그림 — 사용자가 준 AI 그림(2026-12-26). 버섯 종류를 알아보는 사진이 아니라 다 된 요리의 느낌만 보여 주고, 화면에 'AI로 만든 그림'이라고 적는다."""
    name = got.get("way") or (got["dish"]["name"] if got["kind"] == "dish" else got["kind"])
    return [
        {"name": s["name"], "photo": s["photo"], "ai": True}
        for s in facts().get("scenes") or []
        if name in s["when"] and set(got["names"]) <= set(s["of"])
    ][:1]


def memo(got: dict, before: dict | None) -> dict:
    """다음 차례의 '어떻게 보관해?'·'그걸로 찾아줘'가 이을 것."""
    names = got["names"] or ([got[got["kind"]]["picks"][0][0]] if got["kind"] in ("dish", "want") else [])
    return {"names": names or (before or {}).get("names") or []}


_BUY_IT = re.compile(
    r"^(?:그럼\s*|좋아\s*)?(?:그거|그걸로|그\s*버섯|이거|이걸로|둘\s*다)?\s*(?P<cap>[\d,만천\s]+원\s*(?:이하|대|안|미만)\S{0,3})?\s*(?:상품\s*)?(?:좀\s*)?(?:찾아|추천해|보여)\s*(?:줘|주세요|줄래|봐)\S{0,2}$"
)


def buy(text: str | None, before: dict | None) -> list[str]:
    """'그걸로 찾아줘'·'2만원 이하로 찾아줘' — 방금 이야기한 버섯을 찾는 말. 둘 이상이면 고르게 한다."""
    names = (before or {}).get("names") or []
    if not names or not (m := _BUY_IT.search(_t(text))):
        return []
    cap = f"{m['cap'].strip()} " if m["cap"] else ""
    return [f"{_about(n)['search']} {cap}찾아줘" for n in names[:3]]


def cook_tips(food: str | None, text: str) -> dict | None:
    """식품 상담(food_knowledge)이 쓸 익히는 법 — '참송이버섯 구워 먹는 법이랑 어울리는 재료'처럼 다른 물음과 섞인 말.

    저장한 리포트에 그 버섯이 있으면 AI 를 부르지 않는다. 익히는 법과 어울리는 재료 말고 더 물었으면 None."""
    from app.services.chat import food_tips

    names = names_in(food) or names_in(text)
    way = food_tips.cook_way(text)
    if len(names) != 1 or names == [_TRUFFLE] or way not in facts()["ways"] or _blocked(_t(text)):
        return None
    v = _about(names[0])
    c = cook_of(names[0], way)
    tips = [re.sub(r"\*\*", "", v["note"])] if v.get("note") and "익혀" in v["note"] else []
    return {
        "tips": tips,
        "cook": dict(c, steps=list(c["steps"])),
        "buy_with": v["pair"][:4] if food_tips.wants_companions(text) else [],
    }
