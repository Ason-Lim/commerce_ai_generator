"""넓은 부탁(broad_ask) · '요즘 핫한 거' 목록 뒤에 이어지는 말 (2026-12-22, 세 묶음 측정에서 놓친 것).

무엇이 잘못됐나: '집에서 아침에 쓸 거야' · '바삭한 것보다 쫀득한 게 좋아' · '그중 든든한 한 끼만'을 새 부탁으로 읽어
맞히기 놀이를 시작하거나 '그중'을 상품으로 찾았다. 앞의 목록 안에서 좁히고, 말한 것을 기억한다.

원칙: 판매량 자료는 없다고 말한다 · 전통이라서 몸에 좋다거나 덜 달다고 하지 않는다 · 보관 일수를 정하지 않는다 ·
싫다는 말을 알레르기로 적지 않는다 · 검색이 늘어난 것과 조건에 맞춘 일반 음식을 섞지 않는다. AI 호출·상품 검색 없음.
"""

from __future__ import annotations

import re

from app.services.chat import broad_ask

# 전통 간식의 식감 — 흔한 모습만 (쫀득 / 바삭 / 부드러움) · 겉에 묻힌 것
TEXTURE = {
    "약과": ("촉촉", None),
    "유과": ("바삭", "고물"),
    "강정": ("바삭", None),
    "김부각": ("바삭", None),
    "양갱": ("부드러움", None),
    "인절미": ("쫀득", "콩고물"),
    "절편": ("쫀득", None),
    "찹쌀떡": ("쫀득", None),
}
WHAT = {n: w for _g, n, w in broad_ask.TRAD} | {"찹쌀떡": "찹쌀 반죽에 팥소를 넣은 떡"}
MICRO = {  # 전자레인지로 준비하는 흔한 방법 — 제품마다 되는지는 포장의 조리법으로 확인한다 (2026-12-23)
    "계란": "계란찜",
    "두부": "데워서 간장 곁들이기",
    "김": "데운 밥에 싸 먹기",
    "참치캔": "그릇에 덜어 데운 밥과 섞기 (캔째 넣지 않기)",
    "냉동만두": "물을 조금 뿌려 데우기",
    "오트밀": "우유나 물을 부어 데우기",
    "식빵": "굽지 않고 샌드위치로",
    "고구마": "씻어서 익히기",
}
_ONLY_MICRO = re.compile(r"전자\s*레인지\S{0,2}\s*(?:정도\S{0,2}|만|밖에)|전자\s*레인지\S{0,2}\s*(?:\S+\s*)?(?:쓸|사용|돼|되)")
SWEET = {"고구마"}  # 일상 후보 가운데 재료 자체가 단 편인 것
KEEP = {
    "참치캔": "뜯기 전에는 실온에 두는 제품이 많아요",
    "냉동만두": "냉동실에 두고 필요한 만큼 꺼내요",
    "김": "뜯기 전에는 실온에 두고, 뜯은 뒤에는 눅눅해지기 쉬워요",
    "계란": "냉장으로 두고 필요한 만큼 꺼내요",
    "두부": "냉장으로 두고, 뜯은 뒤에는 남은 것을 따로 보관해야 해요",
}
_MAKE = {"쫀득": r"쫀득|쫄깃|말랑", "바삭": r"바삭|아삭|크런치", "부드러움": r"부드러"}


def _t(text: str) -> str:
    return " ".join((text or "").split())


def _chips(names: list[str]) -> list[str]:
    return [f"{n} 찾아줘" for n in names[:9]]


def _daily(b: dict) -> list[tuple]:
    rows = [r for r in broad_ask.DAILY if not b.get("want") or r[1] & set(b["want"])]
    if b.get("no_sweet"):
        rows = [r for r in rows if r[0] not in SWEET]
    if b.get("micro"):
        rows = [(r[0], r[1], [MICRO[r[0]]]) for r in rows if r[0] in MICRO]
    return [r for r in rows if r[0] not in (b.get("have") or {})]


def _list(rows: list[tuple]) -> str:
    return "\n".join(f"- **{n}** — {' · '.join(u)}" for n, _w, u in rows)


