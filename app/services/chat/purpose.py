"""2026-12-08 GPT 검토(단감 → '샐러드할 때 넣을 단감 추천해 주세요') — 용도를 덧붙인 이어지는 질문.

같은 상품 목록을 같은 순서(100g당 가격)로 다시 보여 줬다. 용도가 추천을 실제로 바꾸게 한다:
  용도별 고르는 기준(일반 정보) → 앞 후보에서 상품명으로 확인되는 것만 짚기(판매자 표기라고 밝힘)
  → 필요한 양(대용량뿐이면 소포장 제안·몇 번 쓸지 질문) → 앞 목록은 다시 붙이지 않고 칩으로.
상품명 표기만으로 용도 적합을 확정하지 않는다 ('아삭달콤'은 판매자 표현).
"""

from __future__ import annotations

import re

# 용도 → (고르는 기준 줄, 상품명에서 짚을 판매자 표기, 적은 양이면 되는 용도인가)
PURPOSES: dict[str, dict] = {
    "샐러드": {
        "rx": r"샐러드",
        "tips": ["생으로 썰어 넣으니 과육이 단단하고 무르지 않은 것이 좋아요",
                 "썰었을 때 모양이 살도록 너무 큰 것보다 중간 크기가 다루기 편해요",
                 "한두 번 만들 양이면 큰 상자보다 소포장이 남기지 않고 쓰기 좋아요"],
        "signals": r"아삭|단단|샐러드|생식|중과|소과|소포장|소량",
        "small": True,
    },
    "주스·즙": {
        "rx": r"주스|쥬스|즙|스무디|착즙|갈아\s*(?:먹|마시)",
        "tips": ["갈아서 쓰니 모양보다 잘 익고 상하지 않은 것이 중요해요",
                 "흠과·못난이 표기 상품도 맛에는 차이가 없을 수 있어 값을 아끼기 좋아요 (상태는 판매처에서 확인)"],
        "signals": r"흠과|못난이|가공용|주스용|즙용|파지",
        "small": False,
    },
    "잼·청": {
        "rx": r"잼|청\s*(?:담|만들)|(?<![가-힣])청(?:용|으로)|조림|콩포트",
        "tips": ["끓이거나 설탕에 재우니 모양보다 잘 익은 것이 좋아요",
                 "양이 많이 들어가 흠과·가공용 표기 상품도 고려해 볼 만해요 (상태는 판매처에서 확인)"],
        "signals": r"흠과|못난이|가공용|잼용|청용|파지",
        "small": False,
    },
    "이유식": {
        "rx": r"이유식|아기\s*(?:간식|먹)",
        "tips": ["아기가 먹을 거라 신선하고 상처 없는 것을 적은 양으로 자주 사는 편이 좋아요",
                 "처음 먹이는 식품은 소량으로 시작하고 반응을 살펴 주세요"],
        "signals": r"무농약|유기농|친환경|소포장|소량",
        "small": True,
    },
    "도시락": {
        "rx": r"도시락",
        "tips": ["잘라 담아도 갈변·물러짐이 덜한 단단한 것이 좋아요", "한 번에 쓰는 양이 적어 소포장이 편해요"],
        "signals": r"단단|아삭|소포장|소량|개별\s*포장",
        "small": True,
    },
}
# 레시피·만드는 법을 묻는 말은 레시피 경로가 맡는다 ('단감 샐러드 레시피')
_RECIPE = re.compile(r"레시피|만드는\s*(?:법|방법)|어떻게\s*만들|요리법|조리법")
# 이어지는 질문 표시 — 앞 목록을 가리키는 말
_REF = re.compile(r"(?:그|이|위|앞)\s*(?:중|중에서|중에|목록|상품)|여기서|이\s*중")
_USE_TAIL = r"\s*(?:용|에\s*(?:\S{1,4}\s*){0,2}?(?:넣|쓸|쓰|올|곁들)|할\s*때|하려|하는\s*데|할\s*거|만들|으로\s*(?:쓸|먹|만들)|로\s*(?:쓸|먹|만들)|해\s*먹)"
SMALL_G = 5000      # 앞 후보의 확인된 중량이 모두 이 이상이면 '적은 양 용도'에 많을 수 있다고 알린다


def detect(text: str, shown_food: str | None) -> dict | None:
    """'샐러드할때 넣을 단감 추천해 주세요' + 앞 목록이 단감 → {'purpose', 'tips', 'signals', 'small'}.
    앞 목록의 식품을 다시 말했거나 앞 목록을 가리킬 때만 (다른 식품이면 평소 검색)."""
    t = text or ""
    if not shown_food or _RECIPE.search(t):
        return None
    flat, food = re.sub(r"\s+", "", t), re.sub(r"\s+", "", shown_food)
    # 2026-12-10: 앞 검색이 '냉동블루베리'면 '블루베리'라고 말해도 같은 식품 (형태 꾸밈말을 뗀 이름으로도 맞춘다)
    core = re.sub(r"^(?:냉동|생물|생|국산|수입|유기농|무농약)", "", food) or food
    if core != food and core in flat:
        flat = flat.replace(core, food, 1)
    # 2026-12-08 예시 점검: '샐러드에 몇 번만 쓸 거야.' — 식품 이름 없이 용도만 말한 짧은 이어지는 말도 (새로 찾는 말이 없을 때)
    bare = len(t) <= 25 and not re.search(r"추천|찾아|보여|골라", t)
    if food not in flat and not _REF.search(t) and not bare:
        return None
    for name, p in PURPOSES.items():
        # '단감 주스 추천'(완제품 상품)과 '주스용 단감'(용도)을 가른다 — 용도 말 뒤에 쓰임을 말하는 말이 올 때만
        if re.search(f"(?:{p['rx']}){_USE_TAIL}", t):
            few = bool(re.search(r"몇\s*번(?:만)?|한두\s*번|조금(?:만)?|소량|적게|한\s*번만", t))
            got = {"purpose": name, "few": few, **{k: v for k, v in p.items() if k != "rx"}}
            return dict(got, tips=tips_for(name, shown_food, got["tips"]))
    return None


