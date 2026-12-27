"""'간식 추천해줘'에 여러 종류를 함께 보여 주고, 앞서 말한 조건을 지키며 이어 간다 (2026-12-24 실제 상품 확인).

'간식'이라는 낱말로만 찾으면 소시지와 핫도그만 나왔다. 그래서 과자·견과·떡처럼 종류를 나눠 찾는다 (shop_ask '넓은간식').
- 앞에서 빼 달라고 한 종류('견과류는 빼줘')는 제안하지 않고, 다른 종류의 상품 이름에 있어도 뺀다.
- 상품을 아직 찾지 않았을 때 말한 예산('예산은 만원이야')은 이 찾기에 쓴다. 다른 식품을 찾을 때 쓴 예산은 가져오지 않는다.
- 보여 준 뒤의 '만원으로 줄여줘'·'과자로 할래'·'다른 종류는 없어?'를 이어받는다. AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services.chat import shop_ask, snack_talk
from app.services.chat.budget import parse_budget, strip_budget

GROUP = "넓은간식"
WIDE = (GROUP, "치즈")      # 종류를 나눠 보여 주고 예산·고른 종류를 이어받는 묶음 (치즈: cheese_shelf.py, 2026-12-27)
# 첫 검색(10개)에 예산 안 상품이 없을 때 한 번 더 찾는 말 — 묶음 상품이 앞을 차지해 싼 것이 안 보였다
MORE = {"과자": "쌀과자", "견과": "아몬드", "떡": "인절미", "말린 과일": "건조 망고"}
_OTHER = re.compile(
    r"^(?:그럼|그러면|혹시|이거\s*말고)?\s*(?:다른|또\s*다른)\s*(?:종류|간식|치즈)(?:은|는|도|로|를|을)?\s*(?:더\s*)?"
    r"(?:없\S{0,3}|있\S{0,3}|보여\s*\S{1,3}|추천\S{0,3}(?:\s*\S{1,3})?|찾아\s*\S{1,3})?[\s?.!~]*$"
)
_PICK_TAIL = (
    r"(?:류)?\s*(?:쪽)?(?:이|가|으로|로|만|을|를)?\s*(?:좋겠\S{1,3}|좋아\S?|할\s*(?:래|게)\S?|할까\S?|해\s*(?:줘|주세요)|"
    r"(?:좀\s*)?(?:더\s*)?(?:보여|찾아|추천해|골라)\s*(?:줘|주세요|줄래\S?))[\s.!?~]*$"
)
_LEAVE_OUT = re.compile(rf"^(?:그럼|그러면|음)?\s*{snack_talk.NO_PHRASE.pattern}(?:\s*(?:줘|주세요|줄래\S?))?[\s.!?~]*$")
_BACK = re.compile(  # '약과는 괜찮아'·'과자는 다시 넣어 줘'
    r"^(?:그럼|그러면|음|아|아니)?\s*(?P<k>[가-힣]{1,5}?)(?:은|는|도)?\s*(?:다시\s*)?"
    r"(?:괜찮\S{0,4}|상관\s*없\S{0,3}|먹어도\s*(?:돼|괜찮)\S{0,2}|넣어\s*(?:도\s*(?:돼|괜찮)\S{0,2}|줘|주세요))[\s.!?~]*$"
)
_LEFT_OUT = " 종류는 빼고 찾았어요. 상품명만 본 것이라 원재료에 들었는지는 판매처에서 확인해 주세요."
_MONEY_ONLY = re.compile(
    r"^(?:그럼|그러면|음|아니)?\s*(?:이하|이내|까지|안쪽|안|정도|선)?(?:으?로|에서)?\s*(?:만)?\s*"
    r"(?:줄[여이]\S*|낮[춰추]\S*|내[려리]\S*|올[려리]\S*|늘[려리]\S*|바[꿔꾸]\S*|해|찾아|보여|골라)?\s*(?:줘|주세요|줄래)?\S?[\s.!?~]*$"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _cap(text: str) -> dict | None:
    """말한 금액을 상한으로 읽는다 ('만원으로'·'예산은 만원이야' → 1만원 이하)."""
    b = parse_budget(text)
    if not b or b.get("none") or not b.get("max"):
        return None
    return parse_budget(b["label"].replace(" 정도", " 이하")) or b


def told(state: dict | None) -> tuple[list[str], dict | None]:
    """이 대화에서 빼 달라고 한 종류와, 아직 다른 식품에 쓰지 않은 예산."""
    s = state or {}
    no = ["견과"] if s.get("check_label") else []  # 알레르기를 말한 대화 — 견과는 권하지 않는다
    for turn in s.get("turns") or []:
        got = snack_talk.follow((turn or {}).get("text") or "")
        no = [k for k in [*no, *(got.get("no") or [])] if k not in (got.get("no_off") or [])]
    cap = None
    for turn in reversed(s.get("turns") or []):
        if str((turn or {}).get("stage") or "").startswith("shopping"):
            break
        b = parse_budget((turn or {}).get("text") or "")
        if b:
            cap = b if b.get("none") else _cap(turn["text"])  # '예산 상관없어'도 가장 나중 말이면 지킨다
            break
    return list(dict.fromkeys(no)), cap


def settle(plan: dict | None, state: dict | None, budget: dict | None = None, also: list[str] | None = None, back: list[str] | None = None) -> dict | None:
    """넓은 간식 계획에 앞서 말한 조건을 더한다. 다른 묶음은 그대로."""
    if not plan or plan["group"] not in WIDE:
        return plan
    from app.services.commerce import wheat_free

    out = ((state or {}).get("buy_conds") or {}).get("out") or []
    if plan["group"] == GROUP and any(w in wheat_free.WORDS for w in out):  # 글루텐을 뺀 대화는 '글루텐프리 과자'로 찾는 길이 안내까지 맡는다
        return None
    no, cap = told(state)
    no = [k for k in dict.fromkeys([*no, *(also or [])]) if k not in (back or [])]
    rows = [r for r in [*plan["rows"], *plan["more"]] if not snack_talk.kind_hit(r["name"], no)]
    if not rows:
        return None
    budget = budget or plan["budget"] or cap
    budget = None if (budget or {}).get("none") else budget
    old = [plan["budget"]["label"]] if plan["budget"] else []
    conds = ([budget["label"]] if budget else []) + [c for c in plan["conds"] if c not in old]
    notes = [x for x in plan["notes"] if not x.endswith(_LEFT_OUT)]  # 이미 한 번 다듬은 계획이면 같은 안내가 두 번 붙었다
    if no:
        notes.append("·".join(no) + _LEFT_OUT)
    n = shop_ask.SHOW
    return dict(plan, rows=rows[:n], more=rows[n:], budget=budget, conds=conds, no=no, notes=notes)


def last(state: dict | None) -> dict | None:
    """바로 앞에서 여러 간식을 보여 주었으면 그때의 계획."""
    s = state or {}
    if str(((s.get("turns") or [{}])[-1] or {}).get("stage") or "") != "shop_broad" or not s.get("broad_q"):
        return None
    plan = shop_ask.without(shop_ask.broad(s["broad_q"]))
    plan = settle(plan, s, told(s)[1]) if plan and plan["group"] in WIDE else None  # 가장 나중에 말한 예산이 먼저
    return only(_as_shown(plan, s.get("broad_shown")), s.get("broad_only")) if plan else None


def _as_shown(plan: dict, names: list[str] | None) -> dict:
    """바로 앞에서 보여 준 종류와 차례대로 — 다시 넣은 약과가 '다른 종류는 없어?'에 또 나왔다."""
    every = {r["name"]: r for r in [*plan["rows"], *plan["more"]]}
    rows = [every[n] for n in names or [] if n in every]
    return dict(plan, rows=rows, more=[r for r in every.values() if r not in rows]) if rows else plan


def only(plan: dict, name: str | None) -> dict:
    """한 종류만 남긴 계획. 이름이 없거나 뺀 종류면 그대로."""
    rows = [*plan["rows"], *plan["more"]]
    one = [r for r in rows if r["name"] == name]
    rest = [r for r in [*plan["more"], *plan["rows"]] if r["name"] != name]  # '다른 종류는?'에는 아직 안 보인 종류부터
    return dict(plan, rows=one, more=rest, only=name) if one else plan


def _back(text: str, state: dict | None) -> list[str]:
    """지금 빼고 있는 종류를 다시 넣어도 된다는 말이면 그 종류들."""
    m = _BACK.match(text)
    if not m:
        return []
    no, kind = told(state)[0], snack_talk.kind_of(m["k"])
    if kind not in no or (kind == "견과" and (state or {}).get("check_label")):
        return []
    return [k for k in ([kind, "약과"] if kind == "과자" else [kind]) if k in no]


def first(plan: dict, kinds: list[str]) -> dict:
    """다시 넣은 종류를 맨 앞에 보인다."""
    rows = sorted([*plan["rows"], *plan["more"]], key=lambda r: r["name"] not in kinds)
    return dict(plan, rows=rows[: shop_ask.SHOW], more=rows[shop_ask.SHOW :], back=kinds)


def _only_left_out(state: dict | None) -> bool:
    """'과자는 빼줘'만 말하고 맛은 아직 고르지 않은 때 — '만원 이하 간식 추천해줘'가 맛으로 찾는 길로 가 예산을 잃었다."""
    s = state or {}
    conds = (s.get("tsnack") or {}).get("conds") or {}
    stage = str(((s.get("turns") or [{}])[-1] or {}).get("stage") or "")
    return stage == "trend_snack_open" and bool(conds.get("no")) and not [k for k, v in conds.items() if v and k not in ("open", "no")]


def follow(text: str, state: dict | None) -> dict | None:
    """{'plan': 다시 찾을 계획} · {'ask': 한 종류를 찾는 말} · None."""
    t = _t(text)
    if t and _only_left_out(state) and (plan := shop_ask.without(shop_ask.broad(t))) and plan["group"] == GROUP:
        return {"plan": plan, "q": t[:80]} if (plan := settle(plan, state)) else None
    if not t or len(t) > 40 or (plan := last(state)) is None:
        return None
    if (free := parse_budget(t)) and free.get("none"):
        return {"plan": only(settle(plan, state, free), plan.get("only"))}
    if cap := _cap(t):
        rest = re.sub(r"(?:예산|가격)(?:은|을|만)?", " ", strip_budget(t))
        if rest.strip() == t or _MONEY_ONLY.match(rest.strip()):
            return {"plan": only(settle(plan, state, cap), plan.get("only"))}
    if back := _back(t, state):  # 뺀 종류를 다시 넣는 말 — '약과 괜찮아'를 상품 이름으로 찾았다
        whole = shop_ask.without(shop_ask.broad(state["broad_q"]))
        plan = settle(whole, state, plan["budget"], back=back)
        return {"plan": first(plan, back)} if plan else None
    if _LEAVE_OUT.match(t):  # '과자는 빼줘' — 이름에 '과자'가 없는 홈런볼이 남았다. 뺀 종류 대신 다음 종류를 보인다
        left = settle(plan, state, plan["budget"], also=snack_talk.follow(t).get("no"))
        return {"plan": only(left, plan.get("only"))} if left else None
    if _OTHER.match(t):
        rows = plan["more"]
        n = shop_ask.SHOW
        return {"plan": dict(plan, rows=rows[:n], more=[*rows[n:], *plan["rows"]], only=None)} if rows else None
    for r in [*plan["rows"], *plan["more"]]:
        if re.match(rf"^(?:그럼|그러면|음)?\s*(?:{re.escape(r['name'])}|{re.escape(r['query'])}){_PICK_TAIL}", t):
            if plan["budget"]:  # 방금 보여 준 예산 안 상품이 사라지지 않게 같은 기준으로 그 종류만 다시 찾는다
                return {"plan": only(plan, r["name"])}
            return {"ask": ask_for(r) if plan["group"] == GROUP else f"{r['query']} 추천해 줘"}
    return None


def ask_for(row: dict) -> str:
    """한 종류만 찾는 말."""
    return f"{'견과류' if row['name'] == '견과' else row['name']} 추천해 줘"


def allowed(title: str, plan: dict) -> bool:
    return not snack_talk.kind_hit(title, plan.get("no"))


def more_query(row: dict, plan: dict, items: list[dict]) -> str | None:
    """예산 때문에 한 종류가 비었을 때만 더 찾을 말. 종류에 맞는 상품이 아예 없으면 더 찾지 않는다."""
    if plan["group"] != GROUP or not plan["budget"]:
        return None
    if plan.get("only"):  # 한 종류만 고른 뒤에는 고를 것을 넉넉히
        return MORE.get(row["name"])
    free = shop_ask.keep(items, row, dict(plan, budget=None))[0]
    return MORE.get(row["name"]) if free and not shop_ask.keep(items, row, plan)[0] else None