def _micro(b: dict, rows: list[tuple]) -> dict:
    cond = [f"{'·'.join(b['want'])}에 쓰기" if b.get("want") else None, "덜 단 쪽" if b.get("no_sweet") else None, "전자레인지로 준비"]
    md = f"네, **{' · '.join(x for x in cond if x)}**로 좁혔어요. 판매 순위가 아니라 준비하기 쉬운지로 고른 것이에요.\n{_list(rows)}"
    md += "\n\n모든 제품을 전자레인지에 넣을 수 있는 것은 아니에요. 포장의 조리법과 용기 표시를 확인해 주세요."
    if b.get("no_sweet"):
        md += " 단맛은 영양정보의 당류로 확인하셔야 해요."
    return {"md": md, "chips": _chips([r[0] for r in rows]), "names": [r[0] for r in rows], "b": b}


def _texture(t: str) -> tuple[str | None, str | None]:
    """(좋다는 식감, 싫다는 식감) — '바삭한 것보다 쫀득한 게 좋아'."""
    like = no = None
    for name, rx in _MAKE.items():
        if re.search(rf"(?:{rx})\S*\s*(?:(?:거|것|건|걸)\S{{0,2}}\s*)?(?:보다|말고|싫|별로|빼)", t):
            no = name
        elif re.search(rx, t):
            like = name
    return like, no


