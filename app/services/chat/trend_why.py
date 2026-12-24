"""검색 관심이 왜 늘었나 · 그 숫자가 무슨 뜻인가 — 상품을 찾지 않고 답한다 (2026-12-21 처음 보는 문장 측정).

무엇이 잘못됐나: 간식 밖 식품의 '왜 떴어?'와 이어지는 말('그 영상 때문인가?'·'네 배면 400% 는 거지?')을 받는 곳이 없어
문장의 첫 낱말('영상'·'배'·'평균')로 상품을 검색했다. '살 생각은 없고'라고 해도 마찬가지였다.

- 원인을 만들지 않는다. 순위와 날짜·출처가 확인된 계기는 예전 답(cat_talk 의 why_up)을 그대로 쓴다.
- 검색 관심은 판매량도 사람 수도 아니다. 손님이 말한 숫자는 우리가 확인한 자료가 아니라고 밝힌다.
- 배수 → 증가율만 계산한다 (네 배 = 300% 증가).
- 2026-12-21 사용자 시험 '홍화씨오일이 뜨는 이유': 숫자·순위·출처는 trend_facts 한 곳에서 읽는다 (상품을 찾는 길과 같은 자료).
  아는 식품이어도 이유를 물으면 상품부터 보여 주지 않는다. 답 뒤의 짧은 식품 이름은 묻는 대상을 고친 말로 읽는다 (retarget).
- 이어지는 말은 바로 앞이 이 답일 때만, 새 식품 이름·레시피 같은 다른 부탁이 없을 때만 받는다. '제품도 볼래'는 검색으로 넘긴다.
AI 호출 없음.
"""

from __future__ import annotations

import re

