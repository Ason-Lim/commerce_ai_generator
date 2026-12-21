"""구체 품명 + '먹는 법' 질문 (2026-12-21 사용자 시험 PDF '요즘 뜨는 화과자, 맛있게 먹는 법 알려줘').

'요즘 뜨는'이 문장 전체를 덮어 화과자는 사라지고 일반 트렌드 간식 상품 6개가 나왔다.
화과자는 '먹는 법'을 따로 알려 줄 음식이 아니라 꽃 모양으로 예쁘게 빚은 앙금 과자라 선물로 많이 찾는다 (사용자 설명).
그래서 대상(화과자)을 지키고, 먹는 법 대신 '크리스마스·연말 선물로 예쁜 화과자를 추천해 드릴까요?'를 되묻는다.
상품 카드는 붙이지 않는다 (구매 요청 없음). '요즘 뜨는'은 확인하지 않은 배경이라 단정하지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import re

ITEMS = {
    "화과자": {
        "what": "꽃·계절 모양으로 예쁘게 빚은 앙금 과자",
        "ask": "크리스마스나 연말 선물로 예쁜 화과자를 추천해 드릴까요?",
        "yes": "선물용 화과자 추천해 줘",
        "plain": "화과자 찾아줘",
    },
}
_EAT = re.compile(r"먹는\s*(?:법|방법)|맛있게\s*(?:먹|즐)|어떻게\s*(?:먹|즐)|먹으면\s*좋|곁들")
_TREND = re.compile(r"요즘|유행|뜨는|인기|핫한|화제")
_NOT = re.compile(r"레시피|만드는|만들|사고\s*싶|가격|얼마|살래|살\s*거|살\s*만|제품|상품|추천|골라|찾아|보여|선물")


def read(text: str) -> dict | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 80 or not _EAT.search(t) or _NOT.search(t):
        return None
    for name in ITEMS:
        if name in t:
            return {"item": name, "trend": bool(_TREND.search(t))}
    return None


def answer(got: dict) -> tuple[str, list[str]]:
    it = ITEMS[got["item"]]
    md = f"**{got['item']}**는 {it['what']}라서, 먹는 방법을 따로 알려 드리기보다 선물로 많이 찾으세요. {it['ask']}"
    if got.get("trend"):
        md += "\n\n'요즘 뜨는지'는 지금 자료로 확인하지 못해서 그렇다고 말씀드리지 않았어요."
    return md, [it["yes"], it["plain"]]
