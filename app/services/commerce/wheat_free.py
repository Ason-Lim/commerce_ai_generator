"""'글루텐 빼고'·'밀가루 안 들어간' — 보통 밀로 만드는 상품을 추천하지 않는다 (2026-12-24 실제 서버: 글루텐을 빼 달라는데 약과를 권했다).

빼 달라는 말은 상품명에 그 글자가 있을 때만 걸렀다. 약과·쿠키 이름에는 '글루텐'도 '밀가루'도 적혀 있지 않다.

- 보통 밀·보리·호밀이 들어가는 종류(빵·과자·면·튀김옷·장류)는 **글루텐프리 표기가 있을 때만** 남긴다.
- 우리 자료(품목제조보고 원재료·푸드QR)에 밀이 적힌 상품은 이름과 관계없이 뺀다.
- 남은 상품도 글루텐이 없다고 말하지 않는다. 이름만으로는 알 수 없다고 늘 알린다.
- '쌀빵'·'쌀쿠키'는 밀 글루텐을 섞은 것이 많아 표기가 없으면 뺀다.
"""

from __future__ import annotations

import re

WORDS = ("글루텐", "밀가루", "밀")
_NAME = r"(?:글루텐|밀가루|소맥|(?<![가-힣])밀)"
_LEAVE = (
    r"(?:\s*(?:성분|음식|제품|식품|종류))?(?:은|는|이|가|도|을|를|이랑|랑)?\s*(?:다|전부|아예|꼭|절대|좀)?\s*"
    r"(?:빼|뺀|빠진|제외|없는|없이|없어야|말고|안\s*(?:들|먹|돼|되|넣|쓴|맞)|못\s*(?:먹|드)|피해|피하|걸러|싫|"
    r"(?:들어간|들어\s*있는|든|들어가는|섞인)\s*(?:거|것|건|걸|음식|제품|상품)\S*\s*(?:다\s*)?(?:빼|제외|말고|피|안|못|싫|걸러))"
)
_TOLD = re.compile(_NAME + _LEAVE)
_FREE = r"글루텐\s*-?\s*(?:프리|free)|gluten\s*-?\s*free|무\s*글루텐|노\s*글루텐|글루텐\s*(?:없는|제로|0\s*%)"
_FREE_ASK = re.compile(_FREE, re.I)
_RECIPE = re.compile(r"레시피|만드는|만들|끓이|조리")

_NO_FLOUR = r"(?:밀가루|밀)\s*(?:없는|제로|무첨가|0\s*%|안\s*(?:들|넣|쓴))|(?:무|노)\s*밀가루"
_GRAIN = r"통밀|호밀|우리밀|듀럼|세몰리나|소맥|맥아|엿기름|글루텐|밀가루|밀떡|밀면|(?<![가-힣])밀(?![가-힣])|보리(?!\s*(?:먹|굴비))"
_KINDS = (
    # 빵·과자
    r"빵(?!\s*(?:에|용))|바게트|바게뜨|치아바타|크루아상|크로와상|크로플|베이글|머핀|스콘|도넛|도너츠|꽈배기|고로케|크로켓|핫도그|버거|"
    r"샌드위치|토스트|또띠아|토르티야|피자|케이크|케익|카스테라|카스텔라|브라우니|티라미수|타르트|(?<!스)(?<!와이)파이(?!애플|토)|"
    r"쿠키|비스킷|비스켓|크래커|크랙커|프레첼|프레즐|웨이퍼|웨하스|마들렌|휘낭시에|피낭시에|까눌레|카눌레|와플|호떡|호두과자|만쥬|월병|"
    r"약과|한과|두부\s*(?:과자|스낵|칩)|매작과|타래과|전병|시리얼|그래놀라|콘\s*푸?플?레?이크|"
    r"새우깡|오예스|몽쉘|홈런볼|칸쵸|빼빼로|포키|다이제|오레오|쿠크다스|맛동산|양파링|카스타드|버터링|마가렛트|초코송이|고래밥|롯데샌드|크라운산도|"
    # 면·만두
    r"파스타|스파게티|스파게띠|펜네|푸실리|마카로니|링귀니|페투치네|라자냐|뇨끼|라면|라멘|우동|짬뽕|짜장|자장|소면|중면|(?<!쌀)(?<!쌀 )국수|"
    r"소바|메밀면|냉면|쫄면|수제비|(?:중화|볶음|비빔|칼국)면|만두|교자|딤섬|춘권|"
    # 튀김옷·가루·어묵·장류·국물
    r"부침가루|튀김(?!\s*(?:용|기))|빵가루|까스|돈가스|커틀릿|후라이드|프라이드|너겟|텐더|닭강정|어묵|오뎅|맛살|떡볶이|"
    r"간장(?!\s*용)|고추장|쌈장|된장|춘장|쯔유|굴소스|데리야끼|데리야키|카레|(?:스프|수프)(?!레|라|링)"
)
# 글루텐프리 표기가 있으면 남긴다. '밀가루 없는'만 적혀 있으면 호밀·보리는 여전히 뺀다
RX = re.compile(
    rf"^(?!.*(?:{_FREE}))(?:.*?(?:통밀|호밀|맥아|보리(?!\s*(?:먹|굴비)))|(?!.*(?:{_NO_FLOUR})).*?(?:{_GRAIN}|{_KINDS}))", re.I | re.S
)
_BROAD = re.compile(r"과자|스낵|간식|디저트|빵|면$|국수|시리얼|믹스|가루|소스|간장|고추장")


