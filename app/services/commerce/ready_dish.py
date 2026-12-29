"""재료 이름만 말했으면 재료 먼저 — '매생이'에 '매생이굴국'이 1번이던 것 (2026-12-29 사용자).

왜: 가공품을 뒤로 보내는 검사(as_asked)가 채소·수산물 이름 목록에만 걸려, 목록에 없는 식품은 요리가 1번이 됐다. 실제 쿠팡 상품으로
81가지를 재 보니 매생이(굴국)·파래(무침)·코다리(조림)·재첩(국)·메추리알(장조림)·사골(곰탕) 여섯이 그랬다.
규칙: 식품 이름을 정해 두지 않는다. 상품명에서 '이름 + 요리 말'('매생이굴국')을 지우고 나서, 그 재료를 부르는 말이나 손질 표기가
남지 않으면 요리로 본다. '생물 재첩 … 재첩국 재첩전'처럼 쓰임을 적은 재료는 이름이 남아 재료로 둔다.
상품을 빼지 않는다. 까닭만 돌려주고 explain.choose 가 재료 뒤에 둔다.
"""

from __future__ import annotations

import re

# 뒤에 붙어 다른 음식이 되는 말. 긴 것부터 본다. '구이'는 구울 재료에도 적어 넣지 않는다
_DISHES = sorted(
    (
        "국|탕|죽|찌개|전골|전|찜|밥|떡|빵|곰탕|해장국|떡국|미역국|된장국|국밥|국수|칼국수|수제비|냉면|떡볶이|"
        "볶음|볶음탕|볶음밥|덮밥|비빔밥|주먹밥|김밥|무침|조림|장조림|튀김|부침|부침개|파전|장아찌|샐러드|파스타|그라탕|카레|만두|스프|수프|"
        "까스|돈까스|핫도그|케이크|과자|스낵|칩|쿠키|젤리|부각|튀각|인절미|소스|분말|가루|환|즙|라떼|음료"
    ).split("|"),
    key=len,
    reverse=True,
)
_D = "|".join(_DISHES)
# '찜용'·'탕/찜용'·'국거리'·'볶음 재료'는 쓰임이다
_USE = rf"(?!(?:\s*[/·,+]?\s*(?:{_D}))*\s*(?:반찬\s*)?(?:용|겸용|전용|거리|감(?![가-힣])|재료))"
# 요리 말과 끝 글자가 같은 다른 낱말
_NOT_DISH = r"(?<!전국)(?<!중국)(?<!한국)(?<!미국)(?<!태국)(?<!영국)(?<!외국)(?<!이전)(?<!오전)(?<!완전)(?<!안전)(?<!대전)(?<!직전)(?<!설탕)(?<!사탕)"
# 통째로·손질해 파는 표기 — 요리에 적는 말(냉동·국산)은 넣지 않는다
_RAW_SAID = re.compile(
    r"손질|절단|토막|자숙|생물|원물|급냉|급랭|반건조|건조|말린|세척|데친|(?<![가-힣])재료(?!로|를|만)"
)
_SEASONED = re.compile(r"양념|완조리|즉석|데우|데워|바로\s*먹는")
# 식품 이름이 아니라 쓰임·때·모양을 말한 낱말 — '간식 떡'의 떡은 찾는 것이 맞다
_BROAD = re.compile(
    r"(?:고기|생선|나물|야채|채소|과일|아침|점심|저녁|제철|인기|추천|것|거|용)|"
    r".*(?:간식|반찬|안주|디저트|음식|식품|먹거리|요리|메뉴|야식|간편식|밀키트|키트|선물|세트|음료|재료|해산물|수산물|"
    r"식사|대용|도시락|이유식|건강식|다이어트|비건|유기농|무농약|국물|육수|양념|소스|국산|국내산|수입산|냉동|냉장|즉석|상품|제품|특산물)"
)
_WANTS_MADE = re.compile(
    r"밀\s*키트|즉석|간편식|완제품|완조리|조리된|요리된|데워|데우|바로\s*먹|안주|간식|반찬|디저트|도시락|이유식|선물"
)


def _names(food: str) -> str:
    from app.services.commerce import main_food

    return rf"(?<![가-힣]){re.escape(food)}" if len(food) == 1 else rf"(?:{main_food.same(food)})"


def reader(food: str | None, said: str):
    """상품명 → 요리로 보는 까닭(없으면 None)을 돌려주는 함수. 재료 이름 하나를 찾는 말이 아니면 None."""
    if not food or not re.fullmatch(r"[가-힣]+", food) or _BROAD.fullmatch(food) or _WANTS_MADE.search(said):
        return None
    if food not in _DISHES and any(
        food.endswith(d) for d in _DISHES
    ):  # '감자탕'·'초코쿠키' — 이미 요리나 만든 것의 이름이다
        return None
    name = _names(food)
    # '쑥콩떡 콩떡'의 떡처럼 찾는 이름과 끝이 같은 말은 같은 종류다
    dishes = "|".join(d for d in _DISHES if not d.endswith(food) and not food.endswith(d))
    gap = r"(?:\s?[가-힣]{1,3}?)?" if len(food) > 1 else ""
    made = re.compile(rf"{name}{gap}\s?(?:{dishes}){_NOT_DISH}(?![가-힣]){_USE}")
    if made.search(said):  # '코다리 조림' — 손님이 요리를 말했다
        return None
    left = re.compile(rf"{name}(?:살|채|포)?(?![가-힣])")

    def look(title: str) -> str | None:
        flat = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", title)
        if not (m := made.search(flat)):
            return None
        rest = made.sub(" ", flat)
        if left.search(rest) or (_RAW_SAID.search(rest) and not _SEASONED.search(rest)):
            return None
        return f"상품명에 '{m.group(0).strip()}' 표기가 있어요. {food}{_ro(food)} 만든 상품으로 보여요"

    return look


def _ro(word: str) -> str:
    return "으로" if (ord(word[-1]) - 0xAC00) % 28 not in (0, 8) else "로"
