"""한 대화의 여러 주제 — 간식 찾기 · 식품 비교 · 검색 이유 조사 · 요리 준비 — 의 조건을 섞지 않는다 (2026-12-21 사용자 PDF '주제 전환').

무엇이 잘못됐나: 구매 조건(state['buy_conds'])이 대화에 하나뿐이라, 간식에 말한 '배송비까지 만 원'이 스테이크 준비의 조건으로 나왔다.
'지금 열린 주제들을 정리해 줘'에는 스테이크 재료판만 보였고, '아까 간식으로 돌아가자'는 '차이'를 검색했다.

- 간식과 요리는 저마다의 구매 조건을 갖는다. 주제가 바뀌면 앞 주제 조건을 접어 두고(topic_conds) 새 주제 것을 편다.
  로그인·쿠폰·배송지처럼 사람에 대한 조건(SHARED)은 함께 간다.
- 그 밖의 상품 찾기는 예전처럼 지금 주제의 조건을 쓴다 (주제를 새로 만들지 않는다).
- 정리·예산 질문·돌아가기는 검색하지 않고 주제별로 답한다. 말하지 않은 예산은 '미정'이다.
AI 호출 없음.
"""

from __future__ import annotations

import re
from contextvars import ContextVar

SHARED = ("no_member", "no_coupon", "places")
# 이번 말을 읽기 전의 구매 조건 — 주제가 바뀐 차례에 앞 주제로 돌려놓을 값
BEFORE: ContextVar[dict | None] = ContextVar("topic_conds_before", default=None)

_DISH_STAGES = ("recipe", "dish_", "cooking", "shortage")


def of_stage(stage: str | None) -> str | None:
    s = str(stage or "")
    if s.startswith("trend_snack"):
        return "snack"
    if s.startswith(_DISH_STAGES) and s not in ("dish_ideas", "recipe_unclear"):
        return "dish"
    return None


def move(state: dict, topic: str | None, text: str = "") -> dict:
    """주제를 바꾼 새 state — 앞 주제의 구매 조건은 접어 두고 새 주제 것을 편다."""
    cur = (state or {}).get("topic_now")
    if not topic or topic == cur:
        return state
    if cur is None:  # 첫 주제 — 이미 말한 조건은 이 주제의 것
        return dict(state, topic_now=topic)
    from app.services.chat import cond_state

    now = dict(state.get("buy_conds") or {})
    before = BEFORE.get()
    box = dict(state.get("topic_conds") or {})
    box[cur] = dict(now if before is None else before)
    new = {**{k: now[k] for k in SHARED if now.get(k)}, **(box.pop(topic, None) or {})}
    out = dict(state, topic_now=topic, topic_conds=box, buy_conds=new)
    return cond_state.remember(out, text) if text else out


def after_turn(state: dict, text: str, stage: str) -> dict:
    """차례를 적을 때(_log_turn) — 이 답이 어느 주제였는지로 옮긴다."""
    return move(state, of_stage(stage), text)


def conds_of(state: dict, topic: str) -> dict:
    if (state or {}).get("topic_now") in (None, topic):
        return dict((state or {}).get("buy_conds") or {})
    return dict(((state or {}).get("topic_conds") or {}).get(topic) or {})


# ── 읽기 ───────────────────────────────────────────────────────────────────────────────────────────────────────────
_LIST = re.compile(r"(?:열린|나눈|얘기한|이야기한|지금까지)?\s*주제\S{0,3}\s*.{0,16}(?:정리|요약|알려|뭐|보여)|(?:열린|보류한)\s*주제")
_ONLY = re.compile(
    r"예산\S{0,3}\s*(?:은|는|을|를)?\s*(\S{1,8}?)(?:에|에게|한테|용으로|용)\s*만\s*(?:적용|쓰|써|해당|해)"
)
_HOW_MUCH = re.compile(r"(?:배송비|택배비)\S{0,2}\s*포함\S{0,3}\s*(?:금액|총액)\S{0,2}\s*(?:얼마|몇)|예산\S{0,3}\s*(?:이|은|을)?\s*.{0,8}(?:얼마|몇|뭐|뭐라)")
_BACK = re.compile(
    r"(?:아까\s*)?(?P<to>\S{1,10}?)\s*(?:얘기|이야기|쪽|찾기)?\s*(?:으로|로)\s*(?:다시\s*)?"
    r"(?:돌아가|돌아갈|넘어가|가자|가\s*줘|이어\s*(?:가|갈|서|줘|주|하))"
)
# '간식 쪽 예산만 이천 원 올리고 다시 스테이크로 이어가' — 돌아가기 앞 절의 예산 바꾸기 (2026-12-21 저녁)
_FIRST_END = re.compile(r"(?:고|며|서|한\s*다음에?|한\s*뒤에?)\s*(?:다시\s*|이제\s*|그리고\s*)?$")
_NEW = re.compile(r"\d|찾아|추천|이하|이내|까지\s*(?:해|찾)")


