"""보여 준 상품에 바로 이어지는 짧은 말 — 식감 바람 · 하나만 고르기 · 고른 이유 · 덜 추천한 쪽 (2026-12-22 측정 140차례).

측정에서 닭가슴살을 보다 '퍽퍽하지 않은 쪽이 좋아'·'가격 대비 나은 걸로 하나만 정해줘'·'왜 그걸로 골랐는지'에 세 번 모두
못 알아들었다고 했고, '덜 추천한 쪽이 … 그걸로 살래'는 '그래'를 상품으로 찾았다.

- 새로 찾지 않는다. 보여 준 후보의 상품명·값·중량만 본다
- 식감은 상품명 표기로만 가른다. 표기가 없으면 모른다고 한다
- 고른 상품과 남은 쪽을 state['picked'] 에 두어 이유와 '덜 추천한 쪽'에 답한다 (보던 목록이 바뀌면 쓰지 않는다)
- 병 디자인·브랜드 느낌은 손님의 판단이다. 맞장구치거나 다투지 않고 확인된 차이만 말한다
"""

from __future__ import annotations

import re

from app.services.chat import item_talk

# (이름, 싫다·바란다는 말, 상품명에서 찾을 표기)
_WISH = (
    (
        "퍽퍽하지 않은 쪽",
        re.compile(r"(?:퍽퍽|뻑뻑)\S*\s*(?:않|안|거\s*말|싫|덜)|(?:안|덜)\s*(?:퍽퍽|뻑뻑)|촉촉한"),
        re.compile(r"촉촉|수비드|부드러|소프트"),
    ),
    (
        "질기지 않은 쪽",
        re.compile(r"질기지\s*않|(?:안|덜)\s*질긴|부드러운|연한\s*(?:거|것|걸|쪽)"),
        re.compile(r"부드러|연한|연육|소프트|촉촉"),
    ),
    ("바삭한 쪽", re.compile(r"바삭한|눅눅하지\s*않|안\s*눅눅"), re.compile(r"바삭|크리스피|크런치")),
    ("비리지 않은 쪽", re.compile(r"비리지\s*않|(?:안|덜)\s*비린"), re.compile(r"비린내\s*(?:없|제거|적)|무취")),
    ("짜지 않은 쪽", re.compile(r"짜지\s*않|(?:안|덜)\s*짠"), re.compile(r"저염|덜\s*짠|나트륨\s*(?:줄|낮|저)|싱거")),
)
_SIDE = re.compile(r"쪽|걸로|거로|것으로|(?:거|것|게)\s*(?:좋|나|낫)|좋아|좋겠|원해|위주")
_ONE = re.compile(
    r"(?:하나|한\s*개|1개)\s*만\s*(?:딱\s*)?(?:골라|고르|정해|뽑|추천|추려)|딱\s*하나|(?:하나|한\s*개)\S{0,2}\s*(?:고르면|고른다면|꼽)"
)
_VALUE = re.compile(r"가격\s*대비|값\s*대비|가성비|(?:용량|양|중량)\s*대비|단가")
_WHY = re.compile(
    r"왜\s*(?:그|이|저)?(?:걸로|거로|것으로|쪽으로|걸|거|것|상품|제품)?\S{0,2}\s*(?:골랐|고른|추천|정했|뽑)|고른\s*이유"
)
_LESS_WHY = re.compile(
    r"왜\s*(?:다른|나머지)\s*(?:하나|쪽|거|것|건)?\S{0,2}\s*(?:덜|안|추천)|다른\s*(?:하나|쪽)\S{0,2}\s*왜"
)
_LESS = re.compile(
    r"(?:덜|안)\s*추천(?:한|하신|해\s*준)\s*(?:쪽|거|걸|것|상품)|추천\s*안\s*(?:한|하신)\s*(?:쪽|거|것|상품)|(?:고르지\s*않은|안\s*고른|나머지|다른)\s*(?:쪽|하나|거|것)"
)
_TAKE = re.compile(r"살래|살게|할래|할게|고를래|고를게|바꿀|가자|정할|로\s*[.!]*$")
_SAVE = re.compile(
    r"(?P<n>첫|두|세|네|[1-9])\s*번\s*째\S{0,2}\s*.{0,14}(?:골라\s*(?:둬|두|놔)|담아|찜|저장)|(?P<n2>[1-9])\s*번\S{0,2}\s*.{0,14}(?:골라\s*(?:둬|두|놔)|담아|찜|저장)"
)
_RECHECK = re.compile(
    r"(?:기존|아까|앞|보던|이전)\S{0,2}\s*(?:\S+\s+)?(?:후보|상품|거|것|목록)\S{0,3}\s*(?:.{0,8}(?:가격|값)|다시)|다시\s*볼래"
)
_NEW = re.compile(r"새로\s*찾|(?:다른|새)\s*(?:상품|제품|거|걸)\S{0,2}\s*(?:찾|보여|추천)")
_ORD = {"첫": 1, "두": 2, "세": 3, "네": 4}


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def wish(text: str | None) -> tuple[str, re.Pattern] | None:
    t = _t(text)
    if item_talk._taste(t):  # 바삭한 것처럼 취향 기억이 아는 말은 그쪽이 받는다
        return None
    return next(((name, mark) for name, rx, mark in _WISH if rx.search(t) and _SIDE.search(t)), None)


