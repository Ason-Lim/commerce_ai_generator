"""앞 답을 따지는 말 — '제철이 아닌데 왜 추천했어?' · '배송비 모른다면서 예산 안이라며' (2026-12-22 사용자 PDF).

따지는 말을 새 검색어로 읽거나 '지금 걸어 둔 조건은 없어요'라고 답했다. 손님이 알고 싶은 것은 앞 답의 앞뒤가 맞는지다.
→ 새로 찾지 않는다. 앞에서 한 말과 보여 준 상품을 놓고, 틀렸으면 고치고 아니면 어디까지가 확인된 것인지 말한다.
  이미 말한 조건을 다시 묻지 않는다.
제철 이야기에 이어지는 짧은 말('캐나다산이라고만 돼 있어' · '제철인 다른 해산물도')도 여기서 받는다. AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services.chat import season_answer

_DOUBT = re.compile(
    r"왜|어째서|(?:라|다)(?:면서|더니|며)(?![가-힣])|(?:했|그랬|말했|하셨)(?:잖|는데|으면서|다가)|잖아|모순|앞뒤|말이\s*(?:다르|안\s*맞)"
)
_SHOWN = re.compile(r"추천|권하|권했|보여|골라|골랐|넣었|넣어|내놨|올렸|있네|있어")
_SEASON = re.compile(r"제철|(?:지금|요즘)\s*철이?\s*아")
_SHIP = re.compile(r"배송비|택배비")
_UNSURE = re.compile(r"모르|모른|몰라|확인\s*(?:이|은|도|을)?\s*(?:안|못)|미확인|없다")
_ORIGIN = re.compile(r"원산지|산지|국내산|국산|수입산")
_LACK = re.compile(
    r"(?P<n>[가-힣]{1,8}?)(?:은|는|이|가|도)?\s*없(?:다|어)(?:는데|고\s*(?:했|말했|하)\S*|니까|면서|며|요?)[\s,.]*(?:근데\s*|그런데\s*)?왜\s*(?:자꾸\s*|또\s*)?(?P<n2>[가-힣]{1,8}?)(?:을|를)?\s*(?:쓰|넣|사용|녹이|두르)"
)
_ORDER = re.compile(r"배송비\S*\s*.{0,8}(?:싼|낮은|저렴한|가격)\s*순|(?:싼|낮은|가격)\s*순\S*\s*.{0,8}배송비")
_REGION = re.compile(
    r"(?P<p>캐나다|미국|국내|수입)\s*산?\S*\s*.{0,24}(?:몰라|모르|안\s*(?:적|나와|써)|만\s*(?:돼|되어|적|써|나와))"
)
_OTHER = re.compile(
    r"(?:다른|또\s*다른|말고)\s*.{0,8}(?:해산물|수산물|생선|어패류|조개)|(?:해산물|수산물)\S*\s*.{0,6}(?:비교|추천|뭐)"
)
_EXPLAIN = re.compile(
    r"(?:상품|제품)\S{0,2}\s*(?:말고|빼고|없이|보지\s*말고|안\s*봐도).{0,12}(?:설명|이야기|얘기|정보|알려)|설명만"
)
_FIND = re.compile(r"찾아\s*(?:줘|주)|추천\s*(?:해\s*)?(?:줘|주)|검색")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def read(text: str | None, state: dict, cards: list[dict]) -> dict | None:
    """{'kind': season·explain·region·other·ship·order·origin·lack} — 앞 답에 이어지는 말이 아니면 None."""
    t, ctx = _t(text), state.get("season_ctx") or {}
    if not 4 <= len(t) <= 90:
        return None
    doubt = bool(_DOUBT.search(t))
    if (m := _LACK.search(t)) and m["n"] == m["n2"]:
        return {"kind": "lack", "word": m["n"]}
    if ctx and _SEASON.search(t) and _OTHER.search(t):
        return {"kind": "other"}
    if (ctx or cards) and doubt and _SEASON.search(t) and _SHOWN.search(t):
        return {"kind": "season"}
    if ctx and _EXPLAIN.search(t):
        return {"kind": "explain"}
    if ctx.get("varies") and (m := _REGION.search(t)) and not _FIND.search(t):
        return {"kind": "region", "place": m["p"]}
    if not cards:
        return None
    if (
        _ORDER.search(t)
        and re.search(r"\?|(?:야|지|요|니|나|거|맞아)[\s.!]*$", t)
        and not re.search(r"정렬|보여|순\S{0,2}로", t)
    ):
        return {"kind": "order"}
    if doubt and _SHIP.search(t) and _UNSURE.search(t):
        return {"kind": "ship"}
    if doubt and _ORIGIN.search(t) and _UNSURE.search(t):
        return {"kind": "origin"}
    return None


def main_cards(cards: list[dict]) -> list[dict]:
    """접어 둔 대용량·냉동·다른 말로 더 찾은 것을 뺀, 함께 견준 상품."""
    return [c for c in cards if not any(c.get(k) for k in ("bulk", "frozen", "more_as", "partner"))]


def ship_known(c: dict) -> bool:
    from app.services.chat import trend_snack

    return trend_snack.pay(c) is not None


def season_md(ctx: dict, cards: list[dict], ym: str) -> tuple[str, list[str]]:
    food, g = ctx["food"], season_answer.guide(ctx["food"])
    now, main = ctx.get("now"), main_cards(cards)
    if g:
        md = (
            f"맞아요, 앞뒤가 어긋나게 들리셨을 거예요. **제철이라서 보여 드린 것은 아니에요.** {food}는 {g['why']}. "
            f"흔히 말하는 제철만 보고 지금 파는 상품이 제철이 아니라고 단정할 수도 없어요."
        )
    elif not now:
        md = f"맞아요, **제철인지는 보지 않고** 보여 드렸어요. {food}의 제철이 궁금하시면 '{food} 제철이 언제야?'라고 물어봐 주세요."
    elif ctx.get("in_season"):
        md = f"**지금({now}월)은 보통 {food} 제철로 꼽는 때**라고 말씀드렸어요. 다만 보여 드린 상품을 제철이라서 고른 것은 아니에요."
    else:
        md = f"맞아요. **지금({now}월)은 보통 말하는 {food} 제철이 아니에요.** 제철이라서 보여 드린 것이 아니에요."
    if main:
        md += (
            f"\n\n{food} 이야기라서 **지금 검색되는 상품 {len(main)}개**를 함께 보여 드린 거예요. "
            "고른 기준은 상품명에 적힌 용량, 표시 가격, 배송 표시였고 맛이나 제철 여부는 넣지 않았어요."
        )
    md += "\n\n제철 맛을 바라시면 **지금은 권하지 않아요.** " if now and not (ctx.get("in_season") or g) else "\n\n"
    md += "급하지 않으시면 산지와 잡은 때를 판매처에 물어보신 뒤 고르시는 것이 좋아요."
    chips = []
    if g:  # 해산물일 때만 다른 해산물을 잇는다
        if fish := season_answer.month_fish(ym):
            md += "\n\n" + season_answer.fish_md(ym)
            chips = list(fish["asks"])
    return md, chips


FACTS = re.compile(r"(?:확인한|확인된)\s*(?:사실|것|내용).{0,12}(?:정정|고칠|바로잡)|(?:정정|바로잡)\S{0,3}\s*(?:부분|것|내용)\S{0,2}\s*.{0,8}(?:만|정리|알려)")


def facts_md(ctx: dict) -> str:
    """앞 답을 따진 뒤 '확인한 사실과 정정할 부분만' — 상품을 더하지 않는다 (2026-12-23)."""
    body = explain_md(ctx).split("말씀드릴게요. ", 1)[-1]
    return (
        f"상품은 더 보여 드리지 않을게요.\n\n**확인한 사실**\n{body}\n\n**정정할 부분**\n"
        f"- 앞에서 보여 드린 {ctx['food']} 상품은 **제철이라서 고른 것이 아니에요.** 추천처럼 들리게 말씀드린 점을 바로잡을게요.\n"
        "- 산지와 잡은 때를 모르는 상품은 제철인지 아닌지 정할 수 없어요."
    )


def explain_md(ctx: dict) -> str:
    """상품 없이 제철 이야기만."""
    food, g, now = ctx["food"], season_answer.guide(ctx["food"]), ctx.get("now")
    if g:
        return (
            f"네, 상품 없이 말씀드릴게요. **{food}는 {g['why']}.** 그래서 몇 월이 제철이라고 한 가지로 말하기 어려워요.\n\n"
            + season_answer.facts_md(g)
        )
    ms = ctx.get("months") or []
    md = f"네, 상품 없이 말씀드릴게요. {food}{_eun(food)} 보통 **{season_answer.label(ms)}**을 제철로 말해요. "
    md += f"지금({now}월)은 그 안에 들어요." if ctx.get("in_season") else f"지금({now}월)은 그 밖이에요."
    return md + " 일반 정보라 산지와 그해 날씨에 따라 다를 수 있어요."


def region_md(ctx: dict, place: str) -> str:
    g = season_answer.guide(ctx["food"])
    fact = next((f for f in g["facts"] if f["place"] == place), None)
    if not fact:
        return (
            f"'{place}산'이라는 표시만으로는 **언제 잡은 것인지 알 수 없어요.** {ctx['food']}는 {g['why']}. "
            "판매처에 잡은 곳과 잡은 때를 물어보시는 것이 정확해요."
        )
    return (
        f"그러면 **제철인지 아닌지 정할 수 없어요.** {fact['md']} "
        f"상품에 '{place}산'이라고만 적혀 있으면 어느 구역에서 언제 잡았는지 모르기 때문이에요.\n\n"
        "**판매처에 물어볼 것**\n- 잡은 지역과 잡은 때\n- 지금 살아 있는 것인지, 익히거나 얼린 것인지\n\n"
        f"답을 받지 못하면 제철보다 **{g['unit']}, 받는 날**을 보고 고르시면 돼요.\n\n출처: [{fact['source']}]({fact['url']})"
    )


def _ship_counts(cards: list[dict]) -> tuple[list[dict], int, int]:
    main = main_cards(cards) or cards
    known = sum(1 for c in main if ship_known(c))
    return main, known, len(main) - known


def ship_md(cards: list[dict], budget: str | None) -> str:
    main, known, no = _ship_counts(cards)
    if not no:
        return (
            f"보여 드린 {len(main)}개는 **배송비까지 확인된 상품**이에요. 카드에 적힌 배송비를 더한 값으로 보시면 돼요."
        )
    md = (
        "맞아요, 그 둘은 함께 말하면 안 되는 이야기예요. **예산 안이라는 말은 상품값만 본 것**이에요."
        if budget
        else ("맞아요. **보여 드린 값은 상품값만**이고, 배송비를 모르는 상품은 결제 금액을 알 수 없어요.")
    )
    md += f"\n\n- 배송비까지 확인된 상품: {known}개\n- 배송비를 모르는 상품: {no}개"
    if budget:
        md += f"\n\n배송비를 모르는 {no}개는 **예산({budget})에 드는지 아직 모르는 것**으로 봐 주세요."
    return md + "\n\n판매처 결제 화면에서 배송비를 확인하신 뒤 정하시면 돼요."


def order_md(cards: list[dict]) -> str:
    main, known, no = _ship_counts(cards)
    if not no:
        return f"네, 보여 드린 {len(main)}개는 배송비가 모두 확인돼서 **배송비를 더한 값**으로 견줬어요."
    return (
        f"아니요. **상품값만 낮은 순서**예요. {len(main)}개 가운데 배송비가 확인된 것은 {known}개이고, "
        f"{no}개는 배송비를 몰라 결제 금액으로는 줄을 세울 수 없어요. 배송비가 붙으면 순서가 바뀔 수 있어요."
    )


def origin_md(cards: list[dict]) -> str:
    main = main_cards(cards) or cards
    said = [c for c in main if re.search(r"국내산|국산", c.get("title") or "")]
    md = "맞아요, 헷갈리게 말씀드렸어요. **원산지를 확인한 것이 아니라 상품명에 적힌 말만 본 것**이에요."
    md += f"\n\n- 상품명에 국내산이나 국산이라고 적힌 상품: {len(said)}개\n- 적혀 있지 않은 상품: {len(main) - len(said)}개"
    return md + "\n\n적혀 있지 않은 상품은 국내산으로 보지 말아 주세요. 판매처 상세 화면의 원산지 표시가 정확해요."


def lack_md(word: str, noted: bool) -> str:
    md = f"맞아요, **{word}{_ga(word)} 없다고 하셨는데** 넣으라고 한 것은 잘못이에요."
    if noted:
        md += f" {word}{_eun(word)} 없는 것으로 적어 두었어요."
    if word == "버터":
        md += " 스테이크나 볶음이라면 식용유나 올리브유로 구우셔도 돼요."
    return md


def _bat(w: str) -> bool:
    return bool(w) and "가" <= w[-1] <= "힣" and (ord(w[-1]) - 0xAC00) % 28 > 0


def _ga(w: str) -> str:
    return "이" if _bat(w) else "가"


def _eun(w: str) -> str:
    return "은" if _bat(w) else "는"
