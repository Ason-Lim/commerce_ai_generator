"""고른 메뉴의 상품을 말한 조건으로 거르고 견준다 (2026-12-22, menu_talk.py 의 상품 쪽).

- 상품명에 적힌 것만 본다: 냉장·양념·인분·중량. 적혀 있지 않으면 '확인 필요'라고 쓴다.
- 배송비를 모르면 0원으로 보지 않고, 예산 안이라고 확정하지 않는다.
- 조건에 맞는 것이 없으면 조건을 넓히지 않고 없다고 말한다. 값은 필요한 팩 수를 곱해 견준다.
"""

from __future__ import annotations

import math
import re

from app.services.chat import kit_compare, menu_talk

_SEASONED = re.compile(r"양념|시즈닝|마리네이드|불고기|간장|갈릭\s*버터|찹\s*스테이크|밀키트")
_COOKED = re.compile(r"익힌|훈제|수비드|전자레인지|즉석|데워|데우|완조리|바로\s*먹")
_BIG = re.compile(r"업소용|대용량|벌크|식자재")
_SAUCE = re.compile(r"소스(?!\s*(?:포함|증정|세트))")
_KIT = re.compile(r"밀키트|쿠킹\s*박스|키트")
_SEA = re.compile(r"새우|해물|해산물|오징어|조개|홍합|바지락|낙지|문어|게살|크랩|랍스터|봉골레|쉬림프")


def queries(m: dict, kit: bool) -> list[str]:
    o = menu_talk.opt(m["pick"])
    return list(dict.fromkeys([o["kit"], o["part"]] if kit else [o["part"]]))


def _fee(c: dict) -> int | None:
    return 0 if c.get("free_shipping") else c.get("shipping_fee")


def packs(c: dict, m: dict) -> int | None:
    """필요한 팩 수 — 목표 중량이나 인분 표기로. 모르면 None."""
    if m.get("weight"):
        return math.ceil(m["weight"] / c["weight_g"] - 0.05) or 1 if c.get("weight_g") else None
    s = kit_compare.servings(c.get("title") or "")
    if s and m.get("people"):
        return math.ceil(m["people"] / s)
    return None


def pay(c: dict, k: int | None) -> tuple[int, bool]:
    """(상품값 × 팩 + 아는 배송비, 배송비를 아는가)."""
    fee = _fee(c)
    return (c.get("price") or 0) * (k or 1) + (fee or 0), fee is not None


def keep(cards: list[dict], m: dict, cap: int | None) -> tuple[list[dict], dict]:
    """(남긴 것, 뺀 까닭별 개수)."""
    o, out, why = menu_talk.opt(m["pick"]), [], {}
    drop_words = [w for w in m.get("no_ingr") or [] if w not in ("새우", "해물", "해산물")]
    sea = "seafood" in (m.get("avoid") or []) or {"새우", "해물", "해산물"} & set(m.get("no_ingr") or [])
    for c in cards:
        t = c.get("title") or ""
        reason = None
        if not re.search(o["ok"], t) or re.search(o["no"], t) and not _KIT.search(t):
            reason = "다른 종류"
        elif not c.get("price"):
            reason = "가격 미확인"
        elif m.get("raw") and (_SEASONED.search(t) or _COOKED.search(t)):
            reason = "양념했거나 익힌 것"
        elif m.get("fresh") and "냉동" in t:
            reason = "냉동"
        elif m.get("no_big") and _BIG.search(t):
            reason = "업소용 대용량"
        elif sea and _SEA.search(t):
            reason = "해물 이름이 있는 것"
        elif "hot" in (m.get("avoid") or []) and re.search(r"매운|매콤|핫(?!도그|케이크)|불닭|마라|땡초|청양", t):
            reason = "매운 이름이 있는 것"
        elif any(w in t for w in drop_words):
            reason = "빼 달라고 하신 재료"
        elif cap and pay(c, packs(c, m))[0] > cap:
            reason = "필요한 양을 사면 예산을 넘는 것"
        if reason:
            why[reason] = why.get(reason, 0) + 1
        else:
            out.append(c)
    return out, why


def order(cards: list[dict], m: dict, kit: bool) -> list[dict]:
    """구성이 맞는 것 · 양을 아는 것 · 낼 돈이 적은 것 순."""
    o = menu_talk.opt(m["pick"])

    def key(c: dict):
        t = c.get("title") or ""
        k = packs(c, m)
        need = bool(m.get("weight") or m.get("people"))
        return (kit and not _KIT.search(t), bool(_SAUCE.search(t)) and not kit, not re.search(o["say"], t) and kit,
                not kit and m["pick"] == "스테이크" and bool(_SEASONED.search(t) or _COOKED.search(t)),
                bool(m.get("fresh")) and "냉장" not in t, need and k is None, pay(c, k)[0])  # fmt: skip

    return sorted(cards, key=key)


