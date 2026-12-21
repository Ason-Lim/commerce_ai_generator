"""열린 스테이크 레시피의 이어지는 상담 — 시간·확인할 것·사람별 굽기·소스·곁들임·최종 계획 (2026-12-21 사용자 PDF '스테이크').

무엇이 잘못됐나: '시간만 딱 말해줘'부터 '최종 계획을 나눠줘'까지 거의 모두 '정확히 알아듣지 못했어요'(예시는 '실파 없어요'·'눅눅해요')였다.

- 답은 열린 레시피의 순서·시간·온도와 손님이 말한 것(state['recipe_facts'])으로만 만든다. 말하지 않은 것은 '아직 모름'으로 둔다.
- 굽기 정도는 시간으로 약속하지 않는다 — 두께를 모르면 온도계로 확인하는 쪽으로 안내하고, 안전 온도는 레시피에 적힌 값을 그대로 쓴다.
- recipe_facts 는 그 레시피에만 붙는다 (recipe_id 가 다르면 비운다). AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services.recipe_chat import ingredient_facts as facts_mod

_TIME = re.compile(r"시간만|시간\S{0,2}\s*(?:딱|알려|말해)|몇\s*분\s*(?:굽|구워|익혀)")
_NO_THICK = re.compile(r"두께\S{0,2}\s*(?:잘\s*)?(?:모르|몰라|안\s*재)")
_ASK_ME = re.compile(
    r"(?:확인할|물어볼|궁금한)\s*(?:것|거|게)\S{0,2}\s*(?:먼저\s*|부터\s*)?(?:물어|질문)|(?:먼저|부터)\s*물어\s*봐"
)
_NO_RED = re.compile(
    r"(?:붉은|빨간|핏)\S{0,3}\s*.{0,8}(?:싫|별로|못\s*먹|안\s*좋|없)|(?:완전히|바싹|다)\s*익(?:힌|혀)|웰던"
)
_WHO = re.compile(r"한\s*명|한\s*사람|남편|아내|아이|엄마|아빠|친구|손님|동생|다른\s*(?:한\s*)?(?:명|사람)")
_MINE = re.compile(
    r"(?:내|제|나|저)\s*(?:거|건|것|껀|꺼|는|은)\S{0,2}\s*(?:따로|(?P<done>레어|미디엄\s*레어|미디엄\s*웰던|미디엄|웰던))"
)
_NO_WINE = re.compile(r"(?:와인|술|알코올)\S{0,2}\s*(?:없이|빼|말고|안\s*(?:써|쓰|넣))")
_NOT_SWEET = re.compile(r"(?:달콤|단맛|달달|단)\S{0,2}\s*(?:거|건|것|소스)?\S{0,2}\s*(?:싫|별로|말고|빼)|달지\s*않")
_SIDES = re.compile(r"곁들|사이드|(?:다른\s*걸로|채소로)\s*(?:보완|채워)")
_PLAN = re.compile(
    r"(?:최종|전체|마지막)\s*(?:계획|정리|순서)|(?:공통|사람별|각자)\S{0,2}\s*.{0,14}(?:나눠|정리)|계획\S{0,2}\s*(?:정리|나눠|짜)"
)
_PAN = re.compile(
    r"(?:프라이팬|후라이팬|팬)\S{0,2}\s*(?:만|밖에|뿐|하나)|(?:오븐|그릴|에어\s*프라이어)\S{0,2}\s*(?:은|는|이|도)?\s*없"
)
_PEOPLE = re.compile(
    r"(\d{1,2}|한|두|세|네|다섯|여섯)\s*(?:명|사람|인분?)\S{0,3}\s*(?:으로\s*)?(?:바뀌|바꿔|늘|줄|됐|되었|이\s*됐)"
)
_N = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6}
_ENOUGH = re.compile(
    r"고기\S{0,2}\s*(?:양\S{0,2}\s*)?(?:더\s*)?(?:사야|필요|부족|모자|충분|괜찮|되)\S{0,3}\s*(?:해|하|할|한|돼|되)?\S{0,3}\s*\?"
)
_BUYING = re.compile(r"추천\s*해|찾아\s*줘|상품|제품|사고\s*싶|얼마")


def applies(entry) -> bool:
    return (
        entry is not None and "스테이크" in (entry.title or "") and facts_mod.main_meat(entry.materials()) is not None
    )


def read(text: str) -> dict | None:
    """이번 말에서 읽은 것 — 바뀐 조건(eater·mine·sauce·pan·people)과 부탁(time·ask·sides·plan). 없으면 None."""
    t = " ".join((text or "").split())
    if not 3 <= len(t) <= 80 or _BUYING.search(t):
        return None
    out: dict = {}
    if m := _PEOPLE.search(t):
        n = int(_N.get(m[1]) or m[1])
        if 1 <= n <= 20:
            out["people"] = n
    if _WHO.search(t) and _NO_RED.search(t):
        out["eater"] = {"who": _WHO.search(t)[0], "want": "붉은 기 없이"}
    if m := _MINE.search(t):
        out["mine"] = re.sub(r"\s+", " ", m["done"]) if m["done"] else "따로"
    if _NO_WINE.search(t):
        out["no_wine"] = True
    if _NOT_SWEET.search(t) and (out.get("no_wine") or "소스" in t):
        out["not_sweet"] = True
    if _PAN.search(t):
        out["pan"] = True
    if _NO_THICK.search(t):
        out["thick_unknown"] = True
    if _ENOUGH.search(t):
        out["enough"] = True
    ask = next(
        (k for k, rx in (("plan", _PLAN), ("ask", _ASK_ME), ("time", _TIME), ("sides", _SIDES)) if rx.search(t)), None
    )
    if ask:
        out["ask"] = ask
    return out or None


# ── 답 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _won_ga(word: str) -> str:
    c = ord(word[-1]) - 0xAC00
    return "이" if 0 <= c < 11172 and c % 28 else "가"


def _temp(steps: list[str]) -> str | None:
    m = re.search(r"\d{2,3}\s*(?:℃|도)", " ".join(steps))
    return m[0].replace("도", "℃").replace(" ", "") if m else None


def times(steps: list[str]) -> list[str]:
    """레시피 순서에 적힌 시간만 — ['팬 달구기 1~2분', '한 면 2~3분 → 뒤집어 2~3분', …]."""
    out = []
    for s in steps:
        ts = re.findall(r"\d+(?:\s*~\s*\d+)?\s*(?:분|초)", s)
        if not ts:
            continue
        name = (
            "뒤집어 가며 굽기"
            if "뒤집" in s
            else "팬 달구기"
            if re.search(r"달군|달궈|예열", s)
            else "썰기 전에 두기"
            if re.search(r"두었|쉬|휴지|레스팅", s)
            else "불을 줄여 마무리"
            if re.search(r"약불|줄이|버터", s)
            else "굽기"
        )
        out.append(f"{name}: **{' + '.join(ts)}**")
    return out


def meat_line(entry, rf: dict, stock: dict | None) -> tuple[str, str | None]:
    """('부채살', '400g 두 조각') — 손님이 쓰는 고기 이름과 양."""
    m, _kind = facts_mod.main_meat(entry.materials())
    sw = (rf.get("swap") or {}).get(m["name"]) or {}
    pc = sw.get("pieces")
    amount = ((stock or {}).get(m["name"]) or {}).get("stock")
    said = " ".join(x for x in (amount, f"{pc}조각" if pc else None) if x)
    return sw.get("use") or m["name"], said or None


def known(entry, rf: dict, stock: dict | None, servings: int | None) -> list[str]:
    name, said = meat_line(entry, rf, stock)
    out = [f"{servings}인분"] if servings else []
    if said:
        out.append(f"{name} {said}")
    for k, v in (stock or {}).items():
        if v.get("status") == "absent":
            out.append(f"{k} 없음")
        elif v.get("status") in ("have", "enough") and not v.get("stock"):
            out.append(f"{k} 있음")
    if rf.get("no_buy"):
        out.append("·".join(rf["no_buy"]) + " 안 사기")
    if rf.get("pan"):
        out.append("도구는 프라이팬")
    out += [f"{e['who']}은 {e['want']}" for e in rf.get("eaters") or []]
    if rf.get("mine"):
        out.append("본인 것은 따로 굽기" if rf["mine"] == "따로" else f"본인 것은 {rf['mine']}")
    if rf.get("sauce"):
        out.append("소스는 " + "·".join(rf["sauce"]))
    if rf.get("thick_unknown"):
        out.append("두께 모름")
    return out


def questions(rf: dict) -> list[tuple[str, list[str]]]:
    """아직 모르는 것 — 결과가 많이 달라지는 순서로."""
    out = []
    if not rf.get("eaters") and not rf.get("mine"):
        out.append(
            ("두 분 다 같은 굽기로 드시나요? 속에 붉은 기가 남아도 괜찮으신가요?", ["둘 다 붉은 기 없이 익혀 줘"])
        )
    elif rf.get("mine") == "따로":
        out.append(("본인 고기는 어느 정도로 구울까요?", ["내 건 미디엄", "내 건 웰던"]))
    if not rf.get("sauce"):
        out.append(("소스를 곁들이실 건가요, 소금·후추로만 드실 건가요?", ["소스는 와인 없이"]))
    return out


def ask_md(entry, rf: dict, stock, servings) -> tuple[str, list[str]]:
    have = known(entry, rf, stock, servings)
    qs = questions(rf)
    head = f"이미 말씀하신 것({' · '.join(have)})은 다시 묻지 않을게요.\n\n" if have else ""
    if not qs:
        return head + "더 여쭤볼 것은 없어요. 바로 계획으로 정리해 드릴까요?", ["최종 계획으로 정리해 줘"]
    return head + f"먼저 하나만 확인할게요. **{qs[0][0]}**", qs[0][1]


def time_md(entry, rf: dict) -> str:
    steps = entry.step_texts()
    rows = times(steps)
    if not rows:
        return "이 레시피에는 굽는 시간이 적혀 있지 않아요. 시간을 짐작해서 말씀드리지 않을게요."
    thick = next((m[0] for s in steps if (m := re.search(r"두께\s*[\d~.]+\s*cm", s))), None)
    temp = _temp(steps)
    out = "\n".join(f"- {r}" for r in rows)
    out += f"\n\n이 시간은 **{thick}** 고기 기준이에요." if thick else ""
    if rf.get("thick_unknown"):
        out += " 두께를 모르시면 시간만으로는 맞출 수 없어요."
    if temp:
        out += f" 가장 두꺼운 곳의 중심 온도가 **{temp} 이상**인지로 확인하세요."
    return out


def eater_md(entry, rf: dict) -> str:
    temp = _temp(entry.step_texts())
    rows = [f"- **{e['who']}**: {e['want']} — 먼저 팬에 올리고 더 오래 익혀요." for e in rf.get("eaters") or []]
    if rf.get("mine"):
        rows.append(
            "- **본인**: 따로 구워요. 원하시는 굽기는 아직 몰라요."
            if rf["mine"] == "따로"
            else f"- **본인**: {rf['mine']}{'으로' if _won_ga(rf['mine']) == '이' else '로'} 따로 구워요."
        )
    tail = (
        f"\n\n색만으로는 익은 정도를 알 수 없어요. 레시피 기준은 누구 것이든 중심 온도 {temp} 이상이에요."
        if temp
        else ""
    )
    return "굽기를 사람별로 나눠 적었어요.\n" + "\n".join(rows) + tail


def sauce_md(rf: dict) -> str:
    said = "·".join(rf.get("sauce") or [])
    return (
        f"소스 조건을 **{said}**{'으로' if _won_ga(said) == '이' else '로'} 적었어요.\n"
        "- 가장 간단하게: 고기를 구운 팬에 마늘을 볶고 소금·후추로 간해서 끼얹기\n"
        "- 짭짤하게: 같은 팬에 간장 1작은술과 물 2큰술을 넣고 잠깐 끓이기 (설탕·꿀은 넣지 않아요)\n\n"
        "레시피 원문이 아니라 일반적인 조리 제안이에요."
    )


def people_md(entry, rf: dict, stock, people: int) -> str:
    name, said = meat_line(entry, rf, stock)
    amount = ((stock or {}).get(facts_mod.main_meat(entry.materials())[0]["name"]) or {}).get("stock") or ""
    each = ""
    if m := re.fullmatch(r"(\d+)g", amount):
        each = f" 한 사람에 약 {round(int(m[1]) / people / 10) * 10}g이에요."
    fixed = f"고기는 더 사지 않고 **{name}{' ' + said if said else ''}** 그대로 나눠요.{each}"
    return f"**{people}명**으로 바꿨어요. {fixed} 모자란 양은 곁들임으로 채우면 돼요."


def enough_md(entry, rf: dict, stock, servings: int | None) -> str:
    """'고기 더 사야 해?' — 말씀하신 양과 레시피 필요량만 견준다. 양을 모르면 묻는다."""
    m, _k = facts_mod.main_meat(entry.materials())
    row = (stock or {}).get(m["name"]) or {}
    name, said = meat_line(entry, rf, stock)
    need = row.get("need")
    if not row.get("stock"):
        return f"**{name}** 양을 아직 몰라요. 몇 g 있는지 알려 주시면 필요한 양과 견줘 볼게요."
    a, b = re.fullmatch(r"([\d.]+)\s*g", row["stock"]), re.search(r"([\d.]+)\s*g", str(need or ""))
    who = f"{servings}인분" if servings else "이 레시피"
    if not a or not b:
        return f"**{name} {said}**이 있다고 하셨는데, 필요한 양과 단위가 달라 충분한지는 판단하지 못했어요."
    gap = float(a[1]) - float(b[1])
    if gap >= 0:
        return f"더 사지 않으셔도 돼요. **{name} {said}**이고, {who}에 필요한 양은 {b[1]}g이에요."
    tail = (
        " 고기는 더 사지 않기로 하셔서, 곁들임으로 채우는 쪽으로 볼게요."
        if m["name"] in (rf.get("no_buy") or [])
        else " 더 사거나 곁들임으로 채우시면 돼요."
    )
    return f"레시피 기준으로는 {-gap:g}g 모자라요. **{name} {said}**이고, {who}에 필요한 양은 {b[1]}g이에요.{tail}"


def sides_md(entry, rf: dict, stock) -> str:
    name, said = meat_line(entry, rf, stock)
    return (
        f"**{name}{' ' + said if said else ''}**은 그대로 두고 곁들임으로 양을 채울게요.\n"
        "- 든든하게: 감자(삶아서 팬에 노릇하게) 또는 밥·빵\n"
        "- 고기 구운 팬에 바로: 버섯·양파·마늘\n"
        "- 산뜻하게: 잎채소나 토마토\n\n"
        "집에 있는 것을 알려 주시면 그걸로 정할게요. 상품은 찾지 않았어요."
    )


def pan_md(entry) -> str:
    return (
        "프라이팬만 있어도 돼요. 이 레시피는 오븐 없이 팬에서 끝나요.\n"
        "- 굽기 전에 고기 겉의 물기를 닦아요.\n"
        "- 팬을 충분히 달군 뒤 올리고, 한 번에 여러 조각을 붙여 놓지 않아요.\n"
        "- 다 구운 뒤 바로 썰지 않고 잠깐 두어요."
    )


def plan_md(entry, rf: dict, stock, servings: int | None) -> str:
    """공통 준비 · 사람별 굽기 · 소스와 곁들임 · 아직 모르는 것."""
    m, _k = facts_mod.main_meat(entry.materials())
    gone = [k for k, v in (stock or {}).items() if v.get("status") == "absent"]
    gone += [
        n
        for n in rf.get("no_buy") or []
        if n not in gone and n != m["name"] and not (stock or {}).get(n, {}).get("stock")
    ]
    use = {k: v["use"] for k, v in (rf.get("swap") or {}).items() if v.get("use")}
    steps = facts_mod.adapt_steps(entry.step_texts(), use, gone)
    name, said = meat_line(entry, rf, stock)
    cook = next((i for i, s in enumerate(steps) if re.search(r"올려|굽|구워", s)), len(steps))
    out = [f"**{servings}명** 기준 계획이에요." if servings else "지금까지 정한 계획이에요.", "", "**공통 준비**"]
    out.append(
        f"- 고기: {name}{' ' + said if said else ' (양 미확인)'}"
        + (" · 더 사지 않아요" if m["name"] in (rf.get("no_buy") or []) else "")
    )
    if gone:
        out.append(f"- {'·'.join(gone)} 없이 해요.")
    out += [f"- {s}" for s in steps[:cook]]
    out += ["", "**굽기**"]
    out += [f"{i}. {s}" for i, s in enumerate(steps[cook:], 1)]
    if rf.get("eaters") or rf.get("mine"):
        out += ["", "**사람별**"]
        out += [f"- {e['who']}: {e['want']}. 먼저 올려 더 오래 익혀요." for e in rf.get("eaters") or []]
        if rf.get("mine"):
            out.append(
                "- 본인: 따로 구워요 (원하는 굽기 미정)."
                if rf["mine"] == "따로"
                else f"- 본인: {rf['mine']}, 따로 구워요."
            )
    if rf.get("sauce") or rf.get("sides"):
        out += ["", "**소스·곁들임**"]
        if rf.get("sauce"):
            out.append(f"- 소스: {'·'.join(rf['sauce'])}")
        if rf.get("sides"):
            out.append("- 곁들임으로 양을 채우기 (종류는 아직 안 정했어요)")
    left = (["고기 두께"] if rf.get("thick_unknown") else []) + (
        ["본인 고기의 굽기"] if rf.get("mine") == "따로" else []
    )
    if left:
        out += ["", "아직 모르는 것: " + " · ".join(left) + "."]
    return "\n".join(out)


def summary_lines(rf: dict | None) -> list[str]:
    """'지금 조건 정리해 줘'에 더할 줄."""
    if not rf:
        return []
    out = []
    for old, v in (rf.get("swap") or {}).items():
        if v.get("use"):
            bits = [f"레시피의 {old} 자리에 **{v['use']}**"]
            if v.get("pieces"):
                bits.append(f"{v['pieces']}조각" + (" (합친 무게로 기록)" if v.get("basis") == "total" else ""))
            out.append("- 고기: " + " · ".join(bits))
    if rf.get("no_buy"):
        out.append("- 사지 않기로 함: " + "·".join(rf["no_buy"]))
    if rf.get("pan"):
        out.append("- 도구: 프라이팬만")
    if rf.get("eaters") or rf.get("mine"):
        bits = [f"{e['who']} {e['want']}" for e in rf.get("eaters") or []]
        if rf.get("mine"):
            bits.append("본인 것은 따로" if rf["mine"] == "따로" else f"본인 것은 {rf['mine']}")
        out.append("- 굽기: " + " · ".join(bits))
    if rf.get("sauce"):
        out.append("- 소스: " + "·".join(rf["sauce"]))
    if rf.get("sides"):
        out.append("- 곁들임으로 양 보완")
    return out