def read(text: str, b: dict) -> dict | None:
    """broad_ 답 바로 뒤의 말 → {'md','chips','names','b'} 또는 {'find': 이름, 'text': 다시 물을 말}. 아니면 None."""
    from app.services.chat import meal_talk, search_gate

    t = _t(text)
    kind = b.get("kind")
    if not t or len(t) > 100 or not kind:
        return None
    b = dict(b)
    won = meal_talk._money(meal_talk._t(t))
    names = [n for n in b.get("names") or [] if n not in (b.get("have") or {})]
    # 살 것만 찾아 달라 — 보던 종류에서 고른다
    if re.search(r"찾아|골라|후보|보여", t) and won:
        said = [n for n in [*names, *TEXTURE, *(r[0] for r in broad_ask.DAILY)] if re.search(rf"(?<![가-힣]){n}", t)]
        if (said or not search_gate.new_food(t, None)) and (pick := (said or names)[:1]):
            two = 2 if re.search(r"(?:두|2)\s*개\s*(?:까지|만)|최대\s*(?:두|2)", t) else None
            ship = "배송비 포함 " if re.search(r"배송비\S{0,2}\s*(?:포함|까지|합)", t) else ""
            rest = [n for n in names if n != pick[0]] if not said else []
            return {
                "find": pick[0],
                "text": f"{pick[0]} 찾아줘",
                "most": two,
                "budget": f"{ship}{won}",
                "rest": rest[:2],
                "b": b,
            }
    if (
        re.search(r"판매|팔린|팔리", t)
        and re.search(r"활용|쓰임|쓰기", t)
        and re.search(r"나눠|나누|구분|따로|갈라", t)
    ):
        rows = _daily(b)
        md = (
            "**판매 근거로 고른 것**: 없어요. 판매량·재구매 자료를 받지 않아서 여기에 올릴 수 있는 식품이 없어요.\n\n"
            f"**활용도를 보고 고른 것** (제가 정리한 흔한 쓰임)\n{_list(rows)}"
        )
        return {"md": md, "chips": _chips([r[0] for r in rows]), "names": [r[0] for r in rows], "b": b}
    if (
        kind == "traditional"
        and re.search(r"전통", t)
        and re.search(r"건강|덜\s*달|몸에|효능", t)
        and re.search(r"마|말|않", t)
    ):
        md = "네, 전통 식품이라는 이유로 **덜 달다거나 건강하다고 말씀드리지 않을게요.** 당류와 원재료는 제품마다 달라서 고르실 때 영양정보 표시로 확인해 주세요."
        if names:
            md += f"\n\n보던 종류는 그대로예요: {' · '.join(names[:4])}"
        return {"md": md, "chips": _chips(names), "names": names, "b": b}
    like, no = _texture(t)
    coat = re.search(r"(?:콩고물|고물|콩가루)\S{0,3}\s*.{0,8}(?:싫|별로|빼|말고|적)", t)
    if kind == "traditional" and (like or no or coat):
        b["like"], b["no"] = like or b.get("like"), no or b.get("no")
        b["no_coat"] = bool(coat) or b.get("no_coat")
        got = [
            n
            for n, (x, c) in TEXTURE.items()
            if (not b["like"] or x == b["like"]) and x != b["no"] and not (b["no_coat"] and c)
        ]
        cond = [x for x in (f"{b['like']}한 쪽" if b["like"] and b["like"] != "부드러움" else "부드러운 쪽" if b["like"] else None,
                            f"{b['no']}한 것 빼기" if b["no"] and b["no"] != "부드러움" else None, "콩고물 많은 것 빼기" if b["no_coat"] else None) if x]  # fmt: skip
        md = f"네, **{' · '.join(cond)}**로 기억하고 좁혔어요.\n" + "\n".join(f"- **{n}** — {WHAT[n]}" for n in got)
        if b["no_coat"]:
            md += "\n\n콩고물은 **입맛**으로만 적어 둘게요. 알레르기로 기록하지 않아요. 겉에 무엇을 묻혔는지는 상품마다 달라 상세 설명을 확인해 주세요."
        return {"md": md, "chips": _chips(got), "names": got, "b": b}
    if (
        kind in ("steady", "stock")
        and re.search(r"(?:단|달달한|달콤한)\s*(?:거|것|건|걸|게|맛)", t)
        and re.search(r"별로|싫|빼|말고|안|덜", t)
    ):
        b["no_sweet"] = True
        if _ONLY_MICRO.search(t):
            b["micro"] = True
        rows = _daily(b)
        if b.get("micro"):
            return _micro(b, rows)
        md = f"네, **너무 단 것은 빼고** 볼게요.\n{_list(rows)}\n\n단맛 정도는 제품마다 달라요. 고르실 때 영양정보의 당류를 확인해 주세요."
        return {"md": md, "chips": _chips([r[0] for r in rows]), "names": [r[0] for r in rows], "b": b}
    if kind in ("steady", "stock") and _ONLY_MICRO.search(t) and not search_gate.new_food(t, None):
        b["micro"] = True
        return _micro(b, _daily(b))
    if kind != "traditional" and re.search(r"보관|오래\s*(?:두|가|되)", t) and re.search(r"좋|쪽|편|오래", t):
        b["keep"] = True
        pool = [n for n in (names or [r[0] for r in broad_ask.DAILY]) if n in KEEP] or list(KEEP)
        md = "네, **보관하기 편한 쪽**을 먼저 볼게요. 며칠까지 괜찮다고는 정하지 않을게요. 제품 표시와 뜯었는지에 따라 달라요.\n"
        md += "\n".join(f"- **{n}** — {KEEP[n]}" for n in KEEP if n in pool)
        return {"md": md, "chips": _chips(pool), "names": pool, "b": b}
    got = meal_talk.facts(t)
    if got.get("have") and not re.search(r"추천|찾아|비교", t):
        b["have"] = {**(b.get("have") or {}), **{n: (got.get("amount") or {}).get(n, "") for n in got["have"]}}
        left = [n for n in names if n not in b["have"]]
        said = " · ".join(f"{n} {a}".strip() for n, a in b["have"].items())
        md = f"네, 집에 있는 것으로 적어 둘게요: **{said}**. 새로 살 것과 금액에는 넣지 않을게요."
        if left:
            md += f"\n\n새로 살 것으로 남은 종류: {' · '.join(left[:4])}"
        return {"md": md, "chips": _chips(left), "names": left, "b": b}
    want = broad_ask._want(t) & {"아침", "저녁", "반찬", "간식"}
    plain = re.search(r"자료\S{0,2}\s*(?:가\s*)?없|일상|종류라도|활용하기\s*좋", t)
    # 전부터 받던 말(이름 바꾸기·근거 나누기·활용법으로 좁히기)은 broad_ask 가 그대로 받는다. 용도를 함께 말한 '꾸준하다고 하지 마'만 여기서 본다
    if (old := broad_ask.follow(t, kind)) and not (old == "no_claim" and want):
        return None
    if kind in ("steady", "stock") and (want or plain) and not search_gate.new_food(t, None):
        if want:
            b["want"] = sorted(want)
        rows = _daily(b)
        use = "·".join(w for w in ("아침", "저녁", "간식", "반찬") if w in (b.get("want") or []))
        md = f"네, **{use}에 쓰실 것**으로 볼게요. " if want else ""
        if re.search(r"(?:꾸준|인기|순위)\S*.{0,14}(?:마|말|않)", t):
            md += "최근 일주일 순위만 보고 꾸준하다고 하지 않을게요. 오래 팔린 기록은 제가 가진 자료에 없어요. "
        if plain:
            md += "오래 잘 팔린 식품 목록 대신 **활용하기 좋은 종류**로 기준을 바꿔서 보여 드릴게요. "
        md += f"어디에 쓰이는지를 보고 골랐어요.\n{_list(rows)}"
        return {"md": md, "chips": _chips([r[0] for r in rows]), "names": [r[0] for r in rows], "b": b}
    return None


