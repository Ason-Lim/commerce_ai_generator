"""'찐빵 만드는 밀가루는?' — 요리에 쓰는 재료를 묻는 말 (2026-12-10 사용자 PDF · GPT 검토).

문장을 검색어로 바로 바꾸면 '찐빵 만드 밀가루'가 되고 완제품 찐빵·쌀가루가 섞였다.
→ 요리와 재료의 관계를 먼저 읽는다: {dish, ingredient, mode}
   mode: info_only('종류만 궁금해·살 건 아니고') · buy('추천해 줘·찾아 줘') · ask(그 밖의 질문 — 답 먼저, 관련 상품은 아래: 11-11 결정)
가루 종류 안내는 일반 조리 정보(제과·제빵 기본)만 — 레시피에 적힌 종류가 기준이라고 함께 말한다. 분량은 만들지 않는다.
지금은 밀가루 묶음만 (올리브유는 olive_guide, 피자 밀가루는 pizza_flour 가 맡는다).
"""

from __future__ import annotations

import re

_REL = re.compile(
    r"(?P<dish>[가-힣]{1,8}?)\s*(?:을|를)?\s*"
    r"(?:만드는\s*(?:데|데에)?\s*(?:쓰는|필요한|들어가는)?|만들\s*때\s*(?:쓰는|필요한)?|만들(?=\s)|빚는|반죽(?:에|할\s*때)?\s*(?:쓰는|넣는)?|"
    r"에\s*(?:쓰는|넣는|들어가는)|용)\s*"
    r"(?P<ing>밀가루|가루|중력분|강력분|박력분)"
)
_INFO_ONLY = re.compile(r"종류만|살\s*건\s*아니|사려는\s*건\s*아니|구매\s*(?:말고|는\s*아니)|정보만|설명만|알려만")
_BUY = re.compile(r"추천|찾아|골라|보여|사고\s*싶|살래|사려고|주문|구매할")
_NOT = re.compile(r"피자|피짜|pizza", re.I)  # pizza_flour 가 맡음

# 요리 → 많이 쓰는 밀가루 (일반 제과·제빵 정보: 빵=강력분 · 면·만두·찐빵=중력분 · 케이크·쿠키=박력분)
_GUIDE = (
    (r"찐빵|호빵|꽃빵|만두|교자|칼국수|수제비|국수|칼제비|전병|부침개|전\b", "중력분"),
    (r"식빵|모닝빵|바게트|베이글|소금빵|빵\b|브리오슈|도넛|난\b", "강력분"),
    (r"케이크|카스텔라|쿠키|머핀|마들렌|스콘|타르트|파운드|와플|팬케이크|핫케이크", "박력분"),
)
_EXTRA = {
    "중력분": "더 부드럽게 하려고 박력분을 섞는 레시피도 있어요",
    "강력분": "부드러운 빵은 박력분을 일부 섞기도 해요",
    "박력분": "바삭한 쿠키는 중력분을 쓰는 레시피도 있어요",
}


# 2026-12-10 사용자 화면('집에서 해물파전 만들려고 해. 부침가루 추천해 줘.' → '해물파전'으로 검색 · 응답 지연):
# 요리 이름 + 가루 상품(부침가루·튀김가루·빵가루) + 사려는 말이면 그 가루로 찾는다 (요리 이름으로 찾지 않음)
_POWDER = re.compile(r"(?P<ing>부침\s*가루|튀김\s*가루|빵\s*가루|부침개\s*가루|전\s*가루)")
_DISH_WORD = re.compile(
    r"(?P<dish>해물\s*파전|김치\s*전|부추\s*전|감자\s*전|호박\s*전|파전|빈대떡|부침개|장떡|"
    r"돈가스|돈까스|튀김|새우\s*튀김|오징어\s*튀김|탕수육|크로켓|고로케|커틀릿|가스)"
)


def _powder(text: str) -> dict | None:
    pm, dm = _POWDER.search(text), _DISH_WORD.search(text)
    if not pm or not dm or not _BUY.search(text) or _INFO_ONLY.search(text):
        return None
    ing = re.sub(r"\s+", "", pm.group("ing")).replace("부침개가루", "부침가루").replace("전가루", "부침가루")
    dish = re.sub(r"\s+", "", dm.group("dish"))
    if dish == ing.replace("가루", ""):  # '튀김가루'의 '튀김'은 요리 이름이 아님
        rest = text[: pm.start()] + text[pm.end() :]
        dm = _DISH_WORD.search(rest)
        if not dm:
            return None
        dish = re.sub(r"\s+", "", dm.group("dish"))
    return {"dish": dish, "ingredient": ing, "flour": None, "mode": "buy", "kind": "powder"}


def detect(text: str | None) -> dict | None:
    if not text or _NOT.search(text):
        return None
    if found := _powder(text):
        return found
    m = _REL.search(text)
    if not m:
        return None
    dish = m.group("dish")
    if dish in ("이", "그", "저", "뭘", "뭐", "어떤"):
        return None
    mode = "info_only" if _INFO_ONLY.search(text) else "buy" if _BUY.search(text) else "ask"
    return {"dish": dish, "ingredient": m.group("ing"), "flour": flour_for(dish), "mode": mode}


def flour_for(dish: str) -> str | None:
    for pat, flour in _GUIDE:
        if re.search(pat, dish or ""):
            return flour
    return None


def query(found: dict) -> str:
    """검색어 — 구조에서 만든다 (문장 조각 아님). 손님이 종류를 말했으면 그 종류."""
    ing = found["ingredient"]
    if found.get("kind") == "powder":
        return ing
    if ing in ("중력분", "강력분", "박력분"):
        return f"{ing} 밀가루"
    return f"{found['flour']} 밀가루" if found.get("flour") else "밀가루"


def answer_md(found: dict) -> str:
    dish, flour = found["dish"], found.get("flour")
    if found.get("kind") == "powder":
        return f"**{dish}**용으로 **{found['ingredient']}** 상품을 찾았어요 — 요리 이름이 아니라 가루로 찾았어요."
    if flour:
        # 2026-12-24: 크레페 케이크에도 '바삭한 쿠키는…'이 붙었다 — 쿠키 이야기는 쿠키에만
        extra = _EXTRA[flour] + " — " if flour != "박력분" or "쿠키" in dish else ""
        head = (
            f"**{dish} 반죽 가루**는 보통 **{flour}**을 많이 써요. {extra}쓰실 레시피에 적힌 종류가 기준이에요 "
            "(일반 조리 정보)."
        )
    else:
        head = f"**{dish}**에 어떤 밀가루를 쓰는지는 레시피마다 달라요 — 레시피에 적힌 종류(강력분·중력분·박력분)를 따르세요."
    tail = (
        f" {dish} 믹스는 가루에 팽창제 등이 섞인 배합 가루라 레시피가 따로이고, 쌀가루는 밀가루 대신 같은 양으로 바꿔 쓰지 않아요."
        if flour
        else ""
    )
    return head + tail


def chips(found: dict) -> list[str]:
    dish = found["dish"]
    if found.get("kind") == "powder":
        # 2026-12-10 GPT 검토: '가격 낮은 순·로켓배송만'은 상품 목록 칩에 이미 있다 — 한 번만
        return [f"{dish} 바삭하게 굽는 팁"] if found["ingredient"] == "부침가루" else []
    q = query(found)
    out = [f"{q} 1kg 추천해 줘", f"{dish} 믹스 추천해 줘", f"{dish} 만드는 방법"]
    return out if found["mode"] == "info_only" else out[1:]