def told(text: str | None) -> str | None:
    """글루텐·밀을 빼 달라는 말이면 기억할 이름. '글루텐프리 과자'처럼 찾는 말은 asked 가 본다."""
    t = " ".join((text or "").split())
    m = None if _RECIPE.search(t) else _TOLD.search(t)
    return ("글루텐" if m[0].startswith("글루텐") else "밀가루") if m else None


def asked(text: str | None) -> str | None:
    t = " ".join((text or "").split())
    return told(t) or ("글루텐" if _FREE_ASK.search(t) and not _RECIPE.search(t) else None)


def goods(text: str | None) -> str | None:
    """'밀가루 안 들어간 간식 추천해줘' → '글루텐프리 과자' (표기가 있는 상품이 앞에 오게). 이름이 넓어 뺄 말만 남는 문장에서 찾는 것."""
    t = _TOLD.sub(" ", " ".join((text or "").split()))
    m = re.search(r"간식|과자|디저트|스낵|빵|국수|면(?=\s|을|를)", t) if told(text) else None
    word = "과자" if m and m[0] in ("간식", "디저트", "스낵") else m and m[0]      # 상품명에는 '간식'이라고 잘 적지 않는다
    return f"글루텐프리 {word}" if word and re.search(r"추천|찾아|골라|보여|살래|사\s*고\s*싶|있어|있나", t) else None


def bad(title: str | None) -> bool:
    """추천에서 뺄 상품인가 — 보통 밀로 만드는 종류인데 글루텐프리 표기가 없거나, 원재료 자료에 밀이 적혀 있다."""
    return bool(RX.search(title or "")) or _known(title)


def _known(title: str | None) -> bool:
    from app.services.commerce import ingredients

    try:
        label = ingredients.label(title) or {"allergens": [], "raw": ""}
        raws = [label["raw"], (ingredients.find(title) or {}).get("raw")]
        return "밀" in label["allergens"] or any(n == "밀" for raw in raws for n, _w in ingredients.allergens(raw))
    except Exception:  # noqa: BLE001 — 자료를 못 읽어도 이름 기준 거르기는 한다
        return False


def query(q: str) -> str:
    """보통 밀로 만드는 것을 찾을 때는 글루텐프리 상품을 찾는다."""
    return q if _FREE_ASK.search(q or "") or not (RX.search(q or "") or _BROAD.search(q or "")) else f"글루텐프리 {q}"


def will_skip(word: str) -> str:
    """뺀다고 약속하는 말 — 무엇까지 가려낼 수 있는지 함께."""
    return (
        f"빵·과자·면처럼 **보통 밀이 들어가는 상품은 글루텐프리 표기가 있을 때만** 보여 드릴게요. 상품명만으로는 글루텐이 없는지 "
        f"확인할 수 없으니 포장의 원재료와 알레르기 표시를 꼭 봐 주세요. 다시 보고 싶으시면 '{word} 다시 넣어 줘'라고 말씀해 주세요."
    )


def note(word: str, hit: int, shown: bool = True) -> str:
    head = f"**{word}**{'을' if word == '글루텐' else '를'} 빼 달라고 하셔서 "
    head += f"보통 밀이 들어가는데 글루텐프리 표기가 없는 상품 {hit}개를 뺐어요." if hit else "보통 밀이 들어가는 상품은 글루텐프리 표기가 있을 때만 보여 드려요."
    tail = " 남은 상품도 **글루텐이 없다고 확인된 것은 아니에요.**" if shown else ""
    return f"{head}{tail} 드시기 전에 포장의 원재료와 알레르기 표시를 꼭 확인해 주세요."
