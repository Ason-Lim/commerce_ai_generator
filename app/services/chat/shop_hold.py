"""구매 보류·검색 멈춤·'상품 말고 재료 목록만' (2026-12-19 시험 PDF 10 '구매보류').

시험: '마음에 드는 게 없네. 오늘은 안 살래'를 검색어로 보냈고, '그만 찾아줘' 뒤 '무국 재료는 정리해 줘'에
레시피·상품 13개(대파 10kg 포함)를 붙였으며, '상품 검색은 말고 재료 목록만'을 '재료 목록'으로 검색했다.

원칙
- 구매 보류는 정상 결과다 — 더 찾거나 권하지 않고, 말한 조건은 남겨 둔다 (buy_conds.shop_hold).
- 보류 뒤에는 레시피·재료 정리에도 상품을 자동으로 붙이지 않는다. 손님이 상품을 다시 찾으라고 하면 풀린다.
- '상품 말고 재료 목록만'은 지금 요리(dish_ctx)의 재료를 글로만 — 상품 카드·검색 링크 없음. AI 호출 없음.
"""

from __future__ import annotations

import re

_HOLD = re.compile(
    r"(?:오늘은|이번엔|이번에는|지금은|일단)?\s*안\s*살(?:래|게|거야|래요)|안\s*사(?:려고|기로|을래)|사지\s*않을(?:래|게)"
    r"|(?:구매|쇼핑)\S*\s*(?:는\s*|은\s*)?(?:안\s*할|보류|미룰|쉴래|쉴게)|쇼핑\S*\s*하지\s*않을|다음에\s*살게"
)
# '소스는 새로 안 살래' — 그것 하나를 더 사지 않겠다는 말이지 장보기를 멈추겠다는 말이 아니다 (2026-12-22)
_PART = re.compile(
    r"(?P<w>소스|양념|조미료|기름|오일|재료|도구|드레싱|육수|향신료)\S{0,2}\s*(?:새로\s*|따로\s*|더\s*|또\s*)*(?:안\s*(?:살|사)|사지\s*않)"
    r"|(?:새로|따로)\s*(?:안\s*(?:살|사)|사지\s*않)"
)
_NONE_LIKED = re.compile(
    r"마음에\s*드는\s*(?:게|것|거)\s*(?:하나도\s*)?없(?:네|어|다|는데|어요)|(?:다|전부)\s*별로(?:네|야|다|예요)"
)
# 상품을 찾지 말라는 말 (레시피·재료 정리에도 쓴다)
NO_SHOP = re.compile(
    r"(?:상품|검색|링크)\S*\s*(?:은|는|도)?\s*(?:말고|빼고|필요\s*없|안\s*(?:찾|봐|보여|띄워)|띄우지\s*(?:말|마)|찾지\s*(?:말|마)|하지\s*(?:말|마))"
    r"|(?:재료|장볼\s*것)\S*\s*(?:목록|리스트)\s*만|재료\S*\s*만\s*(?:정리|적어)"
)
# '부족한 재료만 보여줘'·'없는 재료만'·'살 재료'는 장보기 목록 기능(shortage)이 받는다
_SHORTAGE = re.compile(r"부족|없는\s*재료|살\s*재료|구매할\s*재료|사야\s*할")
_LIST = re.compile(r"재료|장볼\s*것|목록|리스트")
# 손님이 다시 상품을 찾으라고 하는 말 — 보류를 푼다
ASK_SHOP = re.compile(
    r"상품\S*\s*(?:도\s*)?(?:찾아|보여|추천)|살\s*(?:거|것)\s*(?:찾아|보여)|(?:사러|살래|살게)(?!\S*\s*안)"
)


def read(text: str) -> str | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 60:
        return None
    if _SHORTAGE.search(t):
        return None
    if NO_SHOP.search(t) and _LIST.search(t) and not re.search(r"레시피|만드는|만들|끓이는|요리법", t):
        return "list_only"  # '두쫀쿠 레시피 알려줘. 상품은 말고 재료만'은 레시피가 받고 상품만 붙이지 않는다
    if re.search(r"없으면\s*(?:안\s*살|사지)", t) or re.search(r"재료|도구", t):
        return None  # '맞는 게 없으면 안 살래'는 조건 (no_buy_if), '새 재료는 안 살래'는 요리 상담이 받는다
    if (m := _PART.search(t)) and len(t) <= 30:
        return "no_new" if m["w"] else None
    if _HOLD.search(t):
        return "hold"
    if _NONE_LIKED.search(t):
        return "none_liked"
    return None


