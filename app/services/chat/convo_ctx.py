"""2026-12-08 사용자 결정(GPT 예시 50개 점검 다음 단계): 대화에서 고객이 바꾼 것·유지한 것을 한곳에서 읽는다.

지금까지 따로 있던 기억(김장 `kimchi_ctx` · 떡에 감싸는 과일 `wrap_dish` · 말한 양 `said_kg` · 용도 `purpose`)을
이 모듈이 함께 읽고, 이어지는 말이 무엇을 바꾸는지 판단한다:
  - 김장: '배추는 이미 샀어'·'마늘이랑 액젓은 집에 있어'(보유) · '젓갈은 안 넣을래'(빼기) · '20kg 말고 10kg만 할래'(양) ·
    '젓갈 맛은 너무 강하지 않게'(선호) · '양념은 만들어진 걸 사고 싶어'(완성 양념)
  - 떡에 감싸는 과일: '딸기는 단 게 좋아'(선호 — 용도 유지) · '잼은 안 넣을 거야'(빼기 — 생과일 방식 유지)
쇼핑으로 시작한 김장('김장용 절임배추 20kg 추천해줘')도 김장 맥락으로 이어 받는다.
"""

from __future__ import annotations

import re

from app.services.chat import kimchi_plan

# ── 김장 ──────────────────────────────────────────────────────────────────────
_HAVE = re.compile(r"^(?P<items>[가-힣A-Za-z ,·]{1,30}?)\s*(?:은|는|도|이|가)?\s*(?:이미\s*|벌써\s*)?"
                   r"(?:집에\s*)?(?:있어|있어요|있음|있습니다|있으니까?|샀어|샀어요|샀음|샀으니|구했어|준비했어|있다)\s*[.!~]*$")
_SKIP = re.compile(r"^(?P<items>[가-힣A-Za-z ,·]{1,30}?)\s*(?:은|는)?\s*(?:안\s*넣을|빼(?:고|\s*줘|줘|주세요|\s*주세요)|"
                   r"안\s*(?:쓸|살)|필요\s*없)\S*\s*[.!~]*$")
_KG_CHANGE = re.compile(r"(?:(?P<a>\d{1,3}(?:\.\d)?)\s*(?:kg|킬로|키로)\s*(?:말고|대신|아니고|에서)\s*)?(?P<b>\d{1,3}(?:\.\d)?)\s*"
                        r"(?:kg|킬로|키로)\s*(?:만|으로|로)?\s*(?:할래|할게|하려고|할\s*거|바꿔|해\s*줘|할래요|할게요)", re.I)
_PREF = re.compile(r"(?P<what>젓갈|액젓|짠맛|매운맛|고춧가루|마늘|생강|단맛|신맛)\s*(?:맛)?\s*(?:은|는|이|가)?\s*"
                   r"(?:너무\s*)?(?:강하지\s*않게|세지\s*않게|약하게|덜|적게|줄여|순하게|안\s*맵게|덜\s*짜게)")
_READY = re.compile(r"(?:양념|김장\s*양념|김치\s*양념)\s*(?:은|는)?\s*(?:만들어\s*진|완성|시판)\S*\s*(?:걸|거|것|제품)?\s*"
                    r"(?:으로|로)?\s*(?:사고|살래|살게|쓸래|쓸게|할래)")
_SPLIT = re.compile(r"\s*(?:이랑|랑|하고|과|와|,|·|및|\s)\s*")


def kimchi_ctx(state: dict) -> dict | None:
    """김장 맥락 — 저장된 kimchi_ctx, 없으면 앞 대화(김장 말·절임배추 검색)에서 만든다."""
    if ctx := state.get("kimchi_ctx"):
        return ctx
    turns = list(state.get("turns") or [])
    seen = [s.get("query") or "" for s in state.get("seen") or []]
    if state.get("kimchi_parked"):
        # 2026-12-10: 김장 목록을 보관했으면 보관 뒤의 말만 읽는다 (보관한 조건이 새 요리에 번지지 않게)
        cut = max((i for i, t in enumerate(turns) if t.get("park")), default=-1)
        turns, seen = turns[cut + 1:], []
    texts = [t.get("text") or "" for t in turns]
    if not any("김장" in t for t in texts) and not any("절임배추" in re.sub(r"\s+", "", q) for q in seen):
        return None
    from app.services.recipe_chat import recipe_research as rr

    kg = (state.get("said_kg") or {}).get("절임배추") or (state.get("said_kg") or {}).get("배추")
    if kg is None:
        for t in reversed(texts + seen):
            if "배추" in t and (kg := kimchi_plan.amount_kg(t)):
                break
    reg = next((r for t in reversed(texts) if (r := rr.region_of(t))), None)
    shown = ["절임배추"] if any("절임배추" in re.sub(r"\s+", "", q) for q in seen) else []
    return {"kimchi": "배추김치", "main": "절임배추", "main_kg": kg, "region": reg[0] if reg else None,
            "shown": shown, "tried": list(shown), "derived": True}