# ── '요즘 핫한 거' 목록 뒤 ─────────────────────────────────────────────
# 한 끼로 먹는 음식 이름 (급상승 식품 이름의 끝말) — 간식·재료·음료·건강식품은 뺀다
_MEAL = re.compile(
    r"(?:죽|국밥|덮밥|비빔밥|볶음밥|김밥|국수|칼국수|냉면|우동|라면|파스타|만두|찌개|전골|(?<!사)(?<!설)탕|갈비|갈비찜|찜닭|족발|보쌈|수육|스테이크|돈까스|피자|버거|샌드위치|카레|떡국)$"
)
# 비슷한 두 가지를 고를 수 있는 이름 → 비교표 이름
_KIND = {"죽": "죽", "국밥": "국밥", "덮밥": "덮밥", "볶음밥": "볶음밥", "우동": "우동", "파스타": "파스타", "스테이크": "스테이크"}  # fmt: skip


def is_meal(name: str) -> bool:
    return bool(_MEAL.search(re.sub(r"[\d.]+\s*(?:kg|g|개|인분|팩|봉)?$", "", name or "").strip()))


_MONEY_TALK = re.compile(
    r"[\d,.]+|(?<![가-힣])(?:일|이|삼|사|오|육|칠|팔|구|한|두)?\s*(?:만|천|백)(?:\s*(?:[일이삼사오육칠팔구]?천|\d+천))?|원(?:\S{0,3})|배송비\S{0,3}|택배비\S{0,3}|포함\S{0,3}|합쳐\S{0,2}|합해서|전부|모두|총|예산\S{0,2}|가격\S{0,2}|금액\S{0,2}|"
    r"이하\S{0,2}|이내\S{0,2}|안쪽\S{0,2}|안으로|안에서|미만\S{0,2}|까지\S{0,2}|정도\S{0,2}|쯤|대로|해서|해줘|해\s*줘|봐\s*줘|이제|그럼|그러면|살|사고|싶\S*|제품\S{0,2}|상품\S{0,2}|찾아\S{0,2}|보여\S{0,2}|추천\S{0,3}|줘|주세요|요|로|만|안"
)


_CAP_MOVED = re.compile(
    r"^(?:그럼|그러면|음|아|아니|좀)?[\s,]*(?:예산(?:은|을|만)?\s*)?[^가-힣]*[\d,.일이삼사오육칠팔구십백천만\s]+원\s*(?:이하|까지|안쪽|선)?(?:으?로)?\s*(?:좀\s*|만\s*)?"
    r"(?:줄[여이]|낮[춰추]|내[려리]|올[려리]|늘[려리]|바[꿔꾸])[가-힣\s]{0,8}[.!~?]*$"
)


def _last_stage(state: dict) -> str:
    return str(((state.get("turns") or [{}])[-1] or {}).get("stage") or "")


def one_list(state: dict) -> bool:
    """바로 앞에서 한 가지 식품을 찾아 보여 주었나 (여러 종류를 나눠 보여 준 답이 아니라)."""
    return _last_stage(state).startswith("shopping") and bool(state.get("seen"))


def cap_moved(text: str, state: dict | None, reader: bool = False) -> str | None:
    """상품을 보여 준 바로 뒤 예산만 바꾼 말 → '예산 3만원 이하로 해줘' (보던 상품에서 다시 고르는 길이 읽는 말).

    reader: 첫 문장 읽기가 켜져 있나. 켜져 있으면 이름이 분명한 식품('한우 국거리')은 그쪽이 새 예산으로 다시 찾고,
    '간식'처럼 넓은 말만 여기서 받는다 — 종류를 모른다고 다시 물었다.
    """
    from app.services.chat import cond_change, first_read
    from app.services.chat.budget import parse_budget

    s = state or {}
    if not s.get("seen") or not _CAP_MOVED.match(_t(text)):
        return None
    if _last_stage(s) not in ("shop_broad", "shop_who"):
        if not one_list(s) or reader and first_read.kind_ok(cond_change.food_of(s), []):
            return None
    b = parse_budget(text)
    if not (b and b.get("max") and not b.get("none") and not b.get("min")):
        return None
    return f"예산 {b['label'].replace(' 정도', ' 이하')}로 해줘"


