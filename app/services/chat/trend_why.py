"""검색 관심이 왜 늘었나 · 그 숫자가 무슨 뜻인가 — 상품을 찾지 않고 답한다 (2026-12-21 처음 보는 문장 측정).

무엇이 잘못됐나: 간식 밖 식품의 '왜 떴어?'와 이어지는 말('그 영상 때문인가?'·'네 배면 400% 는 거지?')을 받는 곳이 없어
문장의 첫 낱말('영상'·'배'·'평균')로 상품을 검색했다. '살 생각은 없고'라고 해도 마찬가지였다.

- 원인을 만들지 않는다. 순위와 날짜·출처가 확인된 계기는 예전 답(cat_talk 의 why_up)을 그대로 쓴다.
- 검색 관심은 판매량도 사람 수도 아니다. 손님이 말한 숫자는 우리가 확인한 자료가 아니라고 밝힌다.
- 배수 → 증가율만 계산한다 (네 배 = 300% 증가).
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
    if len(w) < 3 or w[-1] not in "은는이가을를도":
        return w
    batchim = (ord(w[-2]) - 0xAC00) % 28 != 0
    return w[:-1] if w[-1] == "도" or batchim == (w[-1] in "은이을") else w


def _kw(t: str) -> str | None:
    """묻는 대상 — 문장 앞쪽의 첫 이름씨 꼴 ('홍화씨기름, 요 며칠 …' → 홍화씨기름). 확실하지 않으면 None."""
    from app.services.chat import search_gate

    for w in re.findall(r"[가-힣A-Za-z]+", t)[:4]:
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
        return base
    return None


def read(text: str, bare: bool = False) -> dict | None:
    """새 질문 — {'kind': 'why'|…, 'kw': 이름 또는 None}. 표에 있는 유행 식품은 예전 답(trend_judge)이 받는다.
    bare: 보던 상품이 없을 때 — 무엇인지 말하지 않은 '갑자기 뜬 배경만 정리해줘'도 받아 식품 이름을 묻는다."""
    from app.services.chat import trend_judge

    t = " ".join((text or "").split())
    if not 4 <= len(t) <= 80 or _NOT.search(t):
        return None
    if _METRIC.search(t):
        return {"kind": _kind(t), "kw": None}
    if _WHY.search(t) and _RISE.search(t) and trend_judge.food_in(t) is None:
        kw = _kw(t)
        if kw or (bare and not _AWAY.search(t)):
            return {"kind": "why", "kw": kw}
    return None


def theirs(text: str, posts: list | None = None) -> bool:
    """먼저 답하던 곳이 있는 말 — 발행된 트렌드 글 · 이 서비스의 자료 설명 · 아는 식품의 '왜 유행해?'(글 안내 뒤 상품 후보)."""
    from app.services.chat import about_us, search_gate
    from app.services.trend_posts import qa

    if about_us.topic(text) not in (None, "why_name"):  # '이름이 왜 오르내려'의 이름은 서비스 이름이 아니다
        return True
    if not qa.intent(text):
        return False
    if posts and qa.find(text, posts):
        return True
    kw = _kw(" ".join((text or "").split()))
    return bool(kw and search_gate.known_food(kw) and not _NO_BUY.search(text))


def follow(text: str) -> dict | None:
    """바로 앞이 이 답일 때의 이어지는 말. 다른 부탁·새 식품 이름이면 None."""
    from app.services.chat import search_gate

    t = " ".join((text or "").split())
    if not t or len(t) > 80:
        return None
    if _FIND.search(t) and not _NO_BUY.search(t):
        words = [w for w in re.findall(r"[가-힣]+", t) if search_gate._JOSA.sub("", w) in search_gate._known_words()]
        return None if words else {"kind": "find"}
    if _AWAY.search(t):
        return None
    if any(search_gate._JOSA.sub("", w) in search_gate._known_words() for w in re.findall(r"[가-힣]+", t)):
        return None
    if len(t.split()) < 3:  # '육포'·'고구마 말랭이'처럼 새 식품 이름만 말했을 수 있다
        return None
    return {"kind": _kind(t)}


def _kind(t: str) -> str:
    if _TIMES.search(t) and re.search(r"%|퍼|증가|늘", t):
        return "times"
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
_NO_CAUSE = "**왜 늘었는지**는 확인된 자료가 없어 짐작해서 정하지 않을게요."


def answer(kind: str, kw: str | None, text: str) -> tuple[str, list[str]]:
    name = f"**{kw}**" if kw else "말씀하신 식품"
    chips = [f"{kw} 제품도 볼래"] if kw and not _NO_BUY.search(text or "") else []
    if kind == "why":
        from app.services.chat import cat_talk

        md, _ = cat_talk.answer({"kind": "why_up", "kw": kw})
        if not kw:
            return md, []
        return md + ("" if "판매" in md or "팔렸" in md else f"\n\n{_LIMIT}"), chips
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
            f"나눠서 말씀드릴게요.\n- **확인된 것**: {name}의 검색 관심이 왜 달라졌는지 확인된 원인은 없어요.\n"
            "- **가능성(확인 안 됨)**: 방송·영상·기사, 계절, 행사 같은 일이 겹쳤을 수 있어요. 일반적인 예일 뿐 이번 이유라는 근거는 없어요."
        ), chips
    if kind == "sum":
        return (
            f"지금까지를 정리하면 이래요.\n- **대상**: {kw or '아직 정하지 않음'}\n- **주의할 점**: {_LIMIT}\n"
            "- **남은 질문**: 왜 늘었는지 (확인된 원인 없음)\n말씀해 주신 숫자와 기간은 제가 확인한 자료가 아니라서 사실로 적지 않았어요."
        ), chips
    return (
        f"{_NO_CAUSE} 영상이나 기사가 같은 때 나왔더라도 **시기가 겹친 것**이지 그것 때문이라는 증거는 아니에요. "
        "누가 확실하다고 적은 글도 날짜·출처를 확인할 수 있어야 근거가 돼요."
    ), chips


def find_note(text: str) -> str | None:
    """'캡슐은 빼' — 검색으로 넘기면서 거르지 못하는 조건은 그렇다고 말한다."""
    m = re.search(r"([가-힣A-Za-z]{2,8}?)(?:은|는|도)?\s*(?:빼|제외|말고)", text or "")
    return f"'{m[1]}' 제외는 자동으로 걸러 드리지 못해요 — 상품명과 상세 정보에서 확인해 주세요." if m else None