# 2026-12-10 GPT 검토(냉동블루베리 샐러드): 다른 과일용 문구('생으로 썰어'·'중간 크기')를 작은 과일·냉동에 쓰지 않는다
_SMALL_FRUIT = re.compile(r"블루베리|라즈베리|크랜베리|아로니아|체리|오디|포도|방울토마토|베리")


def tips_for(purpose: str, food: str | None, default: list[str]) -> list[str]:
    f = food or ""
    if purpose != "샐러드" or not (_SMALL_FRUIT.search(f) or "냉동" in f):
        return default
    out = []
    if "냉동" in f:
        out += ["냉동 제품은 포장의 섭취·해동·가열 안내를 먼저 확인해 주세요",
                "해동하면 물이 나와 샐러드에는 먹기 직전에 넣는 편이 좋아요"]
    if _SMALL_FRUIT.search(f):
        out += ["작은 과일이라 썰지 않고 통째로 넣는 경우가 많아요 — 알이 고르고 무르지 않은 것이 좋아요"]
    out += ["한두 번 만들 양이면 큰 봉지보다 소포장이 남기지 않고 쓰기 좋아요"]
    return out


def review(cards: list[dict], got: dict) -> dict:
    """앞 후보를 용도 쪽에서 다시 본다 — 상품명 표기만. {'marked': [(번호, 표기들)], 'all_big': bool, 'weights': [...]}"""
    marked = []
    for i, c in enumerate(cards, 1):
        words = list(dict.fromkeys(m.group(0) for m in re.finditer(got["signals"], c.get("title") or "")))
        if words:
            marked.append((c.get("rank") or i, words))
    weights = [c["weight_g"] for c in cards if c.get("weight_g")]
    return {"marked": marked, "weights": weights, "all_big": bool(weights) and min(weights) >= SMALL_G}


def _eul(word: str) -> str:
    """받침에 맞는 목적격 조사 ('단감을' · '사과를')."""
    ch = (word or " ")[-1]
    return "을" if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else "를"


def circ(n: int) -> str:
    return chr(0x2460 + n - 1) if 1 <= n <= 20 else f"{n}번"


def render(food: str, got: dict, seen: dict, first: bool = False) -> tuple[str, list[str]]:
    """(본문, 칩).  앞 목록은 다시 붙이지 않는다.  first: 2026-12-08 — 처음 질문부터 용도를 말한 경우(아래 상품 목록과 함께)."""
    purpose = got["purpose"]
    cards = seen.get("cards") or []
    r = review(cards, got)
    head = (f"**{purpose}용 {food}**{_eul(food)} 찾으셨어요. 상품명만으로는 {purpose}에 맞는지 확인할 수 없어, 아래 후보는 "
            "단가(같은 양 기준 가격)로 고르고 용도에 관련된 표기만 짚었어요." if first else
            f"**{purpose}용 {food}**{_eul(food)} 찾으시는군요. 앞선 목록은 단가(같은 양 기준 가격)로 고른 것이라, "
            f"{purpose}에 맞는지까지 확인한 추천은 아니었어요.")
    lines = [head,
             f"**{purpose}용으로 고를 때 볼 점** (일반 정보)\n" + "\n".join(f"- {t}" for t in got["tips"])]
    if r["marked"]:
        shown = " · ".join(f"{circ(n)} '{'·'.join(w)}'" for n, w in r["marked"][:4])
        lines.append(f"**{'후보' if first else '앞 후보'}에서 상품명으로 볼 수 있는 것** {shown} — 판매자 표기라 실제 식감·상태는 확인하지 못했어요. "
                     "그래서 이 표기만으로 더 맞는 상품이라고 정하지는 않았어요.")
    else:
        lines.append(f"**{'후보' if first else '앞 후보'} {len(cards)}개**의 상품명에는 {purpose}용으로 판단할 표기가 없어요 — 용도 적합성은 확인하지 못했어요.")
    chips: list[str] = []
    if got.get("few") and r["all_big"]:
        lines.append(f"몇 번만 쓰신다면 앞 후보({min(r['weights']) / 1000:g}kg 이상)는 많아요 — 대용량 단가보다 필요한 만큼 사는 쪽이 "
                     "나아요. 소포장 후보부터 찾아 드릴게요.")
        chips += [f"{food} 소포장 추천해줘", f"{food} 2kg 추천해줘"]
    elif got.get("small") and r["all_big"]:
        big = max(r["weights"])
        lines.append(f"앞 후보 중 중량이 확인된 상품은 모두 {min(r['weights']) / 1000:g}kg 이상"
                     + (f"(가장 큰 것 {big / 1000:g}kg)" if big != min(r["weights"]) else "")
                     + f"이에요. {purpose}에 몇 번(몇 인분) 쓰실 양이면 많을 수 있어요 — 필요한 양을 말씀해 주시면 "
                       f"(예: '{food} 2kg') 그 양으로 다시 찾아 드릴게요.")
        chips += [f"{food} 2kg 추천해줘", f"{food} 소포장 추천해줘"]
    chips.append(f"{food} 상품 다시 보기")
    return "\n\n".join(lines), chips
