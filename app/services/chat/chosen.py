"""손님이 고른 상품을 대화에 적어 둔다 — 고름 · 승인 · 주문은 서로 다른 일이다 (2026-12-22 큐레이션·선물 측정 SELECT).

'두 번째를 골라둬'에 '골라 두는 기능은 아직 없어요', '그 선택 취소'에 '선택 기록이 없어요'라고 했다.

- 번호가 아니라 상품(key)을 적는다. 순서를 바꾸면 같은 상품의 새 번호를 말한다.
- state['chosen'] = {'key','title','price','query'}. state['picked'](우리가 하나로 권한 것)과 다르다.
- 고른 것은 주문이 아니다. 취소해도 집에 있는 재료 기록은 건드리지 않는다.
검색·AI 호출 없음.
"""

from __future__ import annotations

import re

_ORD = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}
_TAKE = re.compile(
    r"(?:(?P<w>첫|두|세|네|다섯)\s*번\s*째|(?P<d>\d{1,2})\s*번(?:\s*째)?|(?P<c>[①-⑩]))(?P<gap>[^\d번①-⑩?]{0,16}?)"
    r"(?P<v>골라\s*(?:둬|두|놔|놓|줘)|담아|찜|저장|선택(?:할|해|하)|(?:으로|로)\s*(?:할게|할래|하자|할께|정할|정했|결정|갈게|고를|골랐)|정했|결정)"
)
_MINE = re.compile(r"(?:고른|골라\s*(?:둔|놓은)|선택한|정한)\s*(?:거|게|것|건|상품|제품)")
_ASK = re.compile(r"몇\s*번|뭐|무엇|뭔|어느|어떤|알려|보여|다시")
_NOT = re.compile(r"왜|이유|기준|말고|비교|차이")
_CANCEL = re.compile(
    r"(?:선택|고른\s*(?:거|것|건)|골라\s*(?:둔|놓은)\s*(?:거|것|건))\S{0,2}\s*(?:은|는|을|를|다|전부)?\s*(?:취소|해제|없던|빼|지워)"
)
_ORDERED = re.compile(r"(?:주문|결제|구매)\S{0,3}\s*(?:된|됐|되었|했|한\s*거|들어갔|완료|끝)\S*")
_SORT = re.compile(r"(?P<s>\S{0,6}\s*\S{0,4}\s*순(?:서)?(?:으로|대로))\s*(?:바꾸|바꿔|정렬|놓|보여|하고|한\s*다음)?")
AFTER = (
    "shopping",
    "list_",
    "product_",
    "item_",
    "mute_",
    "pair_pick",
    "follow_unclear",
    "guard_",
    "shop_group",
    "trend_snack",
    "chosen_",
    "challenge_",
)


def read(text: str | None, items: list[dict], chosen: dict | None, last: str = "") -> dict | None:
    """{'kind': take·which·cancel·ordered} — 고른 상품 이야기가 아니면 None. items 는 화면 순서의 상품."""
    t = " ".join((text or "").split())
    if not 3 <= len(t) <= 90:
        return None
    if _CANCEL.search(t) and chosen:
        return {"kind": "cancel"}
    if str(last).startswith(AFTER) and not re.search(r"왜", t):
        t = re.sub(r"^.*말고\s*", "", t)  # '2번 말고 3번으로 할게'
        if (m := _TAKE.search(t)) and len(t) - m.end() <= 24 and "?" not in t[m.end() :]:
            n = _ORD.get(m["w"] or "") or (int(m["d"]) if m["d"] else ord(m["c"]) - 0x245F)
            return {"kind": "take", "n": n, "heart": bool(re.search(r"담아|찜", m["v"]))}
    t = " ".join((text or "").split())
    if _MINE.search(t) and _ASK.search(t) and not _NOT.search(t) and (chosen or items):
        m = _SORT.search(t)
        return {"kind": "which", "sort": m["s"].strip() if m else None}
    if chosen and _ORDERED.search(t) and len(t) <= 30 and re.search(r"\?|거야|건가|된\s*거|됐어|했어|나요", t):
        return {"kind": "ordered"}
    return None


def number(items: list[dict], chosen: dict | None) -> int | None:
    """그 상품이 지금 화면의 몇 번째인가."""
    return next((i for i, c in enumerate(items, 1) if c.get("key") and c["key"] == (chosen or {}).get("key")), None)


def _no(n: int) -> str:
    return chr(0x245F + n) if 1 <= n <= 20 else f"{n}번"


def _price(c: dict) -> str:
    return f" (표시 가격 {c['price']:,}원)" if c.get("price") else ""


def take_md(c: dict, n: int, was: dict | None, heart: bool) -> str:
    md = f"**{_no(n)} {c['title']}**{_price(c)}{_eul(c['title'])} 골라 두었어요."
    if was and was.get("key") != c.get("key"):
        md += f" 앞서 고르신 {was['title']} 대신이에요."
    md += " **주문은 하지 않았어요.** 순서를 바꿔도 이 상품으로 기억할게요."
    if heart:
        md += " 관심 상품에도 담으시려면 상품 카드의 **♡**를 눌러 주세요."
    return md


def _eul(title: str) -> str:
    from app.services.chat.talk_gate import josa

    return josa(title, "을", "를") if re.search(r"[가-힣]$", title) else "을(를)"


def none_md(picked: dict | None) -> str:
    md = "아직 골라 두신 상품이 없어요."
    if (picked or {}).get("title"):
        md += f" 제가 하나로 권해 드린 것은 **{picked['title']}**이고, 고르신 것으로 적지는 않았어요."
    return md + " '2번으로 할게'처럼 말씀해 주시면 적어 둘게요."


def which_md(c: dict, items: list[dict]) -> str:
    n = number(items, c)
    md = f"골라 두신 상품은 **{c['title']}**{_price(c)}이에요. "
    md += (
        f"지금 목록에서는 **{_no(n)}번째**예요."
        if n and n > 20
        else f"지금 목록에서는 **{n}번**이에요."
        if n
        else "지금 보시는 목록에는 없어요."
    )
    return md + " 주문은 하지 않았어요."


def cancel_md(c: dict, text: str) -> str:
    md = f"**{c['title']}** 선택을 취소했어요. 지금 고른 상품은 없어요. 보여 드린 후보는 그대로 있어요."
    if re.search(r"집에|생겼|있다는|재료|냉장고", text or ""):
        md += " 집에 있는 재료 기록은 바꾸지 않았어요."
    return md


def ordered_md(c: dict) -> str:
    return (
        f"아니요, **주문한 것은 없어요.** **{c['title']}** 상품을 골라 두기만 했어요. "
        "저는 주문이나 결제를 하지 않아요. 사시려면 판매처에서 직접 주문하시면 돼요."
    )