def _only_budget(t: str) -> bool:
    """금액만 말했거나 '이제 살 제품 찾아줘'처럼 무엇을 살지 이름이 없는 말 — 마지막 문장에서 금액 말을 떼고 남는 낱말이 없는가."""
    from app.services.chat.budget import parse_budget

    b = parse_budget(t)
    if not (b and b.get("max") and not b.get("none")):
        return False
    parts = [x for x in re.split(r"[.,!?](?!\d)", _t(t)) if x.strip()]
    if len(parts) > 1 and re.search(r"(?:음식|종류)\S*\s*.{0,8}비교", parts[0]):     # '지금까지는 음식 종류 비교였고, 이제 …'
        parts = parts[1:]
    return not re.sub(r"\s+", "", _MONEY_TALK.sub(" ", " ".join(parts)))


def hot_top(items: list[dict], until: str | None) -> str:
    """상황 추천과 나란히 두는 급상승 목록 — 두 목록을 섞지 않는다."""
    if not items:
        return "**요즘 검색이 늘어난 것**\n지금은 자료를 불러오지 못했어요."
    rows = "\n".join(f"- **{it.get('display') or it['keyword']}** — {_up(it)}" for it in items[:4])
    return f"**요즘 검색이 늘어난 것** ({_day(until)}까지 자료)\n{rows}\n\n검색이 늘었다는 뜻일 뿐 맛있다거나 그날에 어울린다는 뜻은 아니에요."


def hot_live(state: dict) -> bool:
    """늘어난 목록 이야기(hot_*)를 하고 나서 아직 상품을 찾지 않았는가 — 사이에 못 알아들은 답이 끼어도 이어진다."""
    stages = [str((x or {}).get("stage") or "") for x in (state.get("turns") or [])[-8:]]
    i = max((n for n, s in enumerate(stages) if s.startswith("hot_")), default=None)
    return i is not None and all(s.startswith(("hot_", "list_hot", "follow_unclear", "clarify", "kinds_", "menu_", "domain_", "occ_")) for s in stages[i:])


def hot_budget(items: list[dict], h: dict, conds: dict) -> tuple[str, list[str]]:
    """늘어난 목록 이야기 뒤의 예산 — 아직 무엇을 살지 정하지 않았으니 보던 다른 상품(기름 등)을 값으로 거르지 않는다."""
    meals = [it for it in items if is_meal(it["keyword"])]
    from app.services.chat import hot_talk

    if h.get("no_noodle"):
        meals = hot_talk._pool(items, h)
    pool = (meals or ([] if h.get("meal_only") else items))[:3]
    md = f"네, 예산은 **{'배송비까지 ' if conds.get('with_ship') else ''}{conds.get('budget') or '말씀하신 금액'}**로 기억할게요. 아직 **어떤 음식**을 살지 정하지 않으셔서 상품은 찾지 않았어요."
    if pool:
        md += "\n\n보던 목록에서는 이런 것이 있어요.\n" + "\n".join(f"- **{it['keyword']}** — {_up(it)}" for it in pool)
        if kept := hot_talk.lines(h):
            md += f"\n\n기억한 조건: {' · '.join(kept)}"
        md += "\n\n**어느 것으로 찾을까요?** 다른 음식 이름을 말씀하셔도 돼요."
        return md, [f"{it['keyword']} 찾아줘" for it in pool]
    return md + "\n\n늘어난 목록에는 한 끼로 드실 만한 것이 없어요. **드시고 싶은 음식**을 말씀해 주세요.", ["국밥 찾아줘", "덮밥 찾아줘"]


def hot_read(text: str) -> str | None:
    """'split'(늘어난 것·원래 많은 것) · 'meal'(한 끼만) · 'compare'(비슷한 두 종류) · 'alt'(안 뜨는 대안) · None."""
    t = _t(text)
    if not t or len(t) > 90:
        return None
    if re.search(r"늘어난|늘은|오른|증가", t) and re.search(r"원래|검색\s*(?:량\S{0,2}\s*)?많|평소", t):
        return "split"
    if re.search(r"안\s*뜨|유행\S{0,2}\s*(?:아니|상관)|트렌드\S{0,2}\s*(?:아니|말고)", t) and re.search(
        r"대안|하나|추천|조건", t
    ):
        return "alt"
    if re.search(r"비슷한|비슷", t) and re.search(r"비교|견줘", t):
        return "compare"
    if re.search(r"간식|과자|디저트|주전부리", t) and re.search(r"빼|말고|제외", t) and len(t) <= 30:
        return "meal"
    if re.search(r"한\s*끼|식사|든든|밥\s*(?:될|되)", t) and re.search(r"그\s*중|그중|만|말고|빼", t):
        return "meal"
    return None


