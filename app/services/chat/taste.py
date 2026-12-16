"""품종 답의 입맛 선호 (2026-12-09 GPT 검토 '맛있는 사과'를 물었는데 단가만 견줬다 — 단맛·산미·식감 선호와 추천 이유를 잇는다).

- 손님이 입맛을 말하면(처음 문장이든 이어지는 말이든) 품종 설명(일반 정보)에서 그 입맛에 맞는 품종을 먼저 보여 준다.
- 입맛을 말하지 않고 '맛있는·입맛에 맞는'을 물으면 한 번 묻는다(칩).
- 근거는 품종 설명(일반 정보)뿐 — 상품마다 다를 수 있다고 밝힌다. 당도 숫자를 상품의 보장값으로 쓰지 않는다.
"""

from __future__ import annotations

import re

# key: (보여 줄 말, 손님 말, 품종 설명에서 맞는 말)
PREFS = {
    "sweet": ("단맛", r"단\s*(?:거|것|맛|사과|게)|달(?:콤|달|고|은|기|았)|당도\s*높|안\s*신|덜\s*신", r"단맛|달콤|달다|당도|꿀"),
    "sour": ("새콤달콤", r"새콤|상큼|신\s*(?:거|맛|게)|산미|새큼", r"산미|새콤|상큼|신맛"),
    "crisp": ("아삭한 식감", r"아삭|단단|딱딱|씹는\s*맛", r"아삭|단단|치밀"),
    "soft": ("부드러운 식감", r"부드러|무른|연한|물렁", r"부드러|과즙|연한"),
}
ASK = re.compile(r"맛있|입맛|맛이\s*어떻|맛\s*차이|맛이\s*달라|뭐가\s*맛")
CHIPS = ["단맛 위주로", "새콤달콤한 거", "아삭한 식감", "부드러운 식감"]


def detect(text: str | None) -> list[str]:
    t = text or ""
    keys = [k for k, (_l, ask, _n) in PREFS.items() if re.search(ask, t)]
    if re.search(r"새콤\s*달콤|새콤", t) and not re.search(r"단\s*맛|당도", t):
        keys = [k for k in keys if k != "sweet"]     # '새콤달콤'은 단맛 위주가 아니라 산미와의 균형
    return keys


def short_answer(text: str | None) -> bool:
    """품종 답 바로 뒤의 짧은 입맛 말('단맛 위주로', '새콤한 거 좋아')인지."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    return bool(detect(t)) and len(t) <= 24 and not re.search(r"추천해|찾아|레시피|만들", t) or t in CHIPS


def order(varieties: list[dict], keys: list[str]) -> tuple[list[dict], list[str]]:
    """(맞는 품종 먼저 정렬한 목록, 맞는 품종 이름들). 맞는 품종이 없으면 순서 그대로."""
    rxs = [PREFS[k][2] for k in keys]

    def score(v):
        note = v.get("note") or ""
        return sum(1 for rx in rxs if re.search(rx, note))
    scored = [(score(v), i, v) for i, v in enumerate(varieties)]
    hits = [v["name"] for s, _i, v in scored if s]
    return [v for _s, _i, v in sorted(scored, key=lambda x: (-x[0], x[1]))], hits


def lead(keys: list[str], hits: list[str]) -> str:
    said = "·".join(PREFS[k][0] for k in keys)
    if not hits:
        return (f"말씀하신 **{said}**에 딱 맞는다고 적힌 품종은 이번 설명에 없어요 — 품종 설명을 보고 골라 주세요. "
                "상품마다 맛은 다를 수 있어요.")
    last = hits[-1][-1]
    obj = "을" if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else "를"
    return (f"말씀하신 **{said}** 기준으로 **{'·'.join(hits)}**{obj} 먼저 보여 드려요 — 품종 설명(일반 정보)에 그렇게 적힌 "
            "품종이라는 뜻이고, 같은 품종도 산지·수확 시기·보관에 따라 맛이 달라요. 상품의 당도 표기는 판매자 주장이에요.")


def ask_md() -> str:
    return ("**어떤 맛을 좋아하세요?** 단맛·새콤함·식감 중 고르시면 그 입맛에 맞는 품종을 먼저 보여 드릴게요. "
            "(아래 칸은 지금은 품종 설명 순서예요 — 가격은 품종 칸 안에서만 견줬어요.)")


_TITLE_WORDS = {"sweet": r"꿀사과|꿀당도|달콤|고당도|당도", "sour": r"새콤달콤|새콤|상큼", "crisp": r"아삭",
                "soft": r"부드러운|과즙\s*(?:가득|풍부)"}


def title_note(title: str | None, keys: list[str]) -> str | None:
    """상품명에 손님 입맛과 같은 판매자 표현이 있으면 한 줄 (순서는 바꾸지 않는다 — 판매자 주장일 뿐)."""
    for k in keys:
        if (m := re.search(_TITLE_WORDS.get(k, r"$^"), title or "")):
            return f"상품명에 '{m.group(0)}' 표현이 있어요 — 말씀하신 입맛과 같은 말이지만 판매자 표기라 맛을 확인한 건 아니에요"
    return None
