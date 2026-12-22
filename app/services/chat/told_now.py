"""조건을 **반대로 저장하던 말**을 바로 읽는다 (2026-12-21 처음 보는 네 세트 188차례 측정).

무엇이 잘못됐나 (말한 것과 반대로 적거나, 하지 말라는 일을 했다)
- '알레르기는 아니야'에 알레르기 안내를 하고 '알레르기가 있다고 하셨죠'라고 되풀이했다.
- '천 원 올려'에 예산이 1,000원이 됐다 — 올리고 내리는 금액은 지금 예산에 더하고 뺀 값으로 바꿔 읽는다.
- '비교 기록은 지우지 마'를 개인정보 삭제 요청으로 접수했다.
- '나중에 볼 주제로 남겨둬. 지금 조사하지는 마'에 바로 조사해 답했다.

원칙: 상품을 찾아 달라는 말이 함께 있으면 그 부탁이 먼저다. 여기서는 바뀐 조건만 짧게 확인하고 검색하지 않는다.
알레르기가 무엇인지는 묻지도 적지도 않는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_ASK = re.compile(
    r"추천|찾아|골라|보여|알려|비교|레시피|만드는|어때|어떤|뭐|뭘|무슨|어디|언제|얼마|왜|있어\s*\?|[?？]|(?:줘|주세요|줄래)\s*[.!~]*$"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


# ── 알레르기가 아니라는 말 ───────────────────────────────────────────────────────────────────────────────────────
def without_denial(text: str) -> str:
    """'우유는 맛이 싫어. 알레르기는 아니야.' → '우유는 맛이 싫어.' 남는 말이 없으면 원문 그대로."""
    from app.services.chat.domain import NOT_ALLERGY

    t = text or ""
    if not NOT_ALLERGY.search(t):
        return t
    rest = re.sub(r"\s*([.,!~])(?:\s*[.,!~])+", r"\1", NOT_ALLERGY.sub(" ", t))
    rest = " ".join(rest.split()).strip(" ,!~").lstrip(". ")
    return rest if len(re.sub(r"[^가-힣A-Za-z]", "", rest)) >= 3 else t


_WHO = r"(?P<who>친구|동생|언니|누나|오빠|형|남편|아내|엄마|아빠|어머니|아버지|아이|애|딸|아들|손님)"
_DISLIKE = re.compile(
    r"(?:" + _WHO + r"(?:는|은|이|가|분은)?\s*)?(?P<x>[가-힣]{1,8}?)(?:은|는|을|를|이|가|도)\s*"
    r"(?:맛이\s*|냄새가\s*|식감이\s*)?(?:별로\s*)?(?:안\s*(?:먹|좋아)|못\s*먹|싫|별로)"
)


def dislikes(text: str) -> list[tuple[str | None, str]]:
    """[(누구, 식품)] — 식품 이름으로 확인되는 것만. 말하는 손님 자신이면 누구는 None."""
    from app.services.chat import search_gate

    out = []
    for m in _DISLIKE.finditer(_t(text)):
        if search_gate.known_food(m["x"]) and (m["who"], m["x"]) not in out:
            out.append((m["who"], m["x"]))
    return out


# ── 올리고 내리는 예산 ───────────────────────────────────────────────────────────────────────────────────────────
_STEP = re.compile(
    r"(?P<n>\d[\d,]*(?:\.\d+)?)?\s*(?P<u>만|천)?\s*원\s*(?:만|정도|쯤)?\s*(?:만\s*)?(?:더\s*)?"
    r"(?P<way>올려|올리|올릴|늘려|늘리|늘릴|추가|보태|얹|더\s*(?:써|쓸|쓰|낼)|내려|내리|내릴|낮춰|낮추|낮출|줄여|줄이|줄일|깎)"
)
_DOWN = re.compile(r"내려|내리|내릴|낮|줄|깎")
_KO = {"일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}


def cap_now(state: dict, text: str) -> int | None:
    """지금 이야기하는 것의 예산 상한."""
    from app.services.chat import brief
    from app.services.chat.budget import parse_budget

    ts = ((state.get("tsnack") or {}).get("conds") or {}).get("cap")
    if ts and ("간식" in text or state.get("topic_now") in (None, "snack")):
        return int(ts)
    if (b := brief.active(state)) and (lim := brief.limit(b)) and lim.get("max"):
        return int(round(lim["max"] / 1.1)) if lim.get("soft") else int(lim["max"])
    got = parse_budget((state.get("buy_conds") or {}).get("budget") or "")
    if got and got.get("max"):
        return int(round(got["max"] / 1.1)) if got.get("soft") else int(got["max"])
    return None


def step(text: str) -> tuple[re.Match, int] | None:
    """'천 원 올려'·'이천 원 올리고'·'5천원 더 쓸 수 있어' → (찾은 자리, +1000). '만 오천까지 올려'는 아니다."""
    t = re.sub(r"(?<![가-힣\d])([일이삼사오육칠팔구])(만|천)(?=\s*원)", lambda m: f"{_KO[m[1]]}{m[2]}", text or "")
    m = _STEP.search(t)
    if not m or not (m["n"] or m["u"]):
        return None
    won = int(round(float((m["n"] or "1").replace(",", "")) * {"만": 10_000, "천": 1_000}.get(m["u"] or "", 1)))
    if not 100 <= won <= 1_000_000:
        return None
    return m, -won if _DOWN.search(m["way"]) else won


_WON = r"(?:\d[\d,.]*\s*(?:만|천)?|[일이삼사오육칠팔구]?\s*만(?:\s*[일이삼사오육칠팔구]?\s*천)?|[일이삼사오육칠팔구]?\s*천)(?:\s*\d\s*천)?\s*원"
# '방금 만 오천 원 이하로 건 것만 2만 원으로 풀고' — 앞 금액은 바꾸기 전 값이다
_FROM_TO = re.compile(
    rf"(?<![가-힣\d]){_WON}\s*(?:이하|이내|까지|안쪽|밑)?\S{{0,2}}\s*(?:(?:건|걸었던|한|했던|정한|말한|잡은)\s*(?:것|거|걸|조건|예산)\S{{0,2}}|이었던\s*\S{{1,4}}|에서)\s*"
    rf"(?P<new>{_WON}\S{{0,3}}\s*(?:이하\S{{0,2}}\s*)?(?:풀|바꿔|바꾸|바꿀|올려|올리|올릴|늘려|늘리|내려|내리|낮춰|낮추|변경|수정|해\s*줘|할게))"
)


def budget_step(text: str, state: dict) -> tuple[str, bool]:
    """(바꿔 읽은 문장, 지금 예산이 없어 물어야 하나). 예산보다 큰 금액('3만원 올려' ← 만 원)은 새 예산으로 읽도록 그대로 둔다."""
    if m := _FROM_TO.search(text or ""):
        head = text[: m.start()].rstrip()
        new = m["new"]
        if re.search(r"이하|이내|까지|안쪽|밑", m[0][: m.start("new") - m.start()]) and "이하" not in new:     # 상한을 바꾼 것이면 새 값도 상한
            new = re.sub(r"원\S{0,3}", "원 이하로", new, count=1)
        return f"{head}{'' if re.search(r'예산|금액', head) else ' 예산은'} {new}{text[m.end() :]}".strip(), False
    got = step(text)
    if not got or re.search(r"배송비\S{0,2}\s*\S{0,6}\s*(?:올|내)", text):
        return text, False
    m, diff = got
    cur = cap_now(state, text)
    if cur is None:
        return text, True
    if abs(diff) > cur or cur + diff < 1_000:
        return text, False
    way = m["way"] if not m["way"].startswith(("추가", "보태", "얹", "더")) else "올려"
    head, tail = m.string[: m.start()].rstrip(), m.string[m.end() :]
    if way != m["way"]:
        tail = re.sub(r"^[가-힣]*(?:\s*수\s*있[가-힣]*|\s*(?:돼|되|괜찮)[가-힣]*)?", " 줘", tail, count=1)
    if not re.search(r"예산|가격|금액", head):
        head = f"{head} 예산은".strip()
    return f"{head} {cur + diff:,}원까지 {way}{tail}", False


NO_BASE = "아직 정해 둔 예산이 없어서 올리거나 내릴 기준을 모르겠어요. **얼마까지** 쓰실지 금액으로 말씀해 주시면 그 안에서 볼게요."


# ── 지우지 말라 · 나중에 ─────────────────────────────────────────────────────────────────────────────────────────
_KEEP = re.compile(
    r"(?:비교|후보|목록|기록)\S{0,3}\s*.{0,8}?(?:지우|없애|삭제하|버리)지\s*(?:는\s*)?(?:마|말)"
    r"|(?:더\s*)?찾지\s*(?:는\s*)?(?:마|말)\S*\s.{0,20}(?:기록|후보|목록)\S{0,3}\s*(?:만\s*)?(?:남겨|놔|둬)"
)
_LATER = re.compile(r"(?:나중에|다음에|이따가?)\s*.{0,14}(?:남겨|적어|기억해|보류|미뤄|미루|두자|둬|놔)")
_NOT_NOW = re.compile(
    r"지금(?:은|\s*당장은?)?\s*.{0,6}(?:조사하|검색하|찾|알아보|확인하)지\s*(?:는\s*)?(?:마|말|않아도)"
)


def later(text: str, names: dict[str, str]) -> dict | None:
    """'○○ 이유는 나중에 볼 주제로 남겨둬. 지금 조사하지는 마' → {'name','goal'}."""
    from app.services.chat import trend_facts

    t = _t(text)
    if not (_LATER.search(t) or _NOT_NOW.search(t)):
        return None
    flat = trend_facts.flat(t)
    name = next((names[k] for k in sorted(names, key=len, reverse=True) if k and k in flat), None)
    if not name:
        return None
    return {"name": name, "goal": "왜 뜨는지" if re.search(r"이유|왜|뜨|늘어|관심|유행", t) else "살펴보기"}


# ── 이미 산 것 · 따로 담겨 있으면 괜찮은 것 (2026-12-22) ─────────────────────────────────────────────────────────
_BOUGHT = re.compile(
    r"(?P<x>[가-힣]{1,10}?)(?:은|는|이|을|를|도)?\s+(?:이미|벌써|어제|아까|미리)\s*(?:(?P<n>\d+(?:\.\d+)?\s*(?:kg|g|킬로|개|봉|팩|박스|병|모))\S?\s*)?"
    r"(?:주문|구매|사|샀|시켰)(?:했|해\s*(?:뒀|놨|놓)|\s*(?:뒀|놨|놓았|두었)|어|는|지|으)?[가-힣]*\s*[.,!~]*"
)
_AFTER_BUY = re.compile(r"환불|취소|반품|교환|언제\s*(?:와|오|도착)|배송|보관|[?？]")
_OK_IF = re.compile(
    r"(?P<x>[가-힣]{1,8}?)(?:은|는|이|가|을|를|도)\s*(?:별로\s*)?(?:싫|안\s*(?:먹|좋아)|못\s*먹|빼고\s*싶).{0,24}?"
    r"(?:별도|따로|빼기\s*쉬|골라내|덜어내|나눠\s*담).{0,24}?(?:괜찮|상관\s*없|(?:돼|된대|되거든)(?![가-힣]))"
)


def bought(text: str) -> dict | None:
    """'절임배추는 이미 20kg 주문했어' → {'item','amount','rest'}. 주문 상태를 묻는 말이면 None."""
    from app.services.chat import search_gate

    t = _t(text)
    m = _BOUGHT.search(t) if len(t) <= 120 and not _AFTER_BUY.search(t) else None
    if not m or not search_gate.known_food(m["x"]):
        return None
    rest = " ".join((t[: m.start()] + " " + t[m.end() :]).split()).strip(" ,.")
    return {"item": m["x"], "amount": m["n"], "rest": rest if len(re.sub(r"[^가-힣]", "", rest)) >= 3 else ""}


def keep_bought(got: dict, state: dict) -> dict:
    c = dict(state.get("buy_conds") or {})
    said = " ".join(x for x in (got["item"], got["amount"]) if x)
    c["bought"] = [*[x for x in c.get("bought") or [] if x.split()[0] != got["item"]], said]
    return dict(state, buy_conds=c)


def bought_md(got: dict) -> str:
    said = " ".join(x for x in (got["item"], got["amount"]) if x)
    return f"**{said}**{'은' if _bat(got['amount'] or got['item']) else '는'} 이미 사신 것으로 적어 두고 다시 권하지 않을게요."


def _bat(w: str) -> bool:
    c = w[-1:]
    return c in "gGlL" or bool(c and "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28)


def ok_if(text: str) -> str | None:
    """'버섯은 싫어하는 사람이 있어. 별도 포장이라 빼기 쉬우면 괜찮대' → '버섯'. 아예 빼 달라는 말이 아니다."""
    from app.services.chat import search_gate

    m = _OK_IF.search(_t(text))
    return m["x"] if m and search_gate.known_food(m["x"]) else None


def read(text: str, state: dict, said: str, names: dict[str, str]) -> dict | None:
    """said: 알레르기 말을 떼기 전의 원문. 검색 없이 짧게 확인할 말이면 {'kind', …}."""
    from app.services.chat.domain import NOT_ALLERGY

    t = _t(text)
    if not t or len(t) > 120:
        return None
    if (x := ok_if(t)) and not re.search(r"추천|찾아|골라|알레르기", t):
        return {"kind": "ok_if", "food": x}
    if got := later(t, names):
        return dict(got, kind="later")
    if _KEEP.search(t) and not re.search(r"개인\s*정보|(?:내|제)\s*(?:기록|정보)|추천해|찾아\s*줘", t):
        return {"kind": "keep", "undo": bool(re.search(r"취소|해제", t))}
    if NOT_ALLERGY.search(said or "") and (not _ASK.search(t) or NOT_ALLERGY.search(t)):
        if NOT_ALLERGY.search(t) and _ASK.search(NOT_ALLERGY.sub(" ", t)):
            return None
        return {"kind": "taste_only", "foods": dislikes(t)}
    c = state.get("buy_conds") or {}
    if c.get("no_microwave") and re.search(r"전자\s*레인지|렌지", t) and not _ASK.search(t):
        return {"kind": "no_microwave", "cold": bool(c.get("cold"))}
    return None


def remember(got: dict, state: dict) -> dict:
    c = dict(state.get("buy_conds") or {})
    if got["kind"] == "taste_only":
        for who, food in got["foods"]:
            if who:
                box = dict(c.get("avoid_of") or {})
                box[who] = [*[x for x in box.get(who) or [] if x != food], food]
                c["avoid_of"] = box
            else:
                c["avoid"] = [*[x for x in c.get("avoid") or [] if x != food], food]
        return dict(state, buy_conds=c)
    if got["kind"] == "ok_if":
        c["ok_if"] = [*[x for x in c.get("ok_if") or [] if x != got["food"]], got["food"]]
        c["avoid"] = [x for x in c.get("avoid") or [] if x != got["food"]]
        return dict(state, buy_conds={k: v for k, v in c.items() if v or k != "avoid"})
    if got["kind"] == "later":
        row = {"name": got["name"], "goal": got["goal"]}
        return dict(state, later=[*[x for x in state.get("later") or [] if x != row], row][-5:])
    return state


def answer(got: dict, n_cards: int) -> str:
    kind = got["kind"]
    if kind == "ok_if":
        md = f"네, **{got['food']}** 든 것을 아예 빼지는 않고, **따로 담겨 있어 빼기 쉬우면 괜찮은 것**으로 볼게요. "
        md += "따로 포장됐는지는 상품명만으로 알 수 없어서 **판매처의 구성 안내에서 확인이 필요해요.**"
        return md + (f" 보던 후보 {n_cards}개는 그대로 두었어요." if n_cards else "")
    if kind == "later":
        what = f"**{got['name']}**" + (" 왜 뜨는지" if got["goal"] == "왜 뜨는지" else "")
        return f"네, {what}는 **나중에 볼 것**으로 남겨 둘게요. 지금은 찾아보지 않았어요."
    if kind == "keep":
        md = "네, 지우지 않아요."
        if n_cards:
            md += f" 보던 후보 {n_cards}개는 이 대화에 그대로 있어요."
        md += " 새로 찾지도 않았어요."
        return md + (" 우선으로 정한 상품은 없는 상태로 볼게요. 주문한 것도 없어요." if got.get("undo") else "")
    if kind == "taste_only":
        if not got["foods"]:
            return "네, 알레르기는 아닌 걸로 볼게요. 찾으시는 식품이나 맛을 말씀해 주시면 이어서 볼게요."
        rows = [f"{who}분은 **{food}** 빼기" if who else f"**{food}** 빼기" for who, food in got["foods"]]
        md = f"네, 알레르기가 아니라 **입맛**으로 볼게요. {' · '.join(rows)}로 적어 두었어요. "
        if all(who for who, _ in got["foods"]):
            return md + "손님 몫에서는 빼지 않아요. 나눠 드실 것을 고를 때는 빼 달라고 말씀해 주세요."
        return md + "상품명에 적힌 것만 가려낼 수 있으니 원재료는 판매처에서 확인해 주세요."
    head = "네, **전자레인지 없이** 드실 수 있는 쪽으로 볼게요."
    if got["cold"]:
        head = "네, **전자레인지 없이, 데우지 않고** 드실 수 있는 쪽으로 볼게요."
    return (
        head + " 그대로 먹어도 되는지는 제품마다 달라서 판매처의 조리·보관 방법을 확인해 주세요. 어떤 식품으로 볼까요?"
    )