def _day(d: str | None) -> str:
    from app.services.chat import hot

    return hot.md_date(d)


def _up(it: dict) -> str:
    return f"평소의 약 {it['times']}배" if it.get("times") else "새로 검색되기 시작"


def hot_answer(kind: str, items: list[dict], until: str | None, h: dict) -> tuple[str, list[str], dict]:
    """급상승 리포트에 적힌 배수·순위만 쓴다. h 는 state['hot'] (고친 것을 돌려준다)."""
    from app.services.chat import kind_compare

    h = dict(h)
    meals = [it for it in items if is_meal(it["keyword"])]
    asks = lambda rows: [it.get("ask") or f"{it['keyword']} 추천해줘" for it in rows[:4]]  # noqa: E731
    if kind == "split":
        up = sorted([it for it in items if it.get("times")], key=lambda it: -float(it["times"]))[:5]
        big = sorted([it for it in items if it.get("rank")], key=lambda it: int(it["rank"]))[:5]
        md = (
            f"서로 다른 숫자라서 따로 적었어요 ({_day(until)}까지 자료).\n\n**관심이 늘어난 것** (평소와 견준 검색량)\n"
        )
        md += "\n".join(f"- **{it['keyword']}** — {_up(it)}" for it in up) or "- 자료가 없어요"
        md += "\n\n**지금 많이 찾는 편인 것** (네이버 식품 검색어 순위, 숫자가 작을수록 많이 찾음)\n"
        md += "\n".join(f"- **{it['keyword']}** — {it['rank']}위" for it in big) or "- 순위 자료가 없어요"
        md += (
            "\n\n둘째 목록은 검색이 늘어난 식품 안에서만 순위를 본 것이에요. 늘 많이 찾는 식품 전체의 순위는 아니에요."
        )
        return md, asks(up), h
    if kind == "meal":
        h["meal_only"] = True
        if not meals:
            md = "지금 늘어난 목록에는 **한 끼로 드실 만한 음식이 없어요.** 억지로 끼워 넣지 않을게요. 유행과 상관없이 든든한 한 끼로 보시려면 말씀해 주세요."
            return md, ["안 뜨더라도 든든한 한 끼 하나 추천해줘"], h
        md = f"늘어난 목록에서 **한 끼로 먹는 것만** 남기고 과자·디저트·재료는 뺐어요 ({_day(until)}까지 자료).\n"
        md += "\n".join(f"- **{it['keyword']}** — {_up(it)}" for it in meals[:5])
        return md + "\n\n얼마나 든든한지는 양과 구성에 따라 달라 제품에서 확인해 주세요.", asks(meals), h
    if kind == "compare":
        kinds = list(dict.fromkeys(v for it in meals for k, v in _KIND.items() if it["keyword"].endswith(k)))[:2]
        if len(kinds) == 2:
            md, chips = kind_compare.answer({"names": kinds, "kind": "pair"}, "비교")
            return "지금 늘어난 목록에서 비슷하게 먹는 두 종류를 골랐어요. " + md, chips, h
        found = f" 한 끼로 볼 만한 것은 {', '.join(it['keyword'] for it in meals[:3])}이에요." if meals else ""
        md, chips = kind_compare.answer({"names": ["국밥", "덮밥"], "kind": "pair"}, "비교")
        return (
            f"늘어난 목록 안에서는 **비슷하게 먹는 두 종류가 부족해요.**{found}\n\n대신 검색이 늘어난 것과 상관없는 **일반 한 끼** 두 가지로 견줘 볼게요. {md}",
            chips,
            h,
        )
    top = (meals or ([] if h.get("meal_only") else items))[:1]
    md = "두 가지를 섞지 않고 따로 적을게요.\n\n**검색이 늘어난 것에서**\n"
    md += (
        "\n".join(f"- **{it['keyword']}** — {_up(it)} ({_day(until)}까지)" for it in top)
        or "- 말씀하신 조건(든든한 한 끼)에 맞는 것이 없어요"
    )
    md += "\n\n**유행과 상관없이 조건에 맞춘 것**\n- **국밥** — 데우는 제품이 많고 밥과 국물을 함께 먹는 한 끼예요. 요즘 뜬다는 근거로 고른 것이 아니에요. 늘어난 목록에 없을 뿐, 인기가 없다는 뜻도 아니에요."
    return md, [*asks(top), "국밥 찾아줘"], h
