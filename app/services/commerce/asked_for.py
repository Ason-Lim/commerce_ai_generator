"""찾은 것과 다른 상품 거르기 — 과일을 찾는데 주스 · 국내산을 찾는데 수입산 (2026-12-16 사용자).

실제 서버: '선키스트 오렌지 추천'에 오렌지 소다·에너지 음료·카프리썬이, '자몽 추천'에 자몽칩이, '국내산 고등어'에 노르웨이 고등어가,
'국내산 식재료로 가족 반찬'에 남방대구가 추천됐다. 점수·정렬은 바꾸지 않고 **견주기 전에 후보에서만** 뺀다.
맞는 상품이 하나도 없으면 빼지 않고 그렇다고 알린다. 상품명만 본다 (쿠팡 검색은 분류·원산지를 주지 않음).
"""

from __future__ import annotations

import re

# ── 과일을 찾을 때 ──────────────────────────────────────────────────────────
FRUITS = (
    "사과|배|귤|감귤|포도|청포도|샤인머스캣|샤인머스켓|딸기|참외|수박|복숭아|단감|홍시|키위|바나나|망고|자두|체리|블루베리|"
    "한라봉|천혜향|레드향|황금향|멜론|오렌지|레몬|라임|자몽|파인애플|무화과|석류|살구"
).split("|")
_SAME = ({"귤", "감귤", "한라봉", "천혜향", "레드향", "황금향"}, {"포도", "청포도", "샤인머스캣", "샤인머스켓"})
_NOT_FOR = r"(?!\s*(?:청?용|과(?![가-힣])|만들))"  # '주스용 사과'·'완숙토마토 주스과'·'잼 만들기 딸기'는 생과일
_F = "|".join(sorted(FRUITS, key=len, reverse=True))
_MADE = re.compile(
    rf"(?:주스|쥬스|잼|쨈|퓨레|시럽|식초|케이크|라떼|스무디|빙수|샐러드|모찌|타르트){_NOT_FOR}|(?<!과)즙(?!\s*용)|"
    r"음료|에이드|소다(?![가-힣])|탄산|스파클링|에너지\s*드링크|농축액|원액|카프리썬|"
    r"젤리(?!\s*(?:같|처럼|식감))|캔디|사탕|초콜릿|과자|쿠키|아이스\s*(?:크림|바(?![가-힣]))|셔벗|샤베트|요거트|요구르트|우유|"
    r"(?:칩|말랭이|건과일?|동결\s*건조)(?![가-힣])|건조|말린|분말|가루|통조림|후르츠\s*칵테일|수제청|과일청|"
    rf"(?:{_F})(?:청|차|칩|맛|즙)(?![가-힣])|(?:오렌지|레몬|딸기|포도|사과|자몽|망고)향(?![가-힣])|"
    r"\d\s*ml(?![A-Za-z])|\d\.\d+\s*L(?![A-Za-z])|\d\s*리터",
    re.IGNORECASE,
)
# 손님이 과일 자체가 아니라 만든 것·쓰임을 말했으면 거르지 않는다 (과일 말이 들어간 다른 상품)
_ASK_OTHER = re.compile(
    r"냉동|얼린|소스|드레싱|안주|디저트|간식|빵|떡|인절미|크림|와인|세트\s*메뉴|마실|마시는|보충제|영양제|건강식품|오일|향수|"
    r"티백|(?<![가-힣])차(?![가-힣])|(?<![가-힣])청(?![가-힣])"
)


def fruit(query: str | None, text: str | None) -> str | None:
    """생과일을 찾는 말이면 그 과일 ('선키스트 오렌지' → '오렌지'). 주스·잼·칩처럼 만든 것을 찾으면 None."""
    said = f"{query or ''} {text or ''}"
    if _MADE.search(said) or _ASK_OTHER.search(said):
        return None
    words = [w for w in re.split(r"[^가-힣A-Za-z0-9]+", query or "") if w]
    hit = [w for w in words if w in FRUITS]
    return hit[0] if len(hit) == 1 else None


def _is_fruit(title: str, want: str) -> bool:
    if _MADE.search(title):
        return False
    if want in title:
        return True
    same = next((s for s in _SAME if want in s), {want})
    # 이름이 없고 다른 과일만 적혀 있으면 다른 상품 ('오렌지'에 '썬키스트 감귤')
    return any(w in title for w in same) or not any(len(w) > 1 and w in title for w in FRUITS)


def fresh_fruit(cards: list[dict], query: str | None, text: str | None) -> tuple[list[dict], str | None]:
    """(생과일 후보, 안내). 생과일이 하나도 없으면 그대로 두고 안내한다."""
    want = fruit(query, text)
    if not want or not cards:
        return cards, None
    kept = [c for c in cards if _is_fruit(c.get("title") or "", want)]
    if kept:
        return kept, None
    return cards, f"생{want} 상품을 찾지 못했어요 · 아래는 음료·간식처럼 {want}로 만들었거나 다른 과일인 상품이에요"


# ── 국내산을 찾을 때 ─────────────────────────────────────────────────────────
DOMESTIC = re.compile(r"국내산|국산(?!화)")
_NOT_ONLY = re.compile(r"(?:국내산|국산)(?:이|은|을)?\s*(?:말고|아니|아닌|빼고|이든|든)|수입|외국산|원양")
STATED = re.compile(r"국내산|(?<![가-힣])국산(?!화)|한우|한돈|우리\s*농산물")
# 이름만으로 수입·원양임을 아는 어종 + 나라 이름. 중국·일본은 '중국집'·'일본식'이 있어 '산'까지 본다
FOREIGN = re.compile(
    r"수입|원양산|중국산|일본산|남방\s*대구|은대구|메로(?![가-힣])|파타고니아|"
    r"노르웨이|러시아|칠레|호주(?!머니)|미국|베트남|태국|페루|캐나다|뉴질랜드|스페인|이탈리아|아르헨티나|세네갈|모리타니|"
    r"에콰도르|알래스카|대서양|필리핀|인도네시아|말레이시아|덴마크|네덜란드|우루과이"
)
NOTE = "상품명에 국내산 표기가 없는 상품도 있어요 · 원산지는 판매처에서 확인해 주세요"


def wants_domestic(text: str | None) -> bool:
    return bool(DOMESTIC.search(text or "")) and not _NOT_ONLY.search(text or "")


def is_foreign(title: str | None) -> bool:
    """상품명으로 수입산임을 알 수 있나 ('국내산'이라고 함께 적혀 있으면 판단하지 않는다)."""
    return bool(FOREIGN.search(title or "")) and not STATED.search(title or "")


def origin_note(cards: list[dict]) -> str | None:
    """국내산을 찾았는데 상품명에 그 표기가 없는 상품이 섞여 있으면 안내."""
    return NOTE if any(not STATED.search(c.get("title") or "") for c in cards) else None


def domestic(cards: list[dict], text: str | None) -> tuple[list[dict], str | None]:
    """(수입산을 뺀 후보, 안내). 모두 수입산이면 그대로 두고 그렇다고 알린다."""
    if not cards or not wants_domestic(text):
        return cards, None
    kept = [c for c in cards if not is_foreign(c.get("title"))]
    if not kept:
        return (
            cards,
            "국내산으로 볼 수 있는 상품을 찾지 못했어요 · 아래는 상품명에 수입산으로 보이는 표시가 있는 상품이에요",
        )
    return kept, origin_note(kept)