def read(text: str, state: dict) -> dict | None:
    """{'kind': list | only | how_much | back, …}. 주제가 하나도 없으면 None (예전 길)."""
    t = " ".join((text or "").split())
    if not 4 <= len(t) <= 80:
        return None
    if _sets_dish(t, state):
        return {"kind": "set_dish"}
    if _LIST.search(t) and not re.search(r"남겨|바꾸지", t):
        return {"kind": "list"} if open_topics(state) else None
    if (m := _ONLY.search(t)) and not re.search(r"\d", t):
        return {"kind": "only"} if _find(m[1], state) else None
    if _HOW_MUCH.search(t) and not _NEW.search(t):
        rows = [x for x in budgets(state) if x["budget"]]
        return {"kind": "how_much"} if rows else None
    if (m := _BACK.search(t)) and (key := _find(m["to"], state)) and key in ("snack", "dish"):
        if key == "snack" and not re.search(r"간식", m["to"]):
            return None
        got = {"kind": "back", "to": key}
        if fb := first_budget(t[: m.start()], key, state):
            got["first"] = fb
        return got
    return None


def first_budget(head: str, to: str, state: dict) -> dict | None:
    """돌아가기 앞 절에서 바꾼 예산 — {'topic', 'max', 'label'}. 어느 주제의 예산인지 모르면 None (바꾸지 않는다).

    주제 이름(간식·요리 이름)을 말했으면 그 주제, 말하지 않았으면 지금 떠나는 주제의 예산이다.
    """
    from app.services.chat import budget

    h = head.strip()
    if not h or not _FIRST_END.search(h) or not re.search(r"예산|가격|금액|원", h):
        return None
    b = budget.parse_budget(h)
    if not b or not b.get("max") or b.get("none"):
        return None
    if "간식" in h and (state.get("tsnack") or {}).get("conds"):
        topic = "snack"
    elif (dish := _dish(state)) and (re.search(r"요리|레시피|고기|재료", h) or any(len(w) >= 2 and w in h for w in dish.split())):
        topic = "dish"
    elif (now := state.get("topic_now")) in ("snack", "dish") and now != to:
        topic = now
    else:
        return None
    cap = round(b["max"] / 1.1) if b.get("soft") else int(b["max"])   # '만 2천 원으로'는 12,000원 (조금 넘는 폭은 넣지 않는다)
    return {"topic": topic, "max": cap, "label": b["label"].replace(" 정도", " 이하")}


def _sets_dish(t: str, state: dict) -> bool:
    """간식과 요리를 함께 열어 둔 채 '고기 예산은 3만원이야' — 요리의 예산이다 (간식 예산을 덮어쓰지 않는다)."""
    from app.services.chat import budget

    if not (state.get("tsnack") or {}).get("conds") or not _dish(state) or "간식" in t:
        return False
    b = budget.parse_budget(t)
    if not b or not b.get("max") or len(t) > 40 or re.search(r"찾아|추천|보여|골라", t):
        return False
    named = re.search(r"고기|재료|요리|레시피", t) or any(len(w) >= 2 and w in t for w in _dish(state).split())
    last = str(((state.get("turns") or [{}])[-1] or {}).get("stage") or "")
    return bool(named) or (state.get("topic_now") == "dish" and of_stage(last) == "dish")


def set_dish_budget(state: dict, text: str) -> dict:
    """이번 말의 예산을 요리 쪽에만 적는다. 부르기 전에 읽힌 값(cond_state.remember)은 앞 주제로 새지 않게 돌려놓는다."""
    if state.get("topic_now") != "dish":
        return move(state, "dish", text)
    return state  # 이미 요리 이야기 중 — 차례 처음에 읽어 둔 값이 그대로 이 요리의 예산이다


_RELEASE = re.compile(
    r"(?P<w>[가-힣A-Za-z]{1,8}?)(?:이|가|을|를|은|는)?\s*(?:전부|전체|모두|다|아예|무조건)?\S{0,2}\s*(?:싫|빼|제외)\S{0,4}\s*"
    r"(?:(?:건|것|게|거|뜻|말|얘기)\S{0,2}\s*)아니"
)


def released(text: str, excluded: list[str]) -> str | None:
    """'젤리가 다 싫다는 말은 아니야' → 앞에서 뺀 '젤리'. 뺀 적 없는 말이면 None."""
    m = _RELEASE.search(" ".join((text or "").split()))
    return next((w for w in excluded if m and w == m["w"]), None)


def _dish(state: dict) -> str | None:
    from app.services.chat import dish_ctx

    return (dish_ctx.current(state or {}) or {}).get("dish")