def line(i: int, c: dict, m: dict, cap: int | None, ship: bool) -> str:
    from app.services.chat import list_talk

    t, k = c.get("title") or "", packs(c, m)
    s = kit_compare.servings(t)
    bits = []
    if m.get("weight"):
        bits.append(f"{int(c['weight_g']):,}g × {k}팩" if k else "중량 표기 없음 → 몇 팩인지 확인 필요")
    elif s:
        bits.append(f"{menu_talk.size(t, s)} 표기" + (f" × {k}팩" if k else ""))
    elif m.get("people"):
        bits.append(f"{m['people']}명 양인지 확인 필요")
    total, known = pay(c, k)
    bits.append(f"상품값 {(c.get('price') or 0) * (k or 1):,}원")
    fee = _fee(c)
    bits.append(f"배송비 {fee:,}원 더해 **{total:,}원**" if fee else "무료배송 표시" if known else "배송비 미확인")
    if cap and not (known or not ship):
        bits.append("예산 안인지 확정 못 함")
    if m.get("fresh") and "냉장" not in t:
        bits.append("냉장인지 확인 필요")
    return f"- **{list_talk.mark(i)}** {t[:34]}: " + " · ".join(bits)


def md(cards: list[dict], m: dict, why: dict, cap: int | None, ship: bool, kit: bool, want: int | None) -> str:
    pick = m["pick"]
    out = (
        f"고르신 메뉴 **{pick}** 상품으로 찾았어요."
        if not m.get("auto")
        else f"조건에 맞춰 고른 **{pick}** 상품으로 찾았어요."
    )
    if cap:
        out += f" 예산은 **{'배송비까지 ' if ship else ''}{cap:,}원 이하**로 볼게요."
    if not cards:
        gone = ", ".join(f"{k} {v}개" for k, v in why.items())
        return out + "\n\n**조건을 모두 지키는 상품을 찾지 못했어요.** 조건을 제 마음대로 넓히지 않았어요." + (f" 뺀 것: {gone}." if gone else "") + " 어떤 조건을 바꿀지 말씀해 주세요."  # fmt: skip
    out += "\n\n" + "\n".join(line(i, c, m, cap, ship) for i, c in enumerate(cards))
    notes = []
    if want and len(cards) < want:
        notes.append(f"{want}개를 원하셨지만 조건을 지키는 것이 {len(cards)}개뿐이라 억지로 채우지 않았어요")
    if kit and not any(_KIT.search(c.get("title") or "") for c in cards):
        notes.append("재료가 함께 든 구성은 상품명에서 확인하지 못했어요. 소스나 채소는 따로 준비해야 할 수 있어요")
    elif kit:
        notes.append("밀키트라도 무엇이 들어 있는지는 상품마다 달라요. 구성품을 판매처에서 확인해 주세요")
    if m.get("one_pan"):
        notes.append("팬 하나로 되는지는 상품의 조리법에서 확인해 주세요")
    if m.get("weight") and m.get("people"):
        notes.append(f"총 {m['weight']:,}g이 {m['people']}명에게 넉넉한지는 드시는 양에 따라 달라 확정하지 않았어요")
    if any(k is not None and k > 1 for k in (packs(c, m) for c in cards)):
        notes.append("여러 팩을 살 때 배송비가 한 번만 붙는지는 판매처에서 확인해 주세요")
    if m.get("no_big"):
        notes.append("업소용 대용량은 뺐어요")
    return out + ("\n\n" + "\n".join(f"- {n}." for n in notes) if notes else "")


def side_query(m: dict) -> str | None:
    """전체 장보기 예산을 말했고 곁들임이 있으면 함께 볼 것 하나 — 불 없이 내는 샐러드류."""
    if not (m.get("sides") and m.get("money")):
        return None
    return "샐러드 채소" if "샐러드" in " ".join(menu_talk.opt(m["pick"])["cold"]) else None


def basket_md(main: dict, side: dict | None, m: dict, cap: int | None) -> str:
    """고기와 곁들임을 함께 산 값."""
    if not side:
        return "위 값은 **고기만의 값**이에요. 곁들임까지 더해야 전체 장보기 값이 돼요. 곁들임 상품은 이번에 확인하지 못했어요."
    a, ka = pay(main, packs(main, m))
    b, kb = pay(side, 1)
    out = f"**전체 장보기로 보면** ① {a:,}원 + {(side.get('title') or '')[:22]} {b:,}원 = **{a + b:,}원**"
    out += "이에요." if ka and kb else "에 모르는 배송비가 더 붙어요."
    if cap:
        out += (
            " 예산을 넘어요."
            if a + b > cap
            else " 배송비를 알기 전에는 예산 안이라고 확정하지 않을게요."
            if not (ka and kb)
            else " 예산 안이에요."
        )
    left = (m.get("sides") or 1) - 1
    return out + (f" 나머지 곁들임 {left}가지는 아직 넣지 않은 값이에요." if left > 0 else "")


