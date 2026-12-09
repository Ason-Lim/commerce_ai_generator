"""2026-12-08 GPT 검토('가장 인기있는 통밀 주머니빵을 소개해줘') — 인기 기준은 확인할 수 없다.

판매량·후기 수·최근 후기 증가 같은 인기 정보를 받지 못한다 (쿠팡 파트너스 검색 결과에는 없음).
가격이 낮거나 로켓배송이라고 인기 상품은 아니다 → 인기를 물으면 확인할 수 없다고 먼저 밝히고,
앞 후보에서 하나를 고른 근거와 함께 소개한다 ('인기 1위라는 뜻은 아님'). 새 검색에는 한 줄 안내.
"""

from __future__ import annotations

import re

POPULAR_RE = re.compile(r"인기\s*(?:있|많|높|좋|최고|1위|순|상품|제품|템)|가장\s*인기|제일\s*인기|잘\s*팔리|많이\s*팔리|"
                        r"베스트\s*셀러|베스트(?:\s*상품)?|판매\s*량|판매\s*1위|많이\s*(?:사는|산|구매)|"
                        r"후기\s*(?:많|좋)|리뷰\s*(?:많|좋)|평(?:점|이)?\s*(?:좋|높)")
_REF = re.compile(r"(?:그|이|위|앞)\s*(?:중|중에서|중에|목록|상품)|여기서|이\s*중")
LIMIT = ("지금 확보한 상품 정보에는 판매량이나 후기 수가 없어 **가장 인기 있는 상품은 확인하기 어려워요.** "
         "가격이 낮거나 로켓배송 표시가 있다고 인기 상품인 것은 아니에요.")
SEARCH_NOTE = ("인기 순으로 고르지 못했어요 — 판매량·후기 수 정보를 받지 못해 인기를 확인할 수 없어요. "
               "아래는 '고른 기준'에 적은 기준으로 고른 후보예요")


def asks_popular(text: str) -> bool:
    return bool(POPULAR_RE.search(text or ""))


def follows_shown(text: str, shown_food: str | None) -> bool:
    """앞 목록과 같은 식품이거나 앞 목록을 가리키는 인기 질문인가 (다른 식품이면 평소 검색 + 안내 한 줄)."""
    if not asks_popular(text) or not shown_food:
        return False
    flat, food = re.sub(r"\s+", "", text or ""), re.sub(r"\s+", "", shown_food)
    return food in flat or bool(_REF.search(text or "")) or bool(re.search(r"(?:거|걸|것)\s*(?:하나|좀|소개|추천|알려)", text or ""))
