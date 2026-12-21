"""할인·가격 질문을 구매 판단으로 잇는다 (2026-12-18 시험 PDF '미확인 후보를 빼면 비교할 게 하나뿐이야?' + GPT·그록 의견).

시험에서 '할인율이 큰데 정말 저렴해?' → '할인율' 검색, '이번에 낼 돈이 중요해' → '100g당 가격' 검색,
'배송비 모르는 건 따로 보여줘' → 못 알아들음. 할인·쿠폰·할인 전 가격·과거 가격은 받지 않는 자료다.

원칙: '할인 상품을 골라 준다'가 아니라 '지금 확인되는 가격으로 구매 부담을 견준다'.
- 근거 세 칸: 우리가 확인한 가격 / 손님이 알려 준 가격 / 확인할 수 없는 것(할인 전 가격·쿠폰·회원 혜택·앞으로의 행사).
- 할인율을 싸다는 근거로 쓰지 않는다. 앞으로 값이 내린다고 말하지 않는다. 배송비 미확인을 0원으로 치지 않는다.
- 보던 상품이 없으면 검색하지 않고 '그 상품' 이름·표시 가격·양을 하나로 묻는다.
- 손님이 화면에서 본 값('A 배송비 3천 원, B는 무료', '쿠폰 쓰면 7천 원')은 '손님이 알려 준 값'으로 계산한다.
  배송비 포함인지 모호하면 그 하나만 묻는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_WORTH = re.compile(
    r"할인\s*율?\S*\s*(?:이|가)?\s*(?:크|큰|높|많)\S*\s*.{0,10}(?:싼|저렴|이득|괜찮)|\d+\s*%\s*(?:할인|세일)\S*\s*.{0,10}(?:싼|저렴|이득)"
    r"|할인\s*(?:한다|이라|이래|한대)\S*\s*.{0,8}(?:싼|저렴|이득)"
)
_SHOWN_ONLY = re.compile(
    r"(?:할인\s*전|원래|정상)\s*(?:가격|값|가)\S*\s*(?:은|는)?\s*(?:모르|몰라|없)|(?:지금|화면에)\s*표시된\s*(?:값|가격)\S*\s*만"
)
_HISTORY = re.compile(
    r"평소(?:보다|에\s*비해)\s*(?:싼|저렴|내렸)|원래\s*(?:이\s*가격|이\s*값|더\s*비쌌)|가격\s*(?:이\s*)?(?:내린|떨어진)\s*(?:거|건)|역대\s*최저"
)
_COUPON = re.compile(r"쿠폰\S*\s*(?:쓰|적용|넣|받)\S*\s*.{0,8}(?:싸|저렴|얼마|더)")
_WAIT = re.compile(
    r"(?:할인|세일|행사)\S*\s*(?:할\s*때까지|하면)\s*(?:기다|살|사)|지금\s*(?:살까|사야)\s*.{0,10}기다|기다리면\s*(?:싸|내려)"
)
_HOLD = re.compile(
    r"(?:할인|쿠폰|가격)\S*\s*(?:하는지|되는지|얼마인지)?\s*(?:알아보고|확인하고|보고)\s*(?:올게|올께|다시\s*올)"
)
_PAY_FIRST = re.compile(
    r"(?:이번에|당장|지금)\s*(?:낼|내는|낼\s*돈|쓸)\s*(?:돈|금액)?\S*\s*(?:이|가)?\s*(?:더\s*)?(?:중요|우선)"
    r"|(?:총액|결제\s*금액|내는\s*돈)\S*\s*(?:이|가)?\s*(?:더\s*)?(?:중요|우선)|100\s*g\s*당\S*\s*보다\s*.{0,12}(?:돈|금액|총액)"
)
_SHIP_SPLIT = re.compile(
    r"배송비\S*\s*(?:모르는|미확인|없는|안\s*나온)\s*(?:건|거|것|상품)\S*\s*(?:은|는)?\s*(?:따로|나눠|빼|구분)"
)
_FEW = re.compile(
    r"(?:비교할|견줄|고를)\s*(?:게|거|것|상품)\S*\s*(?:하나|한\s*개|1개|두\s*개|둘)\s*뿐|후보\S*\s*(?:가|이)?\s*(?:하나|1개|둘)\s*뿐|이것\s*밖에\s*없"
)


def read(text: str) -> str | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 70:
        return None
    for kind, rx in (
        ("worth", _WORTH),
        ("history", _HISTORY),
        ("coupon", _COUPON),
        ("wait", _WAIT),
        ("hold", _HOLD),
        ("shown_only", _SHOWN_ONLY),
        ("pay_first", _PAY_FIRST),
        ("ship_split", _SHIP_SPLIT),
        ("few", _FEW),
    ):
        if rx.search(t):
            return kind
    if told(t) or counts(t):
        return "told"
    if _TOTAL_BUDGET.search(t) and _amount(t):
        return "total_budget"
    return None


_TOTAL_BUDGET = re.compile(r"배송비\s*(?:까지|포함|더해서|합쳐서)")


def _amount(t: str) -> int | None:
    from app.services.chat.budget import parse_budget

    b = parse_budget(t)
    return b["max"] if b and b.get("max") and not b.get("none") else None


def remember(text: str, conds: dict | None) -> dict:
    c = dict(conds or {})
    t = " ".join((text or "").split())
    if _PAY_FIRST.search(t):
        c["pay_first"] = True
    if _SHIP_SPLIT.search(t):
        c["ship_split"] = True
    if re.search(r"(?:한|1)\s*(?:봉지|봉|개|팩|통)\s*만|맛만\s*(?:보|볼)|먹어\s*보고\s*싶", t):
        c["trial"] = True
    if _TOTAL_BUDGET.search(t) and not told(t) and told_final(t) is None and (cap := _amount(t)):
        from app.services.chat.budget import parse_budget

        b = parse_budget(t)
        cap = cap if not b.get("soft") else int(round(cap / 1.1, -2))
        c["budget"] = f"{cap // 10000}만원 이하" if cap % 10000 == 0 else f"{cap:,}원 이하"
        c["with_ship"] = True
    return c


# ---- 손님이 알려 준 값 -------------------------------------------------------------------------------------------

_WHO = r"(?P<who>[A-Ea-e](?![a-z])|[①-⑤]|첫\s*번째|두\s*번째|세\s*번째|네\s*번째|\d\s*번(?:\s*째)?)"
_AMT = r"(?P<amt>무료|공짜|\d[\d,]*\s*원|\d+(?:\.\d)?\s*천\s*원|\d+\s*만\s*\d*\s*천?\s*원?)"
_TOLD = re.compile(
    _WHO
    + r"\S{0,4}\s*(?:거\S{0,2}\s*)?(?P<what>배송비|쿠폰\s*(?:쓰면|적용하면)|상품가|가격|값)?\S{0,3}\s*(?:는|은|이|가|도)?\s*"
    r"(?P<all>배송비\s*(?:까지|포함)\S*\s*)?" + _AMT
)
_ALL = re.compile(r"배송비\s*(?:까지|포함)|다\s*(?:해서|합쳐)|최종|총")


def _won(s: str) -> int | None:
    s = s.replace(",", "").replace(" ", "")
    if s in ("무료", "공짜"):
        return 0
    if m := re.fullmatch(r"(\d+)원", s):
        return int(m.group(1))
    if m := re.fullmatch(r"(\d+(?:\.\d)?)천원", s):
        return int(float(m.group(1)) * 1000)
    if m := re.fullmatch(r"(\d+)만(\d*)천?원?", s):
        return int(m.group(1)) * 10000 + (int(m.group(2)) * 1000 if m.group(2) else 0)
    return None


def _idx(who: str) -> int:
    w = re.sub(r"\s", "", who)
    if re.fullmatch(r"[A-Ea-e]", w):
        return ord(w.upper()) - ord("A")
    if w in "①②③④⑤":
        return "①②③④⑤".index(w)
    if m := re.match(r"(\d)", w):
        return int(m.group(1)) - 1
    return {"첫번째": 0, "두번째": 1, "세번째": 2, "네번째": 3}.get(w, 0)


_COUNT = re.compile(_WHO + r"\S{0,3}\s*(?P<n>\d+|한|두|세|네|다섯)\s*(?P<u>봉지|봉|개|팩|통|입)")
_KN = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}


def counts(text: str) -> list[dict]:
    """'B는 두 봉지래' → [{'i': 1, 'count': 2, 'unit': '봉지'}]."""
    out = []
    for m in _COUNT.finditer(" ".join((text or "").split())):
        n = _KN.get(m["n"]) or int(m["n"])
        out.append(
            {
                "i": _idx(m["who"]),
                "count": n,
                "unit": m["u"],
                "label": m["who"].upper() if re.fullmatch(r"[A-Ea-e]", m["who"]) else None,
            }
        )
    return out


def told(text: str) -> list[dict]:
    """'A는 6천 원, B는 8천 원' · '내 화면에서는 A 배송비 3천 원이고, B는 무료' · 'A도 쿠폰 쓰면 7천 원' · '배송비까지 7천 원'."""
    t = " ".join((text or "").split())
    out = []
    for m in _TOLD.finditer(t):
        amt = _won(m["amt"])
        if amt is None:
            continue
        what = re.sub(r"\s", "", m["what"] or "")
        kind = "ship" if what == "배송비" else "coupon" if what.startswith("쿠폰") else "price"
        if m["amt"] in ("무료", "공짜") and not what:
            kind = "ship"
        out.append(
            {
                "i": _idx(m["who"]),
                "kind": kind,
                "won": amt,
                "final": bool(m["all"]) or bool(_ALL.search(t[m.end() : m.end() + 8])),
                "label": m["who"].upper() if re.fullmatch(r"[A-Ea-e]", m["who"]) else None,
            }
        )
    return out


def told_final(text: str) -> int | None:
    """보던 대상을 짚지 않은 '배송비까지 7천 원' — 바로 앞 질문의 대답으로만 쓴다."""
    t = " ".join((text or "").split())
    if _TOLD.search(t):
        return None
    if re.search(r"(?:원|만|천)\s*(?:이하|이내|안|아래|밑|언더|컷|미만|까지|정도|쯤)", t):
        return None  # '배송비 포함 1만 5천 아래'는 알려 준 값이 아니라 한도다 (2026-12-21)
    m = re.fullmatch(r"(?:배송비\s*(?:까지|포함)\S*|다\s*해서|최종|총)\s*" + _AMT + r"\S{0,4}[.!]?", t)
    return _won(m["amt"]) if m else None


def apply_told(book: dict, facts: list[dict]) -> dict:
    """손님이 알려 준 값 장부 {i: {'price','ship','final','coupon'}} 를 고친다."""
    b = {int(k): dict(v) for k, v in (book or {}).items()}
    for f in facts:
        e = b.setdefault(f["i"], {})
        if f.get("label"):
            e["label"] = f["label"]
        if f["kind"] == "ship":
            e["ship"] = f["won"]
        elif f["kind"] == "coupon":
            e.pop("final", None)
            if f["final"]:
                e["final"] = f["won"]
            else:
                e["coupon"] = f["won"]
        else:
            if f["final"]:
                e["final"] = f["won"]
            else:
                e["price"] = f["won"]
    return b


def total(e: dict, card: dict | None) -> tuple[int | None, str]:
    """(총액, 근거). 손님 값이 먼저, 없으면 우리가 확인한 값. 배송비를 모르면 None."""
    if e.get("final") is not None:
        return e["final"], "알려 주신 최종 금액"
    price = e.get("price") if e.get("price") is not None else (card or {}).get("price")
    ship = e.get("ship")
    if ship is None and card:
        if card.get("shipping_status") == "confirmed" and card.get("total") is not None:
            return int(card["total"]), "확인한 결제 금액"
        if card.get("shipping_status") == "free_label":
            ship = 0
    if price is None or ship is None:
        return None, "배송비 미확인"
    src = "알려 주신 값" if (e.get("price") is not None or e.get("ship") is not None) else "판매처 표시"
    return int(price) + int(ship), src


def _name(i: int, cards: list[dict], book: dict | None = None) -> str:
    """손님이 A·B로 부르면 그대로 A·B — 손님 화면의 A가 우리 목록의 ①이라고 짐작하지 않는다."""
    from app.services.chat import list_talk

    if book and (book.get(i) or {}).get("label"):
        return book[i]["label"]
    c = cards[i] if 0 <= i < len(cards) else None
    letter = "ABCDE"[i] if i < 5 else str(i + 1)
    return f"{list_talk.mark(i)} {c['title'][:20]}" if c else letter


def told_md(book: dict, cards: list[dict], conds: dict, facts: list[dict]) -> str:
    from app.services.chat import consult

    pending = [f for f in facts if f["kind"] == "coupon" and not f["final"]]
    if pending:
        i = pending[0]["i"]
        e = book.get(i) or {}
        hint = f" 앞서 배송비가 {e['ship']:,}원이라고 하셔서" if e.get("ship") else ""
        return (
            f"{_name(i, cards, book)}의 쿠폰 적용 금액 **{pending[0]['won']:,}원**이 배송비까지 포함된 최종 금액인가요, 상품에만 쿠폰을 쓴 금액인가요?"
            f"{hint} 포함 여부에 따라 비교 결과가 달라져요."
        )
    rows, got = [], []
    for i in sorted(book):
        card = None if book[i].get("label") else (cards[i] if 0 <= i < len(cards) else None)
        amount, src = total(book[i], card)
        rows.append(
            f"- {_name(i, cards, book)}: "
            + (f"**총 {amount:,}원** ({src})" if amount is not None else "배송비를 몰라 총액 미확인")
        )
        if amount is not None:
            got.append((amount, i))
    priced = sorted((e["price"], i) for i, e in book.items() if e.get("price") is not None)
    if len(got) < 2 and len(priced) >= 2 and priced[1][0] > priced[0][0]:
        rows.append(
            f"\n상품가만 보면 **{_name(priced[0][1], cards, book)}** 쪽이 {priced[1][0] - priced[0][0]:,}원 낮아요. "
            "다만 실제 지출은 배송비까지 봐야 하고, 양이 다르면 같은 구성인지도 확인해야 해요. "
            "화면에 나온 배송비를 알려 주시면 총액으로 견줘 드릴게요."
        )
    cap = consult.cap_of(conds)
    lines = ["알려 주신 값으로 계산했어요 (화면 값은 고객님 계정 기준이라 저희가 다시 확인하지는 못했어요)."] + rows
    if len(got) >= 2:
        got.sort()
        (a, ia), (b, _ib) = got[0], got[1]
        lines.append(
            f"\n이번 결제 금액은 **{_name(ia, cards, book)}** 쪽이 {b - a:,}원 적어요."
            if b > a
            else "\n두 상품의 결제 금액이 같아요."
        )
    if cap and got:
        inside = [_name(i, cards, book) for amt, i in got if amt <= cap]
        lines.append(f"배송비 포함 예산 {cap:,}원 안: " + (" · ".join(inside) if inside else "없음"))
    sized = {i: e["count"] for i, e in book.items() if e.get("count")}
    if conds.get("trial") or conds.get("solo"):
        if sized:
            many = [i for i, n in sized.items() if n >= 2]
            few = [i for i in book if i not in many]
            if many and few:
                lines.append(
                    f"\n처음 맛보기라면 **{_name(few[0], cards, book)}** 쪽이 더 맞을 수 있어요. "
                    f"{_name(many[0], cards, book)}는 {sized[many[0]]}{book[many[0]].get('unit', '개')}라 총액이 낮아도 남을 수 있거든요. "
                    f"{_name(few[0], cards, book)}가 한 개 구성인지 판매처 옵션에서 확인해 주세요."
                )
        else:
            lines.append(
                "처음 맛보는 거라면 총액뿐 아니라 **한 번에 받는 양**(봉지·개수)도 함께 보세요 — 싸도 양이 많으면 남을 수 있어요."
            )
    return "\n".join(lines)


# ---- 답 -----------------------------------------------------------------------------------------------------------


def answer(kind: str, conds: dict, has_list: bool, food: str | None) -> tuple[str, list[str]]:
    from app.services.chat import consult

    keep = consult.status_lines(None, conds, [])   # 서비스에서 cond_state.lines 를 넘기면 그것을 쓴다
    if conds.get("_lines") is not None:
        keep = conds["_lines"]
    kept = f" 말씀하신 조건(**{' · '.join(keep)}**)은 그대로 둘게요." if keep and has_list else ""
    ask = "어떤 상품인지 **이름과 지금 표시된 가격·양(g·개수)**을 알려 주시면, 같은 식품끼리 같은 양 기준으로 견줘 드릴게요."
    if kind == "worth":
        md = (
            "할인율만으로는 싸다고 판단하기 어려워요. 할인 전 가격이 실제로 팔리던 값인지 저희가 확인하지 못하거든요. "
            "그래서 **지금 표시된 가격**을 같은 식품의 다른 상품과 같은 양 기준으로 견주는 게 더 확실해요."
        )
        md += (" 앞서 보여 드린 후보와 견줘 볼까요?" + kept) if has_list else " " + ask
        return md, (["100g당 가격 낮은 순으로", "이번에 낼 돈 기준으로"] if has_list else [])
    if kind == "shown_only":
        md = "괜찮아요. 할인 전 가격은 없어도 돼요 — **지금 표시된 가격**으로 견주면 충분해요."
        md += (" 보여 드린 후보도 모두 지금 표시된 가격 기준이에요." + kept) if has_list else " " + ask
        return md, (["이번에 낼 돈 기준으로"] if has_list else [])
    if kind == "history":
        md = (
            "과거 가격 기록이 없어서 **평소보다 내렸는지는 확인하지 못해요.** "
            "대신 지금 후보끼리 가격과 양을 견줘서 어느 쪽 부담이 작은지는 말씀드릴 수 있어요." + kept
        )
        return md, (["100g당 가격 낮은 순으로"] if has_list else [])
    if kind == "coupon":
        md = (
            "그럴 수 있어요. 다만 쿠폰은 계정과 구매 조건에 따라 적용 여부가 달라서 저희가 확인하지 못해요. "
            "결제 화면에 나온 **쿠폰 적용 후 금액**(배송비 포함인지도)을 알려 주시면 그 금액으로 다시 견줘 드릴게요."
            + kept
        )
        return md, []
    if kind == "wait":
        md = (
            "앞으로의 할인이나 가격 변동은 확인할 수 없어서, **기다리면 싸진다고 말씀드리기는 어려워요.** "
            "당장 필요하시면 지금 예산과 구성에 맞는지로 정하시고, 급하지 않으면 판매처에서 행사 여부를 확인한 뒤 정하셔도 돼요."
        )
        return md, []
    if kind == "hold":
        md = (
            "네, 다녀오세요. 확인하신 **결제 금액과 배송비**를 알려 주시면, 지금 고른 후보와 조건 그대로 이어서 견줘 드릴게요."
            + kept
        )
        return md, []
    if kind == "pay_first":
        md = (
            "알겠어요. 100g당 가격보다 **이번에 내는 금액**(상품가, 배송비가 확인된 건 배송비 포함)을 먼저 볼게요. "
            "배송비를 모르는 상품은 0원으로 치지 않고 따로 표시할게요."
        )
        return md + ("" if has_list else " " + ask), []
    if kind == "ship_split":
        md = "네, 배송비가 확인된 상품과 **배송비 미확인** 상품을 나눠서 보여 드릴게요."
        return md + ("" if has_list else " 아직 보여 드린 후보가 없어요. " + ask), []
    if kind == "total_budget":
        cap = consult.cap_of(conds)
        md = (
            f"네, 할인 여부와 관계없이 **배송비까지 {cap:,}원 이하**로 볼게요. "
            if cap
            else "네, 배송비까지 합친 금액으로 볼게요. "
        )
        if (u := conds.get("unit_cap")) and not u.get("who"):
            md += f"{u['per']}에는 **{u['label']}**로 따로 기억할게요. "
        md += "배송비가 확인되지 않은 상품은 예산 안이라고 단정하지 않고 따로 표시할게요."
        if has_list:
            return md, []
        # 2026-12-20 사용자: 찾아 달라는 손님에게 상품명·가격·중량을 가져오라고 하지 않는다 — 쉽게 답할 것 하나만
        return md + " 어떤 걸 찾으세요? '달달하고 쫀득한 간식'처럼 맛만 말씀하셔도 돼요.", ["달달하고 쫀득한 간식 찾아줘", "바삭한 간식 찾아줘"]
    if kind == "few":
        if not has_list:
            return "아직 보여 드린 후보가 없어요. " + ask, []
        md = (
            "후보가 적은 건 걸어 둔 조건 때문일 수 있어요. **100g당 가격**은 상품명에 양이 적힌 상품만 계산돼서, 그 기준으로 고르면 후보가 줄어요. "
            "이번에 낼 돈 기준으로 바꾸면 양을 모르는 상품도 함께 볼 수 있어요."
        )
        return md, ["이번에 낼 돈 기준으로", f"{food} 다시 찾아줘" if food else "가격 낮은 순으로"]
    return "", []


def split_cards(cards: list[dict]) -> tuple[list[dict], list[dict]]:
    """(배송비 확인·표시된 것, 배송비 미확인)."""
    known = [c for c in cards if c.get("shipping_status") in ("confirmed", "free_label", "fee_label")]
    return known, [c for c in cards if c not in known]


def pay_key(card: dict) -> tuple:
    known = card.get("shipping_status") in ("confirmed", "free_label", "fee_label")
    if card.get("shipping_status") == "confirmed" and card.get("total") is not None:
        amount = card["total"]
    elif card.get("shipping_status") == "fee_label":
        amount = (card.get("price") or 0) + (card.get("shipping_fee") or 0)
    else:
        amount = card.get("price") or 0
    return (not known, amount)


_DISC_TAIL = re.compile(
    r"\s*(?:근데|그런데|중에|중|에서)?\s*(?:지금\s*)?(?:할인|세일|특가)\s*(?:하는|중인|되는)\s*(?:거|것|건|상품)?\s*(?:있어|있나|있을까|있니|없어|있어요|있나요)?[?？.!~]*$"
)


def strip_discount(text: str) -> str | None:
    """'딸기 머랭 맛보고 싶은데 할인하는 거 있어?' → '딸기 머랭 맛보고 싶은데'. 식품 말이 남을 때만."""
    t = " ".join((text or "").split())
    m = _DISC_TAIL.search(t)
    if not m or m.start() == 0:
        return None
    rest = re.sub(
        r"(?:싶은데|싶은데요|하는데|인데)$",
        lambda x: "싶어" if x.group(0).startswith("싶") else "",
        t[: m.start()].strip(" ,."),
    )
    return rest if len(re.sub(r"[^가-힣A-Za-z]", "", rest)) >= 3 else None
