"""'요즘 핫한 거' 목록 뒤에 이어지는 말 (2026-12-22, 고난도 측정 4번).

목록을 식사로 좁힌 뒤의 '둘이야'·'밥류 하나 면류 하나'·'판단할 기준'·'근거를 나눠 줘'·'목록만 남기고 끝내자'를 받는다.
state['hot'] 에 사정(facts)을 쌓는다. 늘어난 검색은 급상승 리포트의 배수만 쓰고, 유행과 상관없는 후보는 따로 적는다.

원칙: 검색이 는 것을 맛·판매로 바꿔 말하지 않는다 · 목록에 없는 부류는 없다고 한다 · 음식을 정하기 전에 상품을 찾지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services.chat import broad_follow, kit_compare, menu_talk

GROUPS = (
    ("밥류", r"밥류|밥\s*(?:하나|종류|쪽)", re.compile(r"(?:밥)$")),
    ("면류", r"면류|면\s*(?:하나|종류|쪽)", re.compile(r"(?:국수|면|우동|파스타|스파게티)$")),
    ("국물", r"국물", re.compile(r"(?:국|국밥|탕|찌개|전골|나베|칼국수|우동)$")),
)
# 유행과 상관없는 한 끼 — (이름, 면인가, 어떤 것)
PLAIN = (("국밥", False, "데우는 제품이 많고 밥과 국물을 함께 먹어요"), ("덮밥", False, "밥에 얹어 먹어요. 소스만 파는 제품인지 확인이 필요해요"),
         ("볶음밥", False, "냉동 제품을 데우거나 팬에 볶아요"), ("우동", True, "국물이 있는 면이에요"))  # fmt: skip

_CRIT = re.compile(
    r"(?:판단|고르는|고를|따질|살지\s*말지)\S*\s*.{0,14}(?:기준|방법)|기준\S{0,2}\s*(?:좀\s*)?(?:알려|뭐)"
)
_DIFF = re.compile(
    r"(?:처음|아까|앞)\S*\s*.{0,16}(?:트렌드|유행|핫한|뜨는|목록|상품)\S*\s*.{0,16}(?:뭐가|무엇이|어떻게|왜)\s*.{0,6}(?:달라|다르|다른|차이)|(?:트렌드|유행)\S*\s*.{0,14}지금\s*(?:추천|상품)\S*\s*.{0,10}차이"
)
_WHY = re.compile(r"근거\S{0,2}\s*.{0,20}(?:나눠|나누|구분|따로)|(?:트렌드|유행)\s*근거")
_END = re.compile(r"(?:오늘은|이만|여기서|이쯤)\S{0,2}\s*.{0,8}(?:끝|그만|마칠|마치)|목록\S{0,2}\s*(?:만\s*)?남기고")
_MILD = re.compile(r"(?:매운지|맵기|맵는지)\S*\s*.{0,14}(?:없으면|모르면|미확인).{0,16}(?:마|말)")
_STEADY = re.compile(r"꾸준히|늘\s*(?:먹|찾|잘)|평소에도|유행\S{0,3}\s*(?:말고|아니|상관)")
_SOLO = re.compile(r"1\s*인(?:용|분)|일인분|혼자|한\s*명")
RICE = re.compile(r"즉석밥|햇반|오뚜기밥|쌀밥|흰밥|백미밥")
_HOT = re.compile(r"매운|매콤|불닭|마라|땡초|청양|얼큰")
_NO_NOODLE = re.compile(r"(?<![가-힣])면(?:류|\s*종류|\s*요리)?\S{0,2}\s*(?:다\s*)?(?:빼|말고|제외|싫)")
_CONFIG = re.compile(r"소스만\s*.{0,10}(?:말고|빼|제외|싫)")
_RICE = re.compile(r"밥\S{0,2}\s*(?:은|는)?\s*(?:따로|별도)\S*\s*.{0,12}(?:비용|값|가격|돈)")


_PICK = re.compile(
    r"^(?:그럼\s*|좋아\s*,?\s*|음\s*,?\s*)?(?P<w>[가-힣A-Za-z]{1,12}?)(?:으로|로|을|를)?\s*(?:상품\S{0,2}\s*)?(?:좀\s*)?(?:찾아|보여|추천해|골라|할게|할래|하자|갈게)\s*(?:줘|주세요|봐|줄래)?\S{0,2}$"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def after_list(state: dict) -> bool:
    """이 이야기에서 찾은 상품을 걸러 보는 중인가 — 그 뒤에도 '처음 목록과 뭐가 달라'를 받는다."""
    stages = [str((x or {}).get("stage") or "") for x in (state.get("turns") or [])[-8:]]
    i = max((n for n, s in enumerate(stages) if s.startswith("list_hot")), default=None)
    return i is not None and all(
        s.startswith(("list_", "shopping_followup", "shopping_budget", "price_", "product_ref", "hot_"))
        for s in stages[i:]
    )


def is_steady(text: str) -> bool:
    """'유행 말고 꾸준히 먹는 1인용 한 끼로 만 원 이하' — 조건(1인·값·면 빼기)이 함께 있으면 상품까지 찾는다."""
    from app.services.chat.budget import parse_budget

    t = _t(text)
    asks = _STEADY.search(t) and re.search(r"한\s*끼|식사|든든", t) and re.search(r"추천|찾아|보여|골라", t)
    return bool(asks and (_SOLO.search(t) or _NO_NOODLE.search(t) or (parse_budget(t) or {}).get("max")))


def facts(text: str) -> dict:
    """이번 말에서 읽은 사정만."""
    from app.services.chat import meal_talk, occasion

    t, out = _t(text), {}
    f = meal_talk.facts(t)
    for k in ("people", "tools", "no_tools"):
        if f.get(k):
            out[k] = f[k]
    if _SOLO.search(t) and not out.get("people"):
        out["people"] = 1
    if a := occasion.facts(t).get("avoid"):
        out["avoid"] = a
    if re.search(r"집에서\s*(?:먹|해)", t):
        out["home"] = True
    if re.search(r"준비\S{0,2}\s*(?:가\s*)?(?:쉬|편|간단|적)|(?:쉬운|간단한|편한)\s*(?:쪽|거|걸|것)", t):
        out["easy"] = True
    if _NO_NOODLE.search(t):
        out["no_noodle"] = True
    if _CONFIG.search(t):
        out["whole"] = True
    if _RICE.search(t):
        out["rice_cost"] = True
    if _MILD.search(t):
        out["mild_unknown"] = True
    return out


def read(text: str | None, h: dict | None = None, items: list[dict] | None = None) -> dict | None:
    """{'kind', 'facts'} — 목록 뒤의 말이 아니거나 음식 이름을 새로 말하면 None."""
    from app.services.chat import search_gate

    t = _t(text)
    if not t or len(t) > 120:
        return None
    f, h = facts(t), h or {}
    if menu_talk._SUMMARY.search(t):
        return {"kind": "summary", "facts": {}}
    # '팥죽 찾아줘' — 쌓아 둔 조건이 있을 때만. 없으면 늘 하던 검색이 낫다
    if (m := _PICK.match(t)) and h.keys() & {"people", "avoid", "whole", "rice_cost", "no_noodle", "no_tools"}:
        if m["w"] in {it["keyword"] for it in items or []} or broad_follow.is_meal(m["w"]):
            return {"kind": "shop", "facts": f, "name": m["w"]}
    if _DIFF.search(t):
        return {"kind": "diff", "facts": {}}
    if _WHY.search(t):
        return {"kind": "why", "facts": {}}
    if _CRIT.search(t):
        return {"kind": "criteria", "facts": {}}
    if _END.search(t):
        return {"kind": "end", "facts": {}}
    if is_steady(t):
        return {"kind": "steady", "facts": f}
    groups = [n for n, rx, _r in GROUPS if re.search(rx, t)]
    if len(groups) >= 2 and re.search(r"비교|견줘|하나", t):
        return {"kind": "groups", "facts": f, "groups": groups}
    if not f or search_gate.new_food(t, None) or re.search(r"레시피|찾아\s*줘|왜|언제|어디", t):
        return None
    return {"kind": "facts", "facts": f}


def merge(h: dict, f: dict) -> dict:
    h = dict(h)
    for k, v in f.items():
        h[k] = list(dict.fromkeys([*(h.get(k) or []), *v])) if isinstance(v, list) else v
    return h


def lines(h: dict, budget: str | None = None) -> list[str]:
    from app.services.chat import occasion

    out = ["든든한 한 끼 (과자·디저트 빼기)"] if h.get("meal_only") else []
    if h.get("people"):
        out.append(f"{h['people']}명")
    if h.get("home"):
        out.append("집에서 먹기")
    if h.get("tools"):
        out.append("쓸 도구: " + "·".join(h["tools"]))
    if h.get("no_tools"):
        out.append("없는 도구: " + "·".join(h["no_tools"]))
    if h.get("easy"):
        out.append("준비 쉬운 것 먼저")
    if h.get("avoid"):
        out.append("빼기: " + "·".join(occasion._AVOID[a] for a in h["avoid"]))
    if h.get("no_noodle"):
        out.append("면 빼기")
    if h.get("whole"):
        out.append("소스만 파는 것 빼기")
    if h.get("rice_cost"):
        out.append("밥을 따로 사면 그 값도 더하기")
    return out + ([f"예산 {budget}"] if budget else [])


def _pool(items: list[dict], h: dict) -> list[dict]:
    meals = [it for it in items if broad_follow.is_meal(it["keyword"])]
    return [it for it in meals if not (h.get("no_noodle") and GROUPS[1][2].search(it["keyword"]))]


def _row(it: dict) -> str:
    return f"- **{it['keyword']}** — {broad_follow._up(it)}"


def _kept(h: dict, budget: str | None, before: list[str]) -> str:
    """조건이 많으면 새로 말한 것만 (답마다 길게 되풀이하지 않게)."""
    got = lines(h, budget)
    new = [x for x in got if x not in before]
    if not got or len(got) > 5 and not new:
        return ""
    if len(got) <= 5:
        return f"\n\n기억한 조건: {' · '.join(got)}"
    return f"\n\n새로 기억한 조건: {' · '.join(new)} (앞서 말씀하신 {len(got) - len(new)}가지도 그대로예요)"


def answer(got: dict, items: list[dict], until: str | None, h: dict, budget: str | None) -> tuple[str, list[str], dict]:
    """(답, 이어 할 말, 고친 hot)."""
    before = lines(h, budget)
    h, kind = merge(h, got["facts"]), got["kind"]
    pool, day = _pool(items, h), broad_follow._day(until)
    kept = lines(h, budget)
    tail = _kept(h, budget, before)
    asks = [f"{it['keyword']} 찾아줘" for it in pool[:3]]
    if kind == "criteria":
        md = "맞아요. 검색이 늘었다는 것은 **궁금해한 사람이 늘었다는 뜻**일 뿐, 맛있거나 든든하다는 근거는 아니에요. 사기 전에는 이렇게 따져 보시면 돼요.\n"
        md += "\n".join((
            "- **한 끼가 되는지**: 총중량과 몇 인분인지, 밥이나 면이 들어 있는지",
            "- **내 입맛인지**: 원재료와 맵기 표시, 최근 후기에서 반복되는 불만",
            "- **값이 맞는지**: 배송비까지 더한 금액을 먹을 횟수로 나눈 값",
            "- **해 먹을 수 있는지**: 집에 있는 도구로 되는 조리법인지, 보관할 자리가 있는지",
        ))  # fmt: skip
        return md + "\n\n이 가운데 두 가지 이상 걸리면 이번에는 안 사셔도 괜찮아요.", asks, h
    if kind == "groups":
        used, rows = set(), []
        for n in got["groups"]:
            rx = next(r for g, _w, r in GROUPS if g == n)
            it = next((x for x in _pool(items, h) if rx.search(x["keyword"]) and x["keyword"] not in used), None)
            if it:
                used.add(it["keyword"])
            rows.append(
                f"- **{n}**: " + (f"{it['keyword']} — {broad_follow._up(it)}" if it else "늘어난 목록에는 없음")
            )
        md = f"늘어난 목록에 있는 것만 부류에 넣었어요 ({day}까지 자료).\n" + "\n".join(rows)
        rest = [it for it in pool if it["keyword"] not in used]
        if rest:
            md += "\n\n**세 부류에 넣지 않은 한 끼**\n" + "\n".join(_row(it) for it in rest[:3])
        md += "\n\n국밥처럼 밥과 국물이 함께인 것은 밥류에 먼저 넣고 두 번 세지 않아요. 없는 부류는 지어내지 않았어요."
        return md + tail, [*asks, "유행과 상관없는 것으로 비교해줘"], h
    if kind == "summary":
        md = "**고른 음식**\n- " + (
            h.get("food")
            or (f"아직 없어요 (보던 후보: {'·'.join(it['keyword'] for it in pool[:3])})" if pool else "아직 없어요")
        )
        shown = h.get("steady") or []
        md += "\n\n**살 상품**\n- "
        md += (
            f"{h['item'][:40]} (고르기만 하셨고 산 것은 아니에요)"
            if h.get("item")
            else "아직 고르지 않으셨어요" + (f". 보여 드린 후보는 {len(shown)}개예요" if shown else "")
        )
        md += "\n\n**지킬 조건**\n" + ("\n".join(f"- {k}" for k in kept) or "- 아직 없어요")
        no = ["양이 넉넉한지", "배송비를 더한 값" + ("이 예산 안인지" if budget else "")] + (
            ["얼마나 매운지"] if "hot" in (h.get("avoid") or []) else []
        )
        return md + "\n\n**아직 확인하지 못한 것**\n" + "\n".join(f"- {x}" for x in no), asks if not shown else [], h
    if kind == "why":
        md = "**트렌드 근거** (검색이 늘었다는 것뿐이에요)\n" + (
            "\n".join(_row(it) for it in pool[:3]) or "- 조건에 맞는 것이 늘어난 목록에 없어요"
        )
        md += "\n\n음식 이름의 검색이 는 것이지, 특정 상품이 많이 팔렸다는 뜻은 아니에요."
        md += "\n\n**말씀하신 조건에 맞는 근거**\n" + (
            "\n".join(f"- {k}" for k in kept) or "- 아직 말씀하신 조건이 없어요"
        )
        no = [
            "고른 상품이 아직 없어서 가격, 배송비, 구성",
            f"{h['people']}명이 먹기에 넉넉한 양인지" if (h.get("people") or 0) > 1 else "실제로 한 끼가 되는 양인지",
        ]
        if "hot" in (h.get("avoid") or []):
            no.append("얼마나 매운지 (상품마다 달라요)")
        return md + "\n\n**아직 확인하지 못한 것**\n" + "\n".join(f"- {x}" for x in no), asks, h
    if kind == "end":
        md = "네, 오늘은 여기까지 할게요. 조건을 넓혀서 억지로 권하지 않을게요."
        if items:
            md += f"\n\n**처음 보신 늘어난 목록** ({day}까지 자료)\n" + "\n".join(_row(it) for it in items[:6])
        return md + tail + "\n\n다시 보고 싶으실 때 음식 이름만 말씀해 주세요.", [], h
    if kind == "diff":
        now = h.get("steady") or []
        md = "**처음 목록**은 평소보다 **검색이 늘어난 식품**이라 모았고, 한 끼가 되는지나 값은 보지 않았어요."
        if now:
            md += "\n\n**지금 추천**은 검색이 는 순서가 아니라 **말씀하신 조건**으로 골랐어요.\n" + "\n".join(
                f"- {x[:36]}" for x in now
            )
        else:
            md += "\n\n그 뒤로는 유행이 아니라 **말씀하신 조건**으로 보고 있어요. 고른 상품은 아직 없어요."
        return md + tail + "\n\n둘 다 많이 팔린다는 근거는 아니에요.", [], h
    said = []
    if got["facts"].get("mild_unknown"):
        said.append(
            "네, 맵기 표시가 없는 상품은 순하다고 하지 않고 **맵기 미확인**으로 적을게요. '원래 안 매운 음식'이라는 것과 그 상품이 안 맵다는 것은 달라서 나눠 말씀드릴게요."
        )
    if got["facts"].get("whole"):
        n = f"{h['people']}명이 먹을 " if h.get("people") else ""
        said.append(f"네, 소스만 파는 것은 빼고 {n}구성으로 볼게요.")
    if got["facts"].get("rice_cost"):
        said.append("상품을 찾을 때 밥이 들어 있는지 상품명에 없으면 즉석밥 값도 함께 적을게요.")
    md = " ".join(said) or "네, 기억해 둘게요."
    if not (got["facts"].keys() <= {"mild_unknown"}):
        md += "\n\n" + (
            "**늘어난 목록에서 조건에 남는 것**\n" + "\n".join(_row(it) for it in pool[:3])
            if pool
            else "늘어난 목록에는 이 조건에 맞는 한 끼가 없어요. 유행과 상관없이 국밥이나 볶음밥으로 볼 수도 있어요."
        )
        asks = asks or ["국밥 찾아줘", "볶음밥 찾아줘"]
        if h.get("easy") and pool:
            md += "\n\n준비가 얼마나 쉬운지는 데우는 제품인지에 달려 있어서 상품에서 확인해야 해요."
        return md + tail + "\n\n**어느 음식으로** 상품을 찾을까요?", asks, h
    return md + tail, asks, h


_SAUCE = re.compile(r"소스|양념|재료|키트|그릇|토핑|후레이크|용기")
_NOODLE = re.compile(r"라면|국수|우동|파스타|냉면|쫄면|짬뽕|당면|(?<![가-힣])면(?![가-힣])")


def _total(c: dict, h: dict, ship: bool) -> tuple[int, int]:
    """(필요한 개수, 아는 만큼 더한 값)."""
    n = kit_compare.servings(c.get("title") or "")
    k = -(-(h.get("people") or 1) // n) if n else 1
    fee = 0 if c.get("free_shipping") else c.get("shipping_fee")
    return k, (c.get("price") or 0) * k + (fee or 0 if ship else 0)


def fits(name: str, cards: list[dict], h: dict, cap: int | None, ship: bool) -> list[dict]:
    """조건에 남는 것 — 값이 적은 순. 배송비를 모르면 넘을 수 있다고 따로 적는다."""
    out = []
    for c in cards:
        t = c.get("title") or ""
        bad = (
            not c.get("price")
            or name not in t.replace(" ", "")
            or _SAUCE.search(t)
            or h.get("no_noodle")
            and _NOODLE.search(t)
        )
        if bad or "hot" in (h.get("avoid") or []) and _HOT.search(t) or cap and _total(c, h, ship)[1] > cap:
            continue
        out.append(c)
    return sorted(out, key=lambda c: _total(c, h, ship)[1])


def steady_pick(found: dict[str, list[dict]], h: dict, cap: int | None, ship: bool) -> list[dict]:
    """유행과 상관없는 한 끼에서 이름마다 하나."""
    return [x[0] for n, cards in found.items() if (x := fits(n, cards, h, cap, ship))]


def shop_md(cards: list[dict], h: dict, budget: str | None, name: str | None = None, rice: dict | None = None) -> str:
    """name 이 있으면 고른 음식, 없으면 유행과 상관없이 고른 한 끼."""
    from app.services.chat import list_talk

    if name:
        md = f"**{name}**{menu_talk._ro(name)} 말씀하신 조건을 지켜 찾았어요."
    else:
        md = "**꾸준히 잘 팔리는지**는 판매량 자료가 없어서 말씀드릴 수 없어요. 대신 유행과 상관없이 말씀하신 조건으로 찾았어요."
    if not cards:
        md += "\n\n**조건을 모두 지키는 상품을 찾지 못했어요.** 조건을 제 마음대로 넓히지 않았어요."
    rows = []
    for i, c in enumerate(cards):
        t, (k, _x) = c.get("title") or "", _total(c, h, True)
        n = kit_compare.servings(t)
        fee = 0 if c.get("free_shipping") else c.get("shipping_fee")
        size = (
            f"{n}인분 표기" + (f" × {k}개" if k > 1 else "")
            if n
            else f"{h['people']}명 양인지 확인 필요"
            if (h.get("people") or 0) > 1
            else "몇 인분인지 확인 필요"
        )
        ship = (
            "무료배송 표시"
            if fee == 0
            else f"배송비 {fee:,}원 더해 **{c['price'] * k + fee:,}원**"
            if fee
            else "배송비 미확인"
        )
        mild = " · 맵기 미확인" if "hot" in (h.get("avoid") or []) else ""
        rows.append(f"- **{list_talk.mark(i)}** {t[:34]}: {size} · {c['price'] * k:,}원 · {ship}{mild}")
    if rows:
        md += "\n\n" + "\n".join(rows)
    if h.get("rice_cost") and cards:
        if rice:
            md += f"\n\n밥이 들어 있는지는 구성품에서 확인해 주세요. 없으면 즉석밥 값을 더해야 해요. 찾은 것 중 싼 것은 {rice['title'][:28]} **{rice['price']:,}원**이고, 위 값에는 넣지 않았어요."
        else:
            md += "\n\n밥이 들어 있는지는 구성품에서 확인해 주세요. 즉석밥 값은 이번에 확인하지 못했어요."
    if kept := lines(h, budget):
        md += f"\n\n지킨 조건과 확인할 조건: {' · '.join(kept)}"
    return md