_UP = (
    r"(?:떴|뜬(?!금)|뜬다|뜨는\s*(?:거|건|이유|걸)|뜨고|유행|인기|난리|화제|핫(?:해|한|하)|급상승|급증|바람\s*(?:이\s*)?(?:분|불)"
    r"|(?:이름|말)\S{0,2}\s*(?:자꾸\s*|자주\s*)?(?:오르내|보이|들리)|자꾸\s*(?:보이|들리)"
    r"|(?:검색|관심|순위|찾는\s*사람)\S{0,3}\s*(?:\S{1,4}\s*)?(?:늘|올라|올랐|오른|오르|많아|높아|뛰))"
)
_WHY = re.compile(
    r"왜|이유|배경|계기|원인|뭔\s*(?:바람|일)|무슨\s*(?:바람|일)|어쩌다|뭐\s*때문|뭣\s*때문|뜬다(?:던데|며|는데).{0,30}(?:되나|되는\s*거|맞아|맞나|건가|거야)"
)
_RISE = re.compile(_UP)
# 새 대화에서도 검색 자료 이야기인 것이 분명한 말
_METRIC = re.compile(
    r"검색\s*(?:량|지수|자료|배경|한\s*사람)|(?:상대|관심)\s*지수|지수\S{0,2}\s*(?:올|늘|뛰|내려|떨어)"
    r"|순위\S{0,2}\s*(?:내려|올라|올랐|떨어)|관심\S{0,2}\s*(?:식|줄|늘)|관심\S{0,2}\s*(?:붙|쏠|몰)|찾는\s*사람\S{0,2}\s*(?:늘|많아|줄)|국민템|^왜\s*늘|,\s*왜\s*늘"
)
# 유행이 아니라 값·몸·조리·이 서비스·보여 준 상품을 묻는 말
_NOT = re.compile(
    r"가격|물가|시세|비싸|값\S{0,2}\s|혈당|혈압|체중|살이|칼로리|반죽|굽|끓|튀기|익(?:어|히|는)|레시피|만드는|보관|유통기한|추천|골랐|골라"
    r"|트렌드\s*가이드|trend\s*guide|\d\s*번|이\s*(?:상품|제품)",
    re.I,
)
_FIND = re.compile(
    r"(?:제품|상품|파는\s*(?:거|것|곳))\S{0,2}\s*.{0,6}(?:볼래|보고\s*싶|볼게|보여|찾아|추천|골라|있어|있나)|찾아\s*(?:줘|주세요|줄래|봐)|추천\S{0,2}\s*(?:줘|주세요|좀|부탁)|살래|사고\s*싶|살게"
)
_NO_BUY = re.compile(
    r"(?:살|구매|사려)\S{0,2}\s*(?:생각|마음)?\S{0,2}\s*(?:없|말고|아니)|(?:제품|상품)\S{0,2}\s*(?:안|말고|빼)"
)
# 2026-12-21 사용자 PDF '홍화씨오일': '제품 추천은 말고'의 '추천'을 보고 이유 질문이 아니라고 읽어 상품 두 개를 보여 줬고,
#   '바로 상품 보여주진 마'는 '상품 … 보여'만 읽었다 — 상품을 내지 말라는 말을 먼저 떼어 읽는다
_BAN = re.compile(
    r"(?:제품|상품|파는\s*(?:거|것|곳)|살\s*(?:거|것))?\S{0,2}\s*(?:바로\s*)?(?:추천|소개|검색)\S{0,3}\s*"
    r"(?:말고|말아|마(?![가-힣])|빼고|됐고|필요\s*없|안\s*해도|하지\s*(?:마|말)|하진\s*(?:마|말))"
    r"|(?:제품|상품|파는\s*(?:거|것|곳)|살\s*(?:거|것))\S{0,2}\s*(?:바로\s*)?"
    r"(?:보여\s*주?지\S{0,1}|보여\s*주진|찾지\S{0,1}|찾진|꺼내지\S{0,1}|들이밀지\S{0,1}|내밀지\S{0,1}|권하지\S{0,1})\s*(?:마|말)"
)
_AWAY = re.compile(
    r"레시피|만드는|만들어|끓이|굽는|보관|선물|간식|디저트|안주|저녁|점심|아침|먹고\s*싶|먹을|고마워|안녕|처음부터|그만"
)
_NOT_KW = {
    "관련",
    "글",
    "이유",
    "배경",
    "원인",
    "검색",
    "관심",
    "순위",
    "이름",
    "사람",
    "찾는",
    "보고서",
    "숫자",
    "한쪽",
    "지수",
    "종류",
    "갑자기",
}
_WHEN = re.compile(
    r"(?:요즘|요새|요\s*며칠|최근|지금|오늘|어제|올해|작년|이번|지난|며칠|주|달|근데|그런데|혹시|아니)(?:에|들어|은|는|도)?"
)
_NUM = {"두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}
_TIMES = re.compile(
    r"(?<![가-힣\d])(\d{1,3}(?:\.\d)?|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*배(?![가-힣]*(?:송|추|달))"
)


def _bare(w: str) -> str:
    """받침에 맞는 조사만 뗀다 — '모링가'의 '가'는 조사가 아니다 (받침 뒤에는 '이'가 온다)."""
    if len(w) < 3 or w[-1] not in "은는이가을를도" or re.search(r"(?:볶이|냉이|송이)$", w):  # '떡볶이'의 '이'는 이름
        return w
    batchim = (ord(w[-2]) - 0xAC00) % 28 != 0
    return w[:-1] if w[-1] == "도" or batchim == (w[-1] in "은이을") else w


def _kw(t: str) -> str | None:
    """묻는 대상 — 문장 앞쪽의 첫 이름씨 꼴 ('홍화씨기름, 요 며칠 …' → 홍화씨기름 · '모링가 가루 왜 떴어' → 모링가 가루).
    확실하지 않으면 None."""
    from app.services.chat import search_gate, trend_facts

    words = re.findall(r"[가-힣A-Za-z]+", t)
    for i, w in enumerate(words[:4]):
        base = _bare(w)
        if (
            base in _NOT_KW
            or w in _NOT_KW
            or _WHEN.fullmatch(w)
            or _WHY.match(w)
            or _RISE.match(w)
            or search_gate._meta_word(w)
        ):
            continue
        if re.search(r"(?:다|던데|는데|고|면|서|요|한|된|지)$", w) or len(base) < 2:
            return None
        if base == w and i + 1 < len(words) and (tail := _bare(words[i + 1])) in trend_facts.FORMS:
            return f"{w} {tail}"
        return base
    return None


def read(text: str, bare: bool = False, known: dict[str, str] | None = None) -> dict | None:
    """새 질문 — {'kind': 'why'|…, 'kw': 이름 또는 None}. 표에 있는 유행 식품은 예전 답(trend_judge)이 받는다.
    known: 트렌드 자료에 있는 식품 이름 (trend_facts.names) — 띄어 쓴 이름도 여기서 먼저 맞춘다.
    bare: 보던 상품이 없을 때 — 무엇인지 말하지 않은 '갑자기 뜬 배경만 정리해줘'도 받아 식품 이름을 묻는다."""
    from app.services.chat import trend_facts, trend_judge

    t = " ".join((text or "").split())
    if _LIST_ASK.search(t):
        return None
    t = " ".join(
        _BAN.sub(" ", t).split()
    )  # '제품 추천은 말고' — 묻는 말과 하지 말라는 말을 나눈다 (금지는 no_buy 가 기억)
    if not 4 <= len(t) <= 80 or _NOT.search(t):
        return None
    named = trend_facts.match(t, known or {})
    asks_why = bool(_WHY.search(t) and _RISE.search(t))
    if named and _HOW_MUCH.search(t) and not _FIND.search(t):
        return {"kind": "num", "kw": named}
    if _METRIC.search(t) and not (named and asks_why):
        return {"kind": _kind(t), "kw": named}
    if asks_why and trend_judge.food_in(t) is None:
        kw = named or _kw(t)
        if kw or (bare and not _AWAY.search(t)):
            return {"kind": "why", "kw": kw}
    return None


def theirs(text: str, posts: list | None = None) -> bool:
    """먼저 답하던 곳이 있는 말 — 발행된 트렌드 글 · 이 서비스의 자료 설명.
    (2026-12-21: 아는 식품의 '왜 유행해?'에 상품 후보를 붙이던 길은 없앴다 — 상품은 달라고 할 때만)"""
    from app.services.chat import about_us
    from app.services.trend_posts import qa

    if about_us.topic(text) not in (None, "why_name"):  # '이름이 왜 오르내려'의 이름은 서비스 이름이 아니다
        return True
    return bool(qa.intent(text) and posts and qa.find(text, posts))


_NAME_TAIL = re.compile(
    r"\s*(?:(?:얘기|이야기|말|말씀)(?:이)?\s*(?:야|예요|이에요|에요|인데|이었어|였어|하는\s*(?:거야|건데|거예요)|한\s*(?:거야|건데|거예요))"
    r"|이요|이야|이에요|예요|요|야|라고|라니까)?\s*[.!?~]*$"
)


def retarget(text: str, prev: str | None, open_: bool, known: dict[str, str]) -> str | None:
    """바로 앞의 이유 질문에서 대상만 고친 말 → 새 이름 ('홍화씨오일' · '씨앗 말고 홍화씨오일 얘기야' · '아니, 오일').
    prev 와 이어진 이름이거나, 자료에 있는 이름이거나, 앞 질문이 풀리지 않았는데(open_) 아는 식품 이름만 말했을 때."""
    from app.services.chat import search_gate, trend_facts

    t = " ".join((text or "").split())
    if not 2 <= len(t) <= 40 or (_FIND.search(t) and not _NO_BUY.search(t)) or _AWAY.search(t) or _WHY.search(t):
        return None
    if about(t, prev):  # '홍화씨오일 어떻게 먹어?' — 대상을 고친 말이 아니라 그 식품을 묻는 말 (2026-12-22)
        return None
    fixed = bool(re.match(r"아니|아냐", t) or re.search(r"말고|아니(?:라|고)|얘기|이야기|말(?:이야|이에요|인데)", t))
    t = re.sub(r"^(?:아니(?:야|요)?|아냐)[,.\s]+", "", t)
    t = re.split(r"말고|아니라|아니고", t)[-1].strip(" ,")
    name = _NAME_TAIL.sub("", t).strip()
    words = name.split()
    if not 1 <= len(words) <= 3 or not re.fullmatch(r"[가-힣A-Za-z ]{2,20}", name):
        return None
    name = " ".join(words[:-1] + [_bare(words[-1])])
    if name in _SAME_FORM and prev and trend_facts.flat(prev).endswith(tuple(_SAME_FORM)):
        return prev  # '씨앗 자체 말고 기름 얘기야' — 묻던 홍화씨 오일 그대로
    if name in trend_facts.FORMS:  # '아니, 오일' — 앞에서 말한 원료의 그 가공품
        return f"{prev} {name}" if prev and (fixed or open_) and " " not in prev else None
    if search_gate.before(name):
        return None
    if (hit := trend_facts.match(name, known)) and trend_facts.flat(hit) == trend_facts.flat(name):
        return hit if fixed or open_ or _akin(hit, prev) else None
    if _akin(name, prev):
        return name
    return name if (fixed or open_) and search_gate.known_food(name) else None


_SAME_FORM = ("오일", "기름")


def _akin(name: str, prev: str | None) -> bool:
    from app.services.chat import trend_facts

    a, b = trend_facts.flat(name), trend_facts.flat(prev)
    return bool(a and b and (a.startswith(b) or b.startswith(a)))


def maybe(text: str | None) -> bool:
    """이유·숫자를 묻는 말일 수 있나 — 트렌드 자료를 읽을지 정한다."""
    t = text or ""
    return bool((_WHY.search(t) and _RISE.search(t)) or _METRIC.search(t) or _HOW_MUCH.search(t))


# 2026-12-22 사용자 결정: 계기를 못 찾았으면 '대신 어떤 식품인지, 어떻게 먹는지 알려 드릴까요?' — 그 뒤의 말을 받는다
#   ('어떻게 먹어?'·'어떤 식품이야?'·'응 알려줘'를 상품 검색어로 보내거나 대상 이름으로 잘못 읽던 것)
_ABOUT = re.compile(
    r"(?:어떤|무슨)\s*(?:식품|음식|기름|오일|재료)(?!\S{0,2}\s*(?:사|고르|골라))|(?:그것|그거|이거|그게|이게|그건|이건)\S{0,2}\s*(?:[뭐머]|무엇|뭔)"
    r"|어떻게\s*(?:먹|드|써|쓰|활용)|먹는\s*(?:법|방법)|맛있게\s*먹|어디에\s*(?:넣|써|쓰|뿌|곁들)|활용\s*(?:법|방법|해)"
)
_YES = re.compile(
    r"^(?:(?:응|네|넹|예|어|그래|좋아요?|좋습니다|부탁(?:해요?|드려요|합니다)?|알려\s*(?:줘|주세요|줄래|줘요)|궁금해요?)[\s,.!~]*)+$"
)


def about(text: str | None, prev: str | None = None) -> bool:
    """앞에서 말한 식품이 어떤 식품인지·어떻게 먹는지 묻거나, 그 제안에 '응 알려줘'라고 한 말."""
    from app.services.chat import trend_facts

    t = " ".join((text or "").split())
    if not t or _WHY.search(t) or _FOR_COOK.search(t) or (_FIND.search(t) and not _NO_BUY.search(t)):
        return False
    if prev and (p := trend_facts.flat(prev)) and p in trend_facts.flat(t):
        t = re.sub(r"\s*".join(map(re.escape, p)), "그것", t, flags=re.I)
    return bool(_ABOUT.search(t) or _YES.match(t))


_LIST_ASK = re.compile(r"(?:늘어난|많아진|커진|높아진)\s*(?:음식|식품|간식|먹거리|메뉴)\S{0,2}\s*(?:뭐|뭘|무엇|알려|추천|있)")


def follow(text: str, prev: str | None = None) -> dict | None:
    """바로 앞이 이 답일 때의 이어지는 말. 다른 부탁·새 식품 이름이면 None. prev: 지금 이야기하는 식품."""
    from app.services.chat import food_compare, search_gate, trend_facts

    t = " ".join((text or "").split())
    if not t or len(t) > 100 or _LIST_ASK.search(t):  # '요즘 관심 늘어난 음식 뭐 있어?' — 까닭이 아니라 목록 (2026-12-23)
        return None
    if about(t, prev) and not _HEALTH.search(t) and not item_oil(t):
        return {"kind": "about"}
    # 상품을 본 뒤 '그 상품이 검색 증가를 일으켰다는 뜻은 아니지?' (2026-12-21) — 원인을 묻는 말이다
    if re.search(r"(?:상품|제품)\S{0,2}\s*.{0,8}검색.{0,12}(?:일으|때문|만들|덕분|원인|뜻)", t):
        return {"kind": "cause"}
    if _BAN.search(t):
        rest = " ".join(_BAN.sub(" ", t).split())
        if know := _know(rest):  # '추천은 말고 보관법만 알려줘'
            return know
        asks = _WHY.search(rest) or _METRIC.search(rest) or _HOW_MUCH.search(rest) or re.search(r"정리|나눠|\?", rest)
        return {"kind": _kind(rest)} if asks else {"kind": "ban"}
    if know := _know(t):  # 효과·보관·종류를 물었는데 '왜 늘었는지'를 되풀이했다 (2026-12-21)
        return know
    if len(t) > 80:
        return None
    if prev and _FOR_COOK.search(t):  # '요리용이면 어떤 거 사는 게 좋아?'
        return {"kind": "find"}
    if prev and trend_facts.flat(prev) in trend_facts.flat(t):  # '홍화씨오일 제품도 볼래' — 새 식품이 아니다
        if _FIND.search(t) and not _NO_BUY.search(t):
            return {"kind": "find"}
        t = re.sub(r"\s*".join(map(re.escape, trend_facts.flat(prev))), "그것", t, flags=re.I)
    if _FIND.search(t) and not _NO_BUY.search(t):
        words = [w for w in re.findall(r"[가-힣]+", t) if search_gate._JOSA.sub("", w) in search_gate._known_words()]
        return None if words or food_compare.concepts_in(t) else {"kind": "find"}
    if _AWAY.search(t):
        return None
    if any(search_gate._JOSA.sub("", w) in search_gate._known_words() for w in re.findall(r"[가-힣]+", t)):
        return None
    if len(t.split()) < 3 and not re.search(
        r"이유|원인|배경|정리", t
    ):  # '육포'·'고구마 말랭이'처럼 새 식품 이름만 말했을 수 있다
        return None
    return {"kind": _kind(t)}


_HEALTH = re.compile(r"효과|효능|(?:(?:어디|몸|건강)\S{0,2}\s*(?:에\s*)?|(?:뭐|무엇)에\s*)좋(?:아|은|다|나|을)|좋아서\s*(?:먹|찾)")
_KEEP = re.compile(r"보관")
_FOR_COOK = re.compile(
    r"(?:요리|가열|볶음|튀김|부침|구이|샐러드)\S{0,4}\s*.{0,8}(?:어떤|뭘|뭐|무엇)\S{0,2}\s*(?:거|것|걸|제품|상품)?\S{0,2}\s*.{0,4}(?:사|고르|골라|좋)"
)


def _know(t: str) -> dict | None:
    from app.services.chat import item_talk

    if _FIND.search(t) and not _NO_BUY.search(t):
        return None
    if item_talk.OIL.search(t):
        return {"kind": "oil"}
    if _HEALTH.search(t) and not re.search(r"(?:영상|방송|광고|기사|행사|입소문)\S{0,2}\s*효과", t):
        return {"kind": "health"}
    return {"kind": "storage"} if _KEEP.search(t) else None


def item_oil(t: str) -> bool:
    from app.services.chat import item_talk

    return bool(item_talk.OIL.search(t or ""))


def stuck(text: str) -> bool:
    """이유를 다시 물은 것도 아닌데 '왜 늘었는지'로 답하게 된 말 — 같은 답을 되풀이하지 않는다."""
    return not re.search(
        r"왜|이유|원인|때문|배경|계기|탓|덕|영상|방송|기사|뉴스|유튜브|틱톡|인스타|광고|논문|연예인|글|증거|근거|확실|맞(?:아|지|나)|거지|건가",
        text or "",
    )


STUCK_MD = (
    "그 부분은 제가 가진 검색 자료로는 답할 수 없어요. 확인된 것은 앞에서 말씀드린 검색량과 순위뿐이에요. "
    "보관 방법, 종류 차이, 상품은 물어보시면 바로 이어서 답할게요."
)


def storage_md(kw: str | None) -> str:
    if kw and re.search(r"(?:오일|기름|유)$", kw):
        return (
            "**보관법**: 기름은 빛·열·공기에 닿으면 산화해서 맛과 냄새가 변해요. 뚜껑을 꼭 닫아 **서늘하고 어두운 곳**에 두고, "
            "불 옆은 피하고, 연 뒤에는 되도록 빨리 드세요. 냉장 여부와 기한은 **제품 라벨의 보관 방법이 먼저**예요."
        )
    return "**보관법**: 제품마다 달라서 **포장에 적힌 보관 방법과 기한**이 먼저예요. 표시가 없으면 판매처에 확인해 주세요."


def health_md(kw: str | None) -> str:
    return (
        f"**효과**: {kw or '이 식품'}이 몸에 좋다거나 어디에 듣는다는 말은 제가 확인할 수 없어서 말씀드리지 않을게요. "
        "검색이 늘었다는 것도 효과가 있다는 근거는 아니에요. 드시는 약이 있거나 치료 중이시면 먼저 의사·약사와 상의해 주세요."
    )


_HOW_MUCH = re.compile(
    r"몇\s*배|얼마나\s*(?:늘|올랐|올라|많아|뛰)"
    r"|(?:자료|수치|숫자|데이터)\S{0,2}\s*(?:는\s*)?(?:있어|있나|있니|있는\s*거|있지|알려|보여|말해)"
)
_WHERE_FROM = re.compile(
    r"(?:수치|숫자|자료|데이터|배수|배)\S{0,3}\s*(?:는\s*)?(?:어디서|어디에서|출처)|출처\S{0,2}\s*(?:어디|뭐|알려|있)"
    r"|(?:없다|모른다|못\s*찾았다)(?:더니|면서|며)|(?:말|답)\S{0,2}\s*(?:다르|바뀌|바뀐|안\s*맞)|앞뒤\S{0,2}\s*(?:안\s*맞|다르)"
)


def _kind(t: str) -> str:
    if _TIMES.search(t) and re.search(r"%|퍼|증가|늘", t) and not _WHERE_FROM.search(t):
        return "times"
    if _WHERE_FROM.search(t):
        return "source"
    if _HOW_MUCH.search(t):
        return "num"
    if re.search(r"정리|적어\s*줘|요약|이어\s*볼|한\s*문장", t):
        return "sum"
    if re.search(r"사실|가능성|가설|관측|주장|나눠", t):
        return "split"
    if re.search(r"사람|\d\s*명|팔(?:리|려|렸|린)|판매|매출|국민템|대세|입소문", t):
        return "sales"
    if re.search(r"평균|순위|시간|어제|오늘|비교|기간|예상|예측|한쪽", t):
        return "metric"
    return "cause"


_LIMIT = "검색 관심은 **판매량도, 검색한 사람 수도 아니에요**."
_NO_CAUSE = "**왜 늘었는지** 확인된 보도나 방송은 아직 찾지 못했어요. 짐작해서 정하지 않을게요."


def no_buy(text: str | None) -> bool:
    return bool(_NO_BUY.search(text or "") or _BAN.search(text or ""))


_ASK_NAME = "어떤 식품이 왜 떴는지 궁금하세요? 식품 이름을 말씀해 주시면 확인된 자료로 답할게요."


def answer(
    kind: str, kw: str | None, text: str, facts: dict | None = None, quiet: bool = False
) -> tuple[str, list[str]]:
    """facts: trend_facts.read 의 결과 (kw 가 있을 때). quiet: 앞에서 상품은 됐다고 했다 — 상품 버튼을 붙이지 않는다."""
    from app.services.chat import trend_facts

    if kw and facts is None:
        facts = trend_facts.read(kw, None)
    kw = facts["kw"] if facts else kw
    name = f"**{kw}**" if kw else "말씀하신 식품"
    chips = [f"{kw} 제품도 볼래"] if kw and not quiet and not no_buy(text) else []
    up = trend_facts.growth(facts) if facts else None
    rank = trend_facts.rank_line(facts) if facts else None
    src = facts["src"] if facts else ""
    guess = trend_facts.guess_line(facts)
    if kind == "why":
        if not facts:
            return _ASK_NAME, []
        more = [c for c in trend_facts.why_chips(facts) if chips or not c.endswith("제품도 볼래")]
        return trend_facts.why_md(facts), more
    if kind == "num":
        if not kw:
            return "어떤 식품의 숫자가 궁금하세요? 식품 이름을 말씀해 주시면 가진 자료에서 확인할게요.", []
        if up or rank:
            return "네, 있어요.\n\n" + "\n\n".join(x for x in (up, rank) if x) + f"\n\n{_LIMIT}", chips
        return (
            f"제가 가진 자료에는 {name} 검색이 몇 배 늘었는지가 없어요. 확인하지 못한 숫자는 말씀드리지 않을게요.",
            chips,
        )
    if kind == "source":
        if not up and not rank:
            return (
                f"제가 확인한 자료에는 {name}의 숫자가 없어요. 앞에서 나온 숫자가 있다면 제 자료로 확인된 값이 아니에요."
            ), chips
        return (
            "서로 다른 두 자료라서 따로 말씀드릴게요.\n"
            f"- **검색량**: {up or f'이 식품은 급상승 목록({trend_facts.SOURCE})에 없어요.'}\n"
            f"- **홈 카테고리 순위**: {rank or '이 식품은 목록(네이버 식품 검색어 순위)에 없어요.'}\n\n"
            "한쪽 자료에 없다고 다른 자료에도 없는 것은 아니에요."
            + (
                " 앞에서 한쪽만 보고 없다고 말씀드렸다면 그 답이 모자랐던 거예요."
                if re.search(r"없다|모른다|못\s*찾", text or "")
                else ""
            )
        ), chips
    if kind == "about":  # 식품 이름을 모를 때만 여기서 답한다 — 이름이 있으면 식품 상담(_food_question_turn)이 받는다
        return "어떤 식품이 궁금하세요? 식품 이름을 말씀해 주시면 어떤 식품인지, 어떻게 먹는지 알려 드릴게요.", []
    if kind == "oil":
        from app.services.chat import item_talk

        return item_talk.oil_md(kw, bool(re.search(r"가열|볶|튀기|튀김|부침|굽", text or ""))), chips
    if kind in ("health", "storage"):
        out = [health_md(kw)] if kind == "health" else []
        if _KEEP.search(text or ""):
            out.append(storage_md(kw))
        return "\n\n".join(out), chips
    if kind == "ban":
        return (
            f"네, {name} 상품은 보여 드리지 않을게요. 관련 글이 없으면 **없다고만** 말씀드리고 상품으로 대신하지 않을게요. "
            "상품이 필요해지면 그때 말씀해 주세요."
        ), []
    if kind == "find":
        return "어떤 식품의 제품을 볼까요? 식품 이름을 말씀해 주시면 바로 찾아볼게요.", []
    if kind == "times" and (m := _TIMES.search(text or "")):
        n = float(_NUM.get(m[1]) or m[1])
        pct = f"{(n - 1) * 100:g}"
        return (
            f"기준값의 **{n:g}배**가 됐다면 증가율은 **{pct}%**예요 (늘어난 만큼만 세요). "
            f"말씀하신 숫자로 계산한 것이고, 제가 확인한 자료는 아니에요. {_LIMIT}"
        ), chips
    if kind == "sales":
        return (
            f"그렇게 볼 수는 없어요. {_LIMIT} 지수는 기간 안에서 견준 상대값이라 몇 명이 찾았는지로 바꿀 수 없고, "
            "걱정이나 논란 때문에 찾는 사람이 늘기도 해요. 얼마나 팔렸는지는 판매 자료가 따로 있어야 알 수 있어요."
        ), chips
    if kind == "metric":
        return (
            "**지표와 기간이 같을 때만** 바로 견줄 수 있어요. 검색 지수와 순위는 다른 값이라 하나가 오르고 하나가 내려도 둘 다 맞을 수 있고, "
            "평균을 내면 뜻이 없어져요. 아직 끝나지 않은 오늘 값도 어제 하루치와 견주지 않아요 — 맞출 자료가 없으면 결론은 미뤄 두는 게 맞아요."
        ), chips
    if kind == "split":
        return (
            "나눠서 말씀드릴게요.\n"
            f"- **늘었다는 사실**: {up or rank or f'{name} 검색이 늘었는지는 제가 가진 자료로 확인하지 못했어요.'}\n"
            f"- **늘어난 이유**: 확인된 원인은 없어요.\n"
            + (f"- {guess}" if guess else
               "- **가능성(확인 안 됨)**: 방송·영상·기사, 계절, 행사 같은 일이 겹쳤을 수 있어요. 일반적인 예일 뿐 이번 이유라는 근거는 없어요.")
            + (f"\n\n{src}" if src else "")
        ), chips
    if kind == "sum":
        return (
            f"지금까지를 정리하면 이래요.\n- **대상**: {kw or '아직 정하지 않음'}\n"
            f"- **확인한 것**: {' '.join(x for x in (up, rank) if x) or '검색이 늘었는지 확인된 자료 없음'}\n"
            f"- **주의할 점**: {_LIMIT}\n"
            "- **남은 질문**: 왜 늘었는지 (확인된 원인 없음)\n"
            + (f"- {guess}\n" if guess else "")
            + (f"\n{src}\n\n" if src else "")
            + "말씀해 주신 숫자와 기간은 제가 확인한 자료가 아니라서 사실로 적지 않았어요."
        ), chips
    if src:
        return "\n\n".join(x for x in (up, src) if x), chips
    if guess:
        return "\n\n".join(x for x in (up, trend_facts.GUESS_HEAD, guess) if x), chips
    return (
        (f"{up}\n\n" if up else "")
        + f"{_NO_CAUSE} 영상이나 기사가 같은 때 나왔더라도 **시기가 겹친 것**이지 그것 때문이라는 증거는 아니에요. "
        "누가 확실하다고 적은 글도 날짜·출처를 확인할 수 있어야 근거가 돼요."
    ), chips


# 상품을 보여 준 뒤 다시 이유 이야기로 — 묻던 식품은 그대로다
_BACK = re.compile(
    r"검색\s*(?:증가|관심|량|이\s*(?:늘|는))|(?:이유|원인|배경)\S{0,2}\s*(?:설명|얘기|이야기|으로|로)|왜\s*(?:늘|떴|뜬|뜨)"
)


def back(text: str | None) -> bool:
    return bool(_BACK.search(text or ""))


def find_note(text: str) -> str | None:
    """'캡슐은 빼' — 검색으로 넘기면서 거르지 못하는 조건은 그렇다고 말한다."""
    m = re.search(r"([가-힣A-Za-z]{2,8}?)(?:은|는|도)?\s*(?:빼|제외|말고)", text or "")
    notes = []
    if re.search(r"가열|볶음|볶을|튀김|튀길|부침|요리용", text or ""):
        notes.append("**가열 요리에 써도 되는지**는 상품명만으로 확인하지 못해요. 판매처 상세의 사용법을 확인해 주세요.")
    if re.search(r"비싸(?:면|지\s*않)|비싼\s*(?:건|거|것)", text or ""):
        return " ".join([*notes, "너무 비싼 기준은 **금액**을 말씀해 주시면 그 안에서 다시 골라 드릴게요."])
    if notes:
        return " ".join(notes)
    return f"'{m[1]}' 제외는 자동으로 걸러 드리지 못해요 — 상품명과 상세 정보에서 확인해 주세요." if m else None