def read(text: str | None, cards: list[dict], picked: dict | None, muted: bool = False) -> dict | None:
    """{'kind': recheck|save|less|why|one|wish, …} 또는 None. cards 는 보던 후보."""
    from app.services.chat import search_gate

    t = _t(text)
    if not cards or not 3 <= len(t) <= 90:
        return None
    if (
        _RECHECK.search(t)
        and re.search(r"가격|값", t)
        and re.search(r"추가하지|새\s*상품\S{0,2}\s*(?:말|안|빼)|만\s*확인", t)
    ):
        return {"kind": "recheck"}
    if muted or _NEW.search(t):
        return None
    if m := _SAVE.search(t):
        n = m["n"] or m["n2"]
        return {"kind": "save", "n": _ORD.get(n) or int(n)}
    if picked and picked.get("other") and _LESS.search(t) and _TAKE.search(t):
        return {"kind": "less"}
    one = _ONE.search(t)
    if picked and not one and (_WHY.search(t) or _LESS_WHY.search(t)) and not re.search(r"\d\s*번|번째|[①-⑩]", t):
        return {"kind": "why", "less": bool(_LESS_WHY.search(t))}
    if search_gate.new_food(t, None) or re.search(r"원(?![가-힣])|원대|음료|어울", t):
        return None  # 예산을 함께 말하면 예산으로 고르는 길이 받는다
    got = wish(t)
    if one and (got or _VALUE.search(t) or _LESS_WHY.search(t) or (picked or {}).get("wish")):
        return {
            "kind": "one",
            "value": bool(_VALUE.search(t)),
            "less": bool(_LESS_WHY.search(t)),
            **({"wish": got[0]} if got else {}),
        }
    if got and not re.search(r"\?|왜|차이", t):
        return {"kind": "wish", "wish": got[0]}
    return None


def mark_of(name: str | None) -> re.Pattern | None:
    return next((mark for n, _rx, mark in _WISH if n == name), None)


def _no(cards: list[dict], c: dict) -> str:
    from app.services.chat.ref_intent import circled

    return circled(int(c.get("rank") or cards.index(c) + 1))


def wish_md(cards: list[dict], name: str) -> tuple[str, list[dict]]:
    """상품명에 그 식감 표기가 있는 후보를 가른다."""
    mark = mark_of(name)
    hit = [c for c in cards if mark.search(c.get("title") or "")]
    if not hit:
        return (
            f"보던 후보의 상품명에는 **{name}**이라고 볼 표기가 없어요. 실제 식감은 제가 확인할 수 없어서 골라 드리지 않을게요. "
            "판매처의 상품 설명과 후기에서 확인해 주세요.",
            [],
        )
    rows = "\n".join(f"- **{_no(cards, c)}** {c['title']} — '{mark.search(c['title'])[0]}' 표기" for c in hit)
    md = f"보던 후보 가운데 상품명 표기로 **{name}**에 가까운 것은 **{len(hit)}개**예요. 새로 찾지 않았어요.\n{rows}"
    return md + "\n\n상품명에 적힌 말이라 실제로 그런지는 후기에서 확인해 주세요.", hit


def _worth(c: dict) -> tuple:
    u = item_talk.unit(c)
    return (0, u[0]) if u else (1, c.get("price") or 0)


def _price(c: dict) -> str:
    u = item_talk.unit(c)
    return f"상품가 {c['price']:,}원" + (f", {u[1]}당 {u[0]:,}원" if u else "")