def choosing(state: dict) -> str | None:
    """어떤 요리로 할지 고르는 중인 요리 종류 — '스테이크 레시피'에 후보만 보인 뒤 (AI 추천 레시피가 없을 때, 2026-12-21 밤)."""
    p = (state or {}).get("pending") or {}
    words = [w for w in p.get("words") or [] if re.fullmatch(r"[가-힣]{2,}", w)]
    return words[-1] if p.get("type") == "choose_recipe" and p.get("options") and words else None


def _find(word: str, state: dict) -> str | None:
    dish = _dish(state) or choosing(state)
    if "간식" in word and (state.get("tsnack") or {}).get("conds"):
        return "snack"
    w = re.sub(r"\s", "", word)
    if dish and len(w) >= 2 and (w in dish.replace(" ", "") or w in ("요리", "레시피")):
        return "dish"
    return None


# ── 정리 ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def _snack_budget(conds: dict) -> str | None:
    from app.services.chat import trend_snack

    return f"배송비 포함 {trend_snack.cap_label(conds['cap'])} 이하" if conds.get("cap") else None


def _buy_budget(conds: dict) -> str | None:
    if not conds.get("budget"):
        return None
    return ("배송비 포함 " if conds.get("with_ship") else "") + str(conds["budget"])


def budgets(state: dict) -> list[dict]:
    """주제마다 예산 — [{'key','name','budget'}] (말하지 않았으면 None)."""
    out = []
    sn = (state.get("tsnack") or {}).get("conds") or {}
    if sn:
        out.append({"key": "snack", "name": "간식", "budget": _snack_budget(sn)})
    if dish := _dish(state):
        out.append({"key": "dish", "name": dish, "budget": _buy_budget(conds_of(state, "dish"))})
    return out


def open_topics(state: dict) -> list[dict]:
    """[{'key','name','lines'}] — 이 대화에서 아직 이어 갈 수 있는 주제."""
    from app.services.chat import dish_ctx, trend_snack
    from app.services.recipe_chat import meat_plan

    out = []
    sn = (state.get("tsnack") or {}).get("conds") or {}
    if sn:
        line = trend_snack.cond_line(sn)
        out.append({"key": "snack", "name": "간식 찾기", "lines": [line.removeprefix("간식 · ")]})
    cmp = state.get("fcmp") or {}
    if cmp.get("a") and cmp.get("b"):
        out.append(
            {
                "key": "compare",
                "name": f"{cmp['a']}·{cmp['b']} 비교",
                "lines": [f"쓰임: {cmp['use']}" if cmp.get("use") else "차이만 봤어요"],
            }
        )
    why = state.get("twhy") or {}
    if why.get("kw"):
        out.append(
            {
                "key": "why",
                "name": f"{why['kw']} 조사",
                "lines": [
                    "검색이 늘어난 이유는 확인하지 못했어요"
                    + (" · 상품은 보여 드리지 않기" if why.get("quiet") else "")
                ],
            }
        )
    if ctx := dish_ctx.current(state):
        rf = state.get("recipe_facts") or {}
        n = state.get("servings") or ctx.get("servings") or ctx.get("recipe_servings")
        serv = f"{n}인분" if isinstance(n, int) else str(n) if n else "인분 미정"
        rows = [serv, f"예산 {_buy_budget(conds_of(state, 'dish')) or '미정'}"]
        extra = [x.removeprefix("- ").replace("**", "") for x in meat_plan.summary_lines(rf)]
        out.append({"key": "dish", "name": f"{ctx['dish']} 준비", "lines": rows + extra})
    for x in state.get("later") or []:
        out.append({"key": "later", "name": f"{x['name']} (나중에 볼 것)", "lines": [f"{x['goal']} · 아직 찾아보지 않았어요"]})
    return out


def list_md(state: dict) -> str:
    rows = open_topics(state)
    return "지금 열린 주제예요. 조건은 주제마다 따로 두고 있어요.\n" + "\n".join(
        f"- **{x['name']}**: {' · '.join(x['lines'])}" for x in rows
    )


def budget_md(state: dict, head: str = "") -> str:
    rows = budgets(state)
    body = "\n".join(f"- **{x['name']}**: {x['budget'] or '예산 미정'}" for x in rows)
    return (head + "\n" if head else "") + body


def answer(got: dict, state: dict) -> str:
    if got["kind"] == "list":
        return list_md(state)
    if got["kind"] == "set_dish":
        return budget_md(state, f"**{_dish(state)}** 예산으로 적었어요. 간식 예산은 바꾸지 않았어요.")
    if got["kind"] == "only":
        return budget_md(state, "네, 예산은 주제마다 따로 둘게요.")
    rows = [x for x in budgets(state) if x["budget"]]
    said = " · ".join(f"**{x['name']}** 예산은 **{x['budget']}**" for x in rows)
    rest = [x["name"] for x in budgets(state) if not x["budget"]]
    return f"{said}로 말씀하셨어요." + (f" {'·'.join(rest)} 예산은 아직 말씀하지 않으셨어요." if rest else "")
