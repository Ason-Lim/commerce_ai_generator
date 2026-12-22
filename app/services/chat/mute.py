"""'상품 검색은 끄고'·'제품은 지금 안 봐'·'검색은 띄우지 마' — 상품을 내지 않고 물은 것에만 답한다 (2026-12-22 측정).

측정에서 '상품 검색은 끄고 재료랑 굽는 순서만'에 상품 두 개를, '음료 페어링도 추천해 줘. 상품 검색은 띄우지 마'에 '음료나 차' 검색을,
'제품은 지금 안 봐'에 상품 네 개를 냈다.

- 끄라는 말은 이 대화에 남긴다 (buy_conds.mute). 손님이 다시 상품을 찾아 달라고 하면 풀린다.
- 끄라는 절을 뗀 나머지가 진짜 부탁이다. 요리·음료·이유·식품 질문이면 그 답을 하고, 아니면 알겠다고만 한다.
- 음료 조합과 굽는 순서는 일반적인 안내다. 분량·시간·익은 정도는 지어내지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_THING = r"(?:상품|제품|물건|쇼핑|링크|광고|살\s*(?:거|것))"
_OFF = (
    r"(?:꺼\s*(?:줘|두|놔|주)|끄고|끄자|끄고서|끌게|띄우지\s*(?:말|마)|안\s*(?:띄워|봐|볼|보여|찾|나오|필요)|보류|필요\s*없|"
    r"하지\s*(?:말|마)|찾지\s*(?:말|마)|보여\s*주지\s*(?:말|마)|내지\s*(?:말|마)|멈추|멈춰)"
)
_ASKED = re.compile(
    rf"(?:{_THING}\s*)?검색\S{{0,2}}\s*(?:(?:지금|아직|당장|일단|더|이제|오늘)\S{{0,2}}\s*)*{_OFF}[가-힣]*"
    rf"|{_THING}(?:은|는|을|를|도)\s*(?:(?:지금|아직|당장|일단|더|이제|오늘)\S{{0,2}}\s*)*{_OFF}[가-힣]*"
    r"|더\s*(?:검색|찾)\S{0,3}\s*(?:말|마)[가-힣]*"
)
_AGAIN = re.compile(
    r"(?:찾아|골라)(?![가-힣]|\s*(?:줘|주|봐|달))|(?:찾아|추천해|추천|골라|보여)\s*(?:줘|주|봐|달)|(?:상품|제품)\S{0,2}\s*(?:볼래|볼게|보자|찾)|사고\s*싶|검색해"
)
# 상품을 찾아 달라는 말이 아니라 글로 된 답을 달라는 말
_TEXT_ASK = re.compile(r"페어링|어울리|레시피|만드는|차이|이유|배경|정리|순서|조건|왜|방법")
_COOK = re.compile(r"만들|만드는|요리|굽|구워|레시피|조리|끓|볶")
_DRINK = re.compile(r"(?:음료|(?<![가-힣])차(?![가-힣])|차나|차랑|커피|티(?![가-힣])|마실|마시)")
_PAIR = re.compile(r"어울|페어링|곁들|같이\s*마|함께\s*마|궁합")
_QUESTION = re.compile(r"\?|뭐|무엇|어떤|어때|차이|나아|나은|좋아|왜|알려|궁금|되나|돼\s*$|설명")
ACK = "네, **상품은 찾지 않을게요.** 다시 보고 싶으시면 '상품 찾아줘'라고 말씀해 주세요."


def asked(text: str | None) -> bool:
    return bool(_ASKED.search(" ".join((text or "").split())))


def again(text: str | None) -> bool:
    """껐던 상품 찾기를 다시 켜는 말인가."""
    t = " ".join((text or "").split())
    return bool(_AGAIN.search(t)) and not asked(t) and not _TEXT_ASK.search(t)


def rest(text: str | None) -> str:
    """끄라는 절을 뗀 나머지 부탁. '아직 음료는 살 건 아니니까'도 함께 뗀다."""
    t = " ".join((text or "").split())
    t = re.sub(
        r"[^,.!?]*살\s*(?:건|것은|거는|생각)\S*\s*(?:아니|없)[^,.!?]*?(?=\s*(?:상품|제품|검색)|[,.!?]|$)", " ", t
    )
    t = _ASKED.sub(" ", t)
    return re.sub(r"\s+([,.!?])", r"\1", re.sub(r"\s+", " ", t)).strip(" ,.")


def kind(text: str | None) -> str:
    """나머지 부탁의 갈래 — cook · drink · question · none."""
    t = rest(text)
    if _DRINK.search(t) and _PAIR.search(t):
        return "drink"
    if _COOK.search(t) and re.search(r"재료|순서|레시피|만드는\s*법|방법", t):
        return "cook"
    return "question" if len(t) >= 4 and _QUESTION.search(t) else "none"


def dishes(text: str | None) -> list[str]:
    """'양식 스테이크랑 샐러드 만들 건데' → ['스테이크', '샐러드']."""
    from app.services.chat import search_gate

    t = re.split(r"만들|만드는|요리|굽|구워|레시피|조리|끓|볶", rest(text))[0]
    out = []
    for w in re.findall(r"[가-힣]+", t):
        w = re.sub(r"(?:이랑|랑|하고|을|를)$", "", w)
        if len(w) >= 2 and not search_gate._meta_word(w) and search_gate.known_food(w) and w not in out:
            out.append(w)
    return out[:3]


STEAK_MD = (
    "**재료**\n- 스테이크용 고기, 소금, 후추, 굽는 기름\n- 있으면 좋은 것: 버터, 마늘\n{side}\n"
    "**순서**\n1. {first}고기 겉의 물기를 닦고 소금·후추를 뿌려요.\n2. 팬을 충분히 달군 뒤 기름을 두르고 고기를 올려요.\n"
    "3. 한 면에 색이 나면 뒤집고, 두꺼우면 불을 낮춰 속까지 익혀요.\n4. 불에서 내려 잠시 두었다가 썰어요.{last}\n\n"
    "일반적인 순서예요. 고기 두께마다 달라서 굽는 시간은 적지 않았어요. 속까지 익었는지는 겉색만으로 알 수 없으니 조리용 온도계로 확인해 주세요."
)


def steak_md(names: list[str]) -> str:
    salad = "샐러드" in names
    return (
        "상품은 찾지 않고 **"
        + "·".join(names)
        + "**에 필요한 것만 적었어요.\n\n"
        + STEAK_MD.format(
            side="- 샐러드: 잎채소, 드레싱\n" if salad else "",
            first="샐러드 채소를 먼저 씻어 물기를 빼 두고, " if salad else "",
            last="\n5. 먹기 직전에 채소를 드레싱에 버무려 곁들여요." if salad else "",
        )
    )


_DRINKS = (
    (
        re.compile(r"초콜릿|초코|브라우니|가나슈"),
        "초콜릿 디저트",
        (("드립 커피", "쌉쌀해서 진한 단맛을 끊어 줘요"), ("우유", "진한 맛을 부드럽게 받쳐 줘요")),
    ),
    (
        re.compile(r"떡|약과|한과|유과|양갱|인절미|모찌|화과자"),
        "떡·한과",
        (("녹차", "씁쓸한 맛이 조청·팥의 단맛과 균형이 맞아요"), ("보리차·메밀차", "구수해서 고물 맛을 가리지 않아요")),
    ),
    (
        re.compile(r"치즈|빵|샌드위치"),
        "빵·치즈",
        (("홍차", "떫은맛이 기름진 맛을 정리해 줘요"), ("드립 커피", "구운 향과 잘 맞아요")),
    ),
)
_DRINK_BASE = (
    ("얼그레이 홍차", "향이 또렷해서 버터 향 나는 구움과자와 잘 맞아요"),
    ("루이보스", "떫은맛이 적어 단 디저트와 편하게 마셔요. 카페인도 없는 차예요"),
    ("드립 커피", "쌉쌀한 맛이 단맛을 정리해 줘요"),
)


def drinks_md(food: str | None, text: str = "") -> str:
    said = f"{text} {food or ''}"
    name, rows = next(((n, r) for rx, n, r in _DRINKS if rx.search(said)), (food or "달콤한 디저트", _DRINK_BASE))
    return (
        f"**{name}**에 곁들이기 좋은 음료예요. 상품은 찾지 않았어요.\n\n"
        + "\n".join(f"- **{a}** — {b}" for a, b in rows)
        + "\n\n일반적인 조합이라 취향에 따라 다를 수 있어요. 앞서 말씀하신 디저트 조건은 그대로 둘게요."
    )


def still_md(text: str) -> str:
    if _QUESTION.search(text or ""):
        return "그 질문에는 지금 확인된 정보로 답하지 못했어요. **상품은 말씀하신 대로 찾지 않았어요.** 다시 보고 싶으시면 '상품 찾아줘'라고 말씀해 주세요."
    return "네, 참고할게요. **상품은 계속 찾지 않고 있어요.** 다시 보고 싶으시면 '상품 찾아줘'라고 말씀해 주세요."