def packs_md(cards: list[dict], m: dict) -> str:
    """작은 팩 여러 개와 큰 팩 하나 — 낼 돈으로."""
    known = [c for c in cards if c.get("weight_g") and c.get("price")]
    if not known:
        return "보여 드린 상품에 중량 표기가 없어서 두 팩과 큰 한 팩을 비교하지 못했어요. 중량이 적힌 상품으로 다시 찾아볼까요?"
    goal = m.get("weight") or max(c["weight_g"] for c in known)
    small = [c for c in known if c["weight_g"] < goal * 0.95]
    big = [c for c in known if c["weight_g"] >= goal * 0.95]

    def row(name: str, c: dict) -> str:
        k = math.ceil(goal / c["weight_g"] - 0.05) or 1
        total, ok = pay(c, k)
        fee = _fee(c)
        s = f"- **{name}**: {(c.get('title') or '')[:30]} · {int(c['weight_g']):,}g × {k}팩 = {int(c['weight_g'] * k):,}g · 상품값 {c['price'] * k:,}원"
        return s + (
            f" + 배송비 {fee:,}원 = **{total:,}원**"
            if fee
            else f" = **{total:,}원** (무료배송 표시)"
            if ok
            else " (배송비 미확인이라 낼 돈은 미정)"
        )

    def cheap(cs):
        return min(cs, key=lambda c: pay(c, math.ceil(goal / c["weight_g"] - 0.05) or 1)[0])

    rows = [row("작은 팩 여러 개", cheap(small)) if small else "- **작은 팩 여러 개**: 보여 드린 상품에는 없어요",
            row("큰 한 팩", cheap(big)) if big else "- **큰 한 팩**: 보여 드린 상품에는 없어요"]  # fmt: skip
    md_ = f"팩 하나 값이 아니라 **고기 {int(goal):,}g쯤을 살 때 낼 돈**으로 비교했어요.\n" + "\n".join(rows)
    md_ += "\n\n배송비를 모르는 쪽은 0원으로 치지 않았어요. 두 팩을 사도 배송비가 한 번만 붙는지는 판매처에서 확인해 주세요."
    return md_ + (
        " 어느 쪽이 싼지는 배송비를 확인한 뒤에 정할 수 있어요."
        if small and big and any(_fee(c) is None for c in (cheap(small), cheap(big)))
        else ""
    )


def check_md(cards: list[dict], m: dict) -> str:
    """보던 상품마다 확인하지 못한 것."""
    from app.services.chat import list_talk

    rows = []
    for i, c in enumerate(cards[:5]):
        t = c.get("title") or ""
        s, bits = kit_compare.servings(t), []
        if s and m.get("people"):
            k = math.ceil(m["people"] / s)
            bits.append(f"{s}인분 표기, {m['people']}명이면 {k}팩" if k > 1 else f"{s}인분 표기 있음")
        else:
            bits.append(f"{m['people']}명 양인지 **확인 못 함**" if m.get("people") else "인분 **확인 못 함**")
        if _fee(c) is None:
            bits.append("배송비 **확인 못 함**")
        bits.append("알레르기 성분 **확인 못 함**")
        rows.append(f"- **{list_talk.mark(i)}** {t[:30]}: " + " · ".join(bits))
    return (
        "보여 드린 상품에서 아직 확인하지 못한 것이에요.\n" + "\n".join(rows)
        + "\n\n상품명에 그 재료 이름이 없다고 안전한 것은 아니에요. 원재료, 알레르기 표시, 같은 시설에서 만드는지는 **판매처 상세나 포장 표시**로 꼭 확인해 주세요."
    )  # fmt: skip


def less_item_md(cards: list[dict], m: dict, cap: int | None, take: bool) -> tuple[str, str | None]:
    """먼저 권한 것과 다른 하나의 차이. 그래도 사겠다면 그 상품으로 적어 둔다."""
    a, b = cards[0], cards[1]
    ta, tb = a.get("title") or "", b.get("title") or ""
    why = []
    pa, pb = pay(a, packs(a, m)), pay(b, packs(b, m))
    if pb[0] > pa[0]:
        why.append(
            f"필요한 만큼 살 때 {pb[0] - pa[0]:,}원 더 들어요"
            + ("" if pa[1] and pb[1] else " (모르는 배송비는 빼고 본 값)")
        )
    if kit_compare.servings(ta) and not kit_compare.servings(tb):
        why.append("몇 인분인지 표기가 없어요")
    if _KIT.search(ta) and not _KIT.search(tb):
        why.append("재료가 함께 든 구성인지 표기가 없어요")
    if pa[1] and not pb[1]:
        why.append("배송비를 확인하지 못했어요")
    md_ = "두 번째를 덜 권한 까닭은 이래요.\n" + (
        "\n".join(f"- {w}." for w in why)
        if why
        else "- 상품명과 값으로는 큰 차이가 없어요. 낼 돈이 적은 순서로 놓았을 뿐이에요."
    )
    md_ += "\n\n맛은 상품명으로 알 수 없어서 비교하지 않았어요."
    if not take:
        return md_, None
    over = cap and pb[0] > cap
    md_ += f" 마음에 드시는 쪽이 좋아요. **{tb[:34]}**{menu_talk._ro(tb[:34])} 정해 둘게요. 아직 산 것은 아니에요."
    return md_ + (" 다만 예산을 넘어요." if over else ""), tb[:34]