def remember(text: str, conds: dict) -> dict:
    """보류·멈춤이면 shop_hold, 상품을 다시 찾으라는 말이면 푼다."""
    c = dict(conds or {})
    t = " ".join((text or "").split())
    held = _HOLD.search(t) and not _PART.search(t) and not re.search(r"없으면\s*(?:안\s*살|사지)", t)
    if held or re.search(r"그만\s*(?:찾|보여|추천)", t):
        c["shop_hold"] = True
    elif c.get("shop_hold") and ASK_SHOP.search(t) and not NO_SHOP.search(t):
        c.pop("shop_hold", None)
    from app.services.chat import mute

    if mute.asked(t):           # 2026-12-22: '상품 검색은 끄고'·'제품은 지금 안 봐' — 다시 찾아 달라고 할 때까지
        c["mute"] = True
    elif c.get("mute") and mute.again(t):
        c.pop("mute", None)
    return c


def answer(kind: str, conds: dict, text: str = "") -> tuple[str, list[str]]:
    from app.services.chat import talk_gate

    if kind == "no_new":
        w = _PART.search(" ".join(text.split()))["w"]
        josa = "은" if (ord(w[-1]) - 0xAC00) % 28 else "는"
        return f"네, **{w}**{josa} 새로 사지 않는 걸로 볼게요. 다른 것은 그대로 이어서 볼게요.", []

    keep = [x for x in talk_gate.cond_lines(conds) if "유행만으로" not in x]
    if kind == "hold":
        return (
            "알겠어요. **오늘은 사지 않는 걸로** 둘게요. 더 찾거나 권하지 않을게요."
            + (f" 말씀하신 조건({' · '.join(keep)})은 남겨 둘게요." if keep else "")
            + "\n\n다음에 다시 보실 때는 맛(달콤·고소·짭짤)이나 예산을 말씀해 주시면 그 조건으로 좁혀 드릴게요."
        ), []
    # none_liked
    return ("마음에 드는 게 없으셨군요. **다른 종류로 다시 볼까요, 오늘은 여기까지 할까요?** 정하시는 대로 할게요."), [
        "다른 종류로 다시 찾아줘",
        "오늘은 안 살래",
    ]


def list_md(ctx: dict | None) -> str:
    """지금 요리의 재료를 글로만 — 상품 없음."""
    if not ctx or not ctx.get("dish"):
        return (
            "어떤 요리의 재료를 정리할까요? 요리 이름을 말씀해 주시면 **상품은 찾지 않고** 재료 목록만 적어 드릴게요."
        )
    from app.services.chat import dish_ctx

    names = dish_ctx.ingredients(ctx["dish"], ctx)
    if not names:
        return f"**{ctx['dish']}** 재료 목록을 아직 정하지 못했어요. 레시피를 먼저 보시면 그 재료로 적어 드릴게요."
    rows = []
    for n in names:
        if any(dish_ctx.same(n, x) for x in ctx.get("exclude") or []):
            continue
        need = dish_ctx.need_of(ctx, n)
        have = any(dish_ctx.same(n, x) for x in ctx.get("have") or [])
        rows.append(f"- {n}" + (f" {need}" if need else "") + (" (있음)" if have else ""))
    serv = ctx.get("recipe_servings") or (f"{ctx['servings']}인분" if isinstance(ctx.get("servings"), int) else None)
    head = f"네, **상품은 찾지 않고** {ctx['dish']} 재료만 적었어요" + (f" ({serv} 기준)" if serv else "") + "."
    tail = "집에 없는 재료를 알려 주시고, 상품이 필요해지면 '없는 재료만 상품 찾아줘'라고 말씀해 주세요."
    return head + "\n\n" + "\n".join(rows) + "\n\n" + tail
