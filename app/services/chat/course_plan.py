"""메인을 정해 둔 상차림 — 곁들임·도구·인원·예산을 메인은 그대로 둔 채 바꾼다 (2026-12-23).

전에는 '제육볶음은 정했어. 곁들임 두 개만'에 제육볶음을, '팬 스테이크로 하고 … 상품은 나중에'에 '스테이크로'를 찾았다.
state['course'] = {'main','people','n','fire','sides','budget','ship','meat_g'}. 상품은 찾아 달라고 할 때만, 말한 형태를 상품명으로 가려서.
표는 meal_set.SIDES (흔한 가정식). 양이 넉넉하다거나 예산 안이라고 단정하지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_N = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6}
_W = "|".join(sorted(_N, key=len, reverse=True))
_FIX = re.compile(
    r"(?P<d>[가-힣]{2,8}(?:\s스테이크)?)(?:은|는|으로|로)\s*(?:이미\s*)?(?:정했|정할|할게|할래|하고|하자|먹을)"
)
_PEOPLE = re.compile(rf"(?<![가-힣\d])(?P<n>\d{{1,2}}|{_W})\s*(?:명|사람|식구)")
_SIDES = re.compile(rf"곁들임\S{{0,2}}\s*(?:은\s*|만\s*)?(?P<n>\d|{_W})\s*(?:개|가지)")
_NO_FIRE = re.compile(r"(?:하나|한\s*가지)는?\s*.{0,4}불\s*(?:안|없이)|곁들임\s*하나는?\s*불\s*(?:안|없이)")
_KNOWN = re.compile(r"스테이크|갈비찜|수육|나베|전골|구이$|볶음$|찜$|탕$|조림$|불고기$|파스타$|치킨$")
_COOKED = re.compile(
    r"양념|시즈닝|마리네이드|훈제|수비드|익힌|구운|조리|즉석|소스|밀키트|스테이크\s*완제품|함박|떡갈비|패티"
)
_FROZEN = re.compile(r"냉동")


def _num(w: str) -> int:
    return int(w) if w.isdigit() else _N[w]


def _t(text: str | None) -> str:
    from app.services.chat import group_say

    return group_say.norm(text)


def begin(text: str | None, meal: dict | None = None) -> dict | None:
    """'제육볶음은 정했어. 세 명 곁들임 두 개만' — 메인 이름을 정하며 곁들임을 말한 것."""
    t = _t(text)
    m = _FIX.search(t)
    if not m or "곁들임" not in t or not _KNOWN.search(m["d"]) or len(t) > 90 or re.search(r"레시피|만드는", t):
        return None
    c = {"main": m["d"].strip(), "n": 2}
    if (meal or {}).get("people"):
        c["people"] = meal["people"]
    if (meal or {}).get("sides"):
        c["n"] = meal["sides"]
    return update(t, c)[0]


def update(t: str, c: dict) -> tuple[dict, list[str]]:
    """(새 기억, 바뀐 것)."""
    from app.services.chat.budget import parse_budget

    n, did = dict(c), []
    if (m := _PEOPLE.search(t)) and not re.search(r"한\s*명(?:은|이)", t):
        n["people"] = _num(m["n"])
        did.append("people")
    if m := _SIDES.search(t):
        n["n"] = min(3, _num(m["n"]))
        did.append("sides")
    if _NO_FIRE.search(t):
        n["fire"] = "split"
        did.append("fire")
    if re.search(r"(?:하나|한\s*가지)\s*만\s*(?:남기|남겨|고르|골라|할)", t):
        n["one"] = True
        did.append("one")
    if m := re.search(r"고기\S{0,2}\s*(?:는\s*)?(\d{2,4})\s*g", t):
        n["meat_g"] = int(m[1])
        did.append("meat")
    if (b := parse_budget(re.sub(r"\d+\s*g", " ", t))) and b.get("max") and not b.get("none"):
        n["budget"] = round(b["max"] / 1.1) if b.get("soft") else b["max"]
        n["ship"] = bool(re.search(r"배송", t)) or n.get("ship", False)
        did.append("budget")
    return n, did


def follow(text: str | None, c: dict) -> dict | None:
    """{'kind': 'plan'|'one'|'meat', 'c'} — 상차림 이야기가 아니면 None."""
    t = _t(text)
    if len(t) > 90:
        return None
    if re.search(r"생고기|고기\s*만", t) and re.search(r"찾아|골라|보여|추천", t):
        return {"kind": "meat", "c": c}
    if re.search(r"레시피|찾아|주문|왜|\?", t):
        return None
    n, did = update(t, c)
    if not did:
        return None
    return {"kind": "one" if "one" in did else "plan", "c": n}


def pick(c: dict) -> list[dict]:
    from app.services.chat import meal_set, meal_talk

    dish = next((d for d in meal_talk.DISHES if d["dish"] == c["main"]), None)
    need = set(dish["need"]) if dish else set()
    m = {
        "main": c["main"],
        "no_tools": ["오븐"],
        **({"fire_split": True} if c.get("fire") else {}),
        "mild": bool(dish and "hot" in dish["tags"]),
    }
    return meal_set.sides(m, c.get("n") or 2, need)


def _line(s: dict) -> str:
    return f"**{s['dish']}** — {'·'.join(s['got'] + s['miss'])} 필요 · {'불 없이' if not s['tools'] else s['tools'][0] + ' 하나'}"


def rows(c: dict) -> str:
    out = [f"- 메인: **{c['main']}** (그대로)"]
    if c.get("people"):
        out.append(f"- 인원: {c['people']}명")
    if c.get("meat_g"):
        each = f" (한 명에 {round(c['meat_g'] / c['people'])}g꼴)" if c.get("people") else ""
        out.append(f"- 고기: {c['meat_g']}g쯤{each}")
    if c.get("budget"):
        out.append(f"- 장보기 전체: {'배송비까지 ' if c.get('ship') else ''}{c['budget']:,}원 이하")
    return "\n".join(out)


def md(got: dict) -> tuple[str, dict]:
    c = dict(got["c"])
    if got["kind"] == "one":
        ss = [s for s in pick(c)]
        best = next((s for s in ss if not s["tools"]), ss[0])
        why = (
            "불을 쓰지 않아 메인을 만드는 동안 팬이 겹치지 않고, 양념이 세지 않아 맛도 덜 겹쳐요"
            if not best["tools"]
            else "재료가 메인과 겹치지 않아요"
        )
        c.update(n=1, sides=[best["dish"]])
        c.pop("one", None)
        return (
            f"곁들임은 **{best['dish']}** 하나만 남길게요. {why}.\n\n{rows(c)}\n- 곁들임: {best['dish']}\n\n메인은 바꾸지 않았어요.",
            c,
        )
    ss = pick(c)
    c["sides"] = [s["dish"] for s in ss]
    text = f"{rows(c)}\n\n**곁들임 {len(ss)}가지**\n" + "\n".join(f"{i}. {_line(s)}" for i, s in enumerate(ss, 1))
    if c.get("meat_g") and c.get("people"):
        text += f"\n\n고기가 {c['people']}명에게 넉넉한지는 드시는 양에 따라 달라요. 말씀하신 양을 늘리지 않고, 모자라면 곁들임으로 채우는 쪽으로 볼게요."
    return text + "\n\n상품은 아직 찾지 않았어요. 바꾸고 싶은 것이나 찾을 재료를 말씀해 주세요.", c


def keep(items: list[dict], c: dict, text: str | None) -> tuple[list[dict], str]:
    """양념육·익힌 것·냉동을 뺀 고기 — 상품명 표기로만."""
    chilled = "냉장" in (text or "")
    ok = [
        x
        for x in items
        if not _COOKED.search(x.get("title") or "")
        and not (chilled and _FROZEN.search(x["title"]))
        and (not c.get("budget") or (x.get("price") or 0) <= c["budget"])
    ]
    ok.sort(key=lambda x: "냉장" not in x["title"])
    return ok[:3], "양념육과 익힌 제품을 빼고 나니 맞는 상품이 없었어요. 다른 것으로 채우지 않았어요"


def meat_md(c: dict, cards: list[dict], text: str | None) -> str:
    from app.services.chat import list_talk

    out = "양념육과 익힌 제품은 상품명 표기로 뺐어요."
    if "냉장" in (text or "") and (
        dark := [list_talk.mark(i) for i, x in enumerate(cards) if "냉장" not in x["title"]]
    ):
        out += f" {' '.join(dark)}번은 **냉장이라는 표기가 없어** 확인이 필요해요."
    if c.get("budget"):
        out += f" 전체 예산 **{c['budget']:,}원**에서 고기값을 뺀 나머지로 곁들임 재료와 배송비까지 내야 해서, 고깃값만 보고 예산 안이라고는 말씀드리지 않을게요."
    if c.get("meat_g"):
        out += f" 고기는 말씀하신 **{c['meat_g']}g**에 가까운 양으로 고르세요."
    return out