def eun(word: str) -> str:
    """받침에 맞는 '은/는' ('마늘·액젓은' · '배추는')."""
    ch = (word or " ")[-1]
    return "은" if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else "는"


def _items(raw: str) -> list[str]:
    raw = re.sub(r"^(?:그리고|그럼|아|음)\s*", "", raw or "").strip()
    return [w for w in (x.strip() for x in _SPLIT.split(raw)) if 1 <= len(w) <= 8]


_STYLE = re.compile(r"(?:식|식으로|방식으로|스타일로)\s*(?:할게|할래|하려고|할\s*거|담글게|담글래|담그려고|해\s*줘|"
                    r"갈게|가자|하자)?\s*요?\s*[.!~]*$")
_AMOUNT = re.compile(r"^(?:(?P<item>[가-힣]{1,6})\s*(?:은|는|이|가|도)?\s*)?(?:약|대략|한)?\s*(?P<n>\d{1,4}(?:\.\d)?)\s*"
                     r"(?P<u>g|kg|킬로|키로|쪽|통|접|컵|개|봉지?|병)\s*(?:정도|쯤|가량)?\s*(?:있어요?|있음|있습니다|정도|쯤)?\s*[.!~]*$", re.I)


_ORIGIN = re.compile(r"^(?P<place>[가-힣]{2,6}?)(?:산|에서\s*난)?\s*(?P<item>고춧가루|고추가루|절임배추|배추|마늘|새우젓|멸치액젓|액젓|"
                     r"천일염|소금|생강|쪽파|갓|무)\s*(?:으로|로|를|을|는)?\s*(?:할게|할래|쓸게|쓸래|살게|살래|쓸\s*거|할\s*거)\S*\s*[.!~]*$")


def kimchi_intent(text: str, ctx: dict | None = None) -> dict | None:
    t = " ".join((text or "").split())
    # 2026-12-22: '마늘은 집에 있고 젓갈은 아직 없어. …' — 있다고 한 재료를 상품으로 찾았다. 있는 것부터 받는다
    if len(t) <= 80 and (m := re.match(r"^(?P<items>[가-힣 ,·]{1,20}?)(?:은|는|도)\s*(?:이미\s*)?집에\s*(?:다\s*)?있고\s", t)):
        t = f"{m['items']}은 집에 있어"
    if not t or len(t) > 40:
        return None
    # 2026-12-09 GPT 검토: '전라도식으로 할게' — 담그는 방식 바꾸기 (상품 검색 아님)
    if len(t) <= 25 and _STYLE.search(t) and not re.search(r"김치\s*(?:추천|사|살)|추천|찾아", t):
        from app.services.recipe_chat import recipe_research as rr

        if reg := rr.region_of(t):
            from app.services.region import engine

            sub = engine.sub_place(t)
            return {"kind": "region", "region": reg[0], **({"place": sub.short} if sub else {})}
    # 2026-12-10 GPT 검토(지역 엔진): '순창 고춧가루로 할게' — 그 재료의 산지 조건만 (완제품 김치·특산물 재료 추가 아님)
    if m := _ORIGIN.match(t):
        from app.services.region import engine

        if (ms := engine.find(m["place"])) and ms[0].place:
            return {"kind": "origin", "item": m["item"].replace("고추가루", "고춧가루"), "place": ms[0].place.short}
    # '마늘은 대략 얼마나 있으세요?'의 답 — '500g 정도' · '마늘 1kg 있어'
    if (m := _AMOUNT.match(t)) and ((ctx or {}).get("ask_amount") or m["item"]):
        unit = {"킬로": "kg", "키로": "kg"}.get(m["u"], m["u"])
        return {"kind": "amount", "item": m["item"], "n": float(m["n"]), "unit": unit}
    if _READY.search(t):
        return {"kind": "ready_made"}
    if m := _KG_CHANGE.search(t):
        return {"kind": "kg", "kg": float(m["b"]), "was": float(m["a"]) if m["a"] else None}
    if m := _PREF.search(t):
        return {"kind": "pref", "what": m["what"], "text": t}
    if m := _HAVE.match(t):
        if items := _items(m["items"]):
            # 2026-12-10 GPT 검토: '서산 마늘은 집에 있어' — 보유 + 고객이 말한 산지 ('서산'을 모르는 재료로 보지 않는다)
            from app.services.region import engine

            clean, origins, place = [], {}, None
            for w in items:
                ms = engine.find(w)
                if ms and ms[0].start == 0 and ms[0].end == len(w) and ms[0].place and ms[0].place.level in ("시", "군", "광역"):
                    place = ms[0].place.short
                    continue
                if ms and ms[0].start == 0 and ms[0].place and ms[0].place.level in ("시", "군") and w[ms[0].end:] == "산":
                    place = ms[0].place.short                                         # '의성산 마늘'
                    continue
                if ms and ms[0].start == 0 and ms[0].place and ms[0].place.level in ("시", "군") and len(w) > ms[0].end:
                    origins[w[ms[0].end:].lstrip("산 ")] = ms[0].place.short      # '서산마늘'
                    clean.append(w[ms[0].end:].lstrip("산 "))
                    continue
                if place:
                    origins[w] = place
                    place = None
                clean.append(w)
            if clean:
                return {"kind": "have", "items": clean, **({"origins": origins} if origins else {})}
    if m := _SKIP.match(t):
        if items := _items(m["items"]):
            return {"kind": "skip", "items": items}
    return None


