"""레시피 카드의 재료를 장보기 체크리스트로 — 파는 자리, 고를 때 볼 것, 쓰는 순서 (2027-01-01 사용자가 준 '홈브런치 장보기 체크리스트' 화면 참고).

여러 요리의 장보기 목록(shop_list.py)과 같은 자리 이름을 쓴다. 재료마다 붙이는 것:
  aisle  파는 자리. 사지 않는 물은 None — 화면이 목록 맨 아래에 따로 둔다.
  pantry 집에 있을 만한 양념인지. 체크하지 않았다고 살 것으로 세지 않는다.
  pick   고를 때 볼 것 한 줄 (data/shop_list_dishes.yaml 의 pick). 표에 없으면 비운다 — 지어내지 않는다.
  used   이 레시피에서 재료가 나오는 순서 번호.
"""

from __future__ import annotations

import re
from fractions import Fraction

from app.services.chat import shop_list

_WATER = re.compile(r"^(?:찬|뜨거운|따뜻한|미지근한|끓는|끓인|반죽용|얼음)?(?:물|얼음)$")
_NOTE = re.compile(r"\([^)]*\)")
_JOSA = r"(?=(?:을|를|은|는|이|가|과|와|도|만|의|에)?(?:[\s,.·]|$))"


_AMOUNT = re.compile(r"(?:약\s*)?(\d+/\d+|\d+(?:\.\d+)?)\s*(g|ml|큰술|작은술|통|포기|장)", re.I)
_LITTLE = {"g": 200, "ml": 200, "큰술": 5, "작은술": 15, "통": Fraction(1, 2), "포기": Fraction(1, 2), "장": 8}


def _little(amount: str) -> bool:
    """조금만 쓰는가 — 양을 읽지 못하면 아니라고 본다."""
    m = _AMOUNT.fullmatch(amount.strip())
    return bool(m) and Fraction(m[1]) <= _LITTLE[m[2].lower()]


def pick(name: str, amount: str = "") -> str | None:
    flat = re.sub(r"\s+", "", name)
    for row in shop_list.table()["pick"]:
        if flat in [re.sub(r"\s+", "", n) for n in row["names"]]:
            return row["say"] if not row.get("little") or _little(amount) else None
    return None


def used(name: str, steps: list[str]) -> list[int]:
    """재료 이름이 나오는 순서 번호 — '다진 마늘'은 '마늘'로 적힌 순서도 센다. 한 글자 이름('무'·'파')은 낱말로 설 때만."""
    words = {name, shop_list.canon(name)}
    words |= {n.split()[-1] for n in words if len(n.split()[-1]) >= 2}
    out = []
    for no, text in enumerate(steps, 1):
        flat = re.sub(r"\s+", "", text)
        for w in words:
            core = re.sub(r"\s+", "", w)
            if core in flat if len(core) >= 2 else re.search(rf"(?<![가-힣]){re.escape(core)}{_JOSA}", text):
                out.append(no)
                break
    return out


def annotate(card: dict) -> None:
    """레시피 카드 재료에 aisle · pantry · pick · used 를 붙이고, 화면이 쓸 자리 순서를 aisles 로 준다."""
    steps = [str(s.get("text") or "") for s in card.get("steps") or []]
    order = [*shop_list.table()["sections"]]
    order.insert(len(order) - 1, shop_list.OTHER)
    seen = set()
    for ing in card.get("ingredients") or []:
        name = " ".join(_NOTE.sub(" ", ing.get("name") or "").split())
        if not name or _WATER.match(name.replace(" ", "")):
            ing.update(aisle=None, pantry=False, pick=None, used=[])
            continue
        aisle = shop_list.section(name)
        seen.add(aisle)
        ing.update(
            aisle=aisle,
            pantry=aisle == shop_list.PANTRY,
            pick=pick(name, ing.get("amount") or ""),
            used=used(name, steps),
        )
    card["aisles"] = [a for a in order if a in seen]