def one(cards: list[dict], got: dict, was: dict | None, cap: int | None = None) -> tuple[str, dict | None, dict | None]:
    """(답, 고른 카드, state['picked']) — 앞에서 말한 식감을 지키고, 단위 값(모르면 상품가)이 낮은 것."""
    name = got.get("wish") or (was or {}).get("wish")
    mark = mark_of(name)
    pool = [c for c in cards if c.get("price")]
    if cap and (fit := [c for c in pool if c["price"] <= cap]):  # 말한 예산을 넘는 것은 단위 값이 낮아도 고르지 않는다
        cards = pool = fit
    if mark:
        pool = [c for c in pool if mark.search(c.get("title") or "")]
    if not pool:
        return (
            (
                f"**{name}** 표기가 있는 후보가 없어서 억지로 고르지 않을게요."
                if name
                else "값이 확인된 후보가 없어서 고르지 못했어요."
            ),
            None,
            None,
        )
    known = [c for c in pool if item_talk.unit(c)]
    units = {item_talk.unit(c)[1] for c in known}
    # 단위 값을 모두 알 때, 또는 둘 이상 알 때 그것끼리 견준다. 양을 모르는 것과 상품가로 견주면 100g 한 봉이 '낫다'가 된다
    unsized = 0
    if len(known) >= 2 and len(units) == 1:
        unsized, pool = len(pool) - len(known), known
    same = len(known) == len(pool) and len(units) == 1
    pool.sort(key=_worth if same else lambda c: c["price"])
    best = pool[0]
    rest = pool[1:] or [c for c in cards if c is not best and c.get("price")]
    other = rest[0] if rest else None
    base = f"{units.copy().pop()}당 가격" if same else "상품가"
    why = []
    if name:
        why.append(f"상품명에 **'{mark.search(best['title'])[0]}'** 표기가 있어 말씀하신 **{name}**에 가까워요")
    if len(pool) > 1:
        why.append(f"견준 {len(pool)}개 가운데 **{base}{'이' if same else '가'} 가장 낮아요** ({_price(best)})")
    else:
        why.append(f"그 조건에 맞는 후보가 이것 하나예요 ({_price(best)})")
    if unsized:
        why.append(f"나머지 {unsized}개는 상품명에 양이 적혀 있지 않아 견주지 못했어요")
    less = None
    if other:
        if mark and not mark.search(other.get("title") or ""):
            less = f"상품명에 **{name}** 표기가 없어요 ({_price(other)})"
        elif same:
            a, b = item_talk.unit(best)[0], item_talk.unit(other)[0]
            less = (
                f"{units.copy().pop()}당 값이 {b - a:,}원 높아요 ({_price(other)})"
                if b > a
                else f"값은 같고 다른 차이는 확인되지 않아요 ({_price(other)})"
            )
        else:
            gap = other["price"] - best["price"]
            less = (
                f"상품가가 {gap:,}원 높아요 ({_price(other)})"
                if gap > 0
                else f"말씀하신 조건의 표기가 확인되지 않아요 ({_price(other)})"
            )
    md = f"하나만 고르면 **{_no(cards, best)} {best['title']}**예요.\n\n**고른 이유**\n" + "\n".join(
        f"- {w}" for w in why
    )
    if other and (got.get("less") or len(pool) == 2):
        md += f"\n\n**덜 추천한 쪽** {_no(cards, other)} {other['title']}\n- {less}"
    md += "\n\n맛이나 후기까지 더 낫다는 뜻은 아니에요. 배송비와 도착일은 판매처에서 확인해 주세요."
    memo = {
        "title": best["title"],
        "key": best.get("key"),
        "why": why,
        **({"wish": name} if name else {}),
        **({"other": {"title": other["title"], "key": other.get("key"), "less": less}} if other else {}),
    }
    return md, best, memo


def why_md(p: dict, less: bool) -> str:
    o = p.get("other") or {}
    if less and o:
        return f"**{o['title']}** 상품을 덜 추천한 이유예요.\n- {o['less']}\n\n품질이 나쁘다는 뜻은 아니에요."
    if not p.get("why"):
        return f"**{p['title']}** 상품은 후보의 첫 상품이라 골랐어요. 그 밖의 이유는 확인된 것이 없어요."
    return f"**{p['title']}** 상품을 고른 이유는 이래요.\n" + "\n".join(f"- {w}" for w in p["why"])


def less_md(p: dict, text: str) -> str:
    o = p["other"]
    md = f"네, **{o['title']}** 상품으로 정하셔도 괜찮아요. "
    if re.search(r"디자인|브랜드|포장|병|예쁘|선물", text or ""):
        md += "병 모양이나 브랜드가 선물에 어울리는지는 직접 보신 느낌이 맞아요. 저는 값과 표기만 견줬어요. "
    return (
        md
        + f"제가 덜 추천한 이유는 이것이에요.\n- {o['less']}\n\n아직 산 것은 아니에요. 아래 판매처에서 옵션, 배송비와 최종 금액을 확인하고 사시면 돼요."
    )


def save_md(cards: list[dict], n: int) -> str:
    if n > len(cards):
        return f"지금 보여 드린 상품은 **{len(cards)}개**예요. 몇 번째 상품인지 다시 알려 주세요."
    c = cards[n - 1]
    return (
        f"**{_no(cards, c)} {c['title']}** 말씀이시죠? 대화로 골라 두는 기능은 아직 없어요. "
        "상품 카드의 **♡**를 누르시면 관심 상품에 담겨요. **주문은 하지 않았어요.**"
    )


def recheck_md(cards: list[dict]) -> str:
    rows = "\n".join(f"- **{_no(cards, c)}** {c['title']} — 상품가 {c['price']:,}원" for c in cards if c.get("price"))
    return (
        f"새 상품은 넣지 않고 **아까 보신 후보**만 다시 적었어요.\n{rows}\n\n"
        "이 값은 **아까 찾았을 때의 값**이에요. 지금 값으로 새로 확인한 것은 아니니 판매처에서 확인해 주세요."
    )