def match_queries(items: list[str], plan: dict) -> tuple[list[str], bool]:
    """고객이 말한 재료 이름 → 재료 검색어들, 주재료(배추)를 말했는지."""
    rows = kimchi_plan.all_ingredients(plan)
    out, main = [], False
    alias = {"젓갈": "젓", "고추가루": "고춧가루", "파": "쪽파"}
    for it in items:
        flat = re.sub(r"\s+", "", it)
        if flat in alias:
            out += [q for name, q, _m in rows if alias[flat] in name]
            continue
        if "배추" in flat:
            main = True
            continue
        for name, q, must in rows:
            if flat in (name, q) or flat in name or name in flat or re.search(must, flat):
                out.append(q)
    return list(dict.fromkeys(out)), main


# ── 떡에 감싸는 과일 (wrap_dish) ─────────────────────────────────────────────────
_WRAP_SWEET = re.compile(r"(?:단|달콤한|달달한|단맛\s*나는|안\s*신|덜\s*신|신맛\s*적은)\s*(?:게|걸|거|것|딸기|편이)\s*(?:가\s*)?(?:좋|낫|원해)"
                         # 2026-12-16 실제 서버: '단맛이 좋은 걸로, 잼은 빼고' 를 둘 다 읽지 못했다
                         r"|단맛\s*(?:이|은)?\s*(?:좋은|강한|높은|많은|진한)|(?:더\s*)?(?:단|달콤한|달달한)\s*(?:걸로|거로|것으로)")
_WRAP_SKIP = re.compile(r"(?P<x>잼|시럽|크림|앙금|생크림|연유)\s*(?:은|는)?\s*(?:안\s*넣|빼|필요\s*없|안\s*쓸)")


def wrap_intent(text: str, wrap: dict | None) -> dict | None:
    if not wrap or not wrap.get("use"):
        return None
    t = " ".join((text or "").split())
    if not t or len(t) > 30:
        return None
    skip, sweet = _WRAP_SKIP.search(t), _WRAP_SWEET.search(t)
    if skip and sweet:                              # 한 문장에 두 조건 — 빼기를 기억하고 단맛 쪽으로 답한다
        return {"kind": "sweet", "skip": skip["x"]}
    if skip:
        return {"kind": "skip", "what": skip["x"]}
    if sweet:
        return {"kind": "sweet"}
    return None


# ── 화면 '지금 조건' (2026-12-08 사용자: 화면에서도 보여 주세요) ─────────────────────────────
HINT = "바꾸려면 말씀해 주세요 — 예: '10kg로 바꿔줘'·'마늘은 집에 있어'"


def kimchi_conditions(ctx: dict | None) -> list[str]:
    if not ctx:
        return []
    out = []
    if ctx.get("main_kg"):
        out.append(f"{ctx.get('main') or '절임배추'} {ctx['main_kg']:g}kg")
    if ctx.get("region"):
        out.append(f"{ctx['region']}식")
    out.append("완성 양념" if ctx.get("ready_made") else "직접 담그기")
    if ctx.get("main_bought"):
        out.append(f"{ctx.get('main') or '배추'} 구매 완료")
    if have := ctx.get("have_said") or ctx.get("have"):
        out.append("·".join(have[:4]) + " 있음")
    if skip := ctx.get("skip_said") or ctx.get("skip"):
        out.append("·".join(skip[:4]) + " 빼기")
    for item, place in (ctx.get("origin") or {}).items():
        out.append(f"{item} {place}산 표기")
    for p in ctx.get("prefs") or []:
        if m := _PREF.search(p):
            out.append(f"{m['what']} 맛 덜 진하게")
    return list(dict.fromkeys(out))


def wrap_conditions(wrap: dict | None) -> list[str]:
    if not wrap or not wrap.get("use"):
        return []
    out = [f"{wrap['use']}용 {wrap.get('food') or '과일'}", f"생{wrap.get('food') or '과일'} 그대로"]
    if wrap.get("taste"):
        out.append("단맛 선호 · 신맛 적게")
    if wrap.get("no"):
        out.append("·".join(wrap["no"]) + " 빼기")
    return out
