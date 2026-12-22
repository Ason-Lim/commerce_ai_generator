"""요리 중 말 — 한 곳에서 판정 (2026-12-11 사용자 PDF '지금 조건 정리해 줘' · 재발 방지).

문제: 같은 말('처음 부터 눅눅해요'·'쪽파 사실 집에 없어'·'새우도 다시 넣을래'·'지금 조건 정리해 줘')을
레시피 화면 · 쇼핑 화면 · AI 질문 직후마다 다른 조건으로 판정해, 어느 경로도 받지 않는 빈틈이 생겼다
(12-10: 안전장치는 '조리 팁 경로가 받을 말'로 보고 넘겼는데, 조리 팁 경로는 '바로 앞이 조리 팁일 때만' 받았다).

여기서 한 번만 판정한다 — 지금 요리(anchor)가 있으면 화면과 상관없이:
  summary      '지금 조건 정리해 줘'
  cook         조리 증상·팁 (눅눅·축축·찢어짐 …)  — 요리 이름 없이도
  state_only   상품 이름 없이 상태만 → 되묻기 (상품 검색 금지)
  unhave/have/exclude/reinclude/only — 재료 기록 (이름은 지금 요리의 재료 목록에 있는 것만 인정)
지금 요리: dish_ctx(부침가루·조리 팁·레시피에서 시작). 레시피가 열려 있으면 그 레시피 재료가 기준 목록.
"""

from __future__ import annotations

import re

_SUMMARY = re.compile(
    r"(?:지금|현재|여태|지금까지)?\s*(?:조건|상태|현황|설정|정한\s*것|고른\s*것)\s*(?:들)?\s*(?:을|를|좀)?\s*"
    r"(?:정리|요약|알려|보여)|정리\s*(?:좀\s*)?해\s*줘$|어디까지\s*했"
)
_SHORTAGE = re.compile(
    r"(?:부족한|없는|모자란|살|사야\s*(?:할|하는)|구매할)\s*재료\s*(?:만|들)?\s*(?:좀\s*)?(?:다시\s*)?(?:보여|알려|정리|모아|찾아|추천|골라)"
)
_RECIPE_EDIT = re.compile(r"인분|분량|배로|줄여|늘려|레시피|만드는\s*(?:법|방법)|순서|단계")


def anchor(state: dict) -> str | None:
    from app.services.chat import dish_ctx

    ctx = dish_ctx.current(state)
    if ctx:
        return ctx["dish"]
    tip = state.get("cook_tip") or {}
    return tip.get("dish")


def recipe_open(state: dict) -> bool:
    """레시피 화면이 열려 있고, 그 레시피가 지금 요리의 것인가 (요리를 바꾸면 앞 레시피로 재고를 넘기지 않는다)."""
    if not (state.get("recipe_id") and state.get("mode") == "recipe"):
        return False
    from app.services.chat import dish_ctx

    ctx = dish_ctx.current(state)
    return ctx is None or bool(ctx.get("recipe_items"))


# 2026-12-11 GPT 검토 ⑩ '파전은 그만하고 마른오징어무국 준비할래' — 요리 바꾸기
_SWITCH = re.compile(r"(?:그만|말고|대신|이제|다른\s*요리)\S*\s*(?:하고\s*|이제\s*)?(?P<dish>[가-힣]{2,12}?)\s*(?:을|를|으로|로)?\s*"
                     r"(?:준비할래|준비할게|만들래|만들게|만들\s*거야|할래|해\s*볼래|할게)")


def judge(text: str | None, state: dict) -> tuple | None:
    """(종류, 값[, 손님이 말한 이름]) 또는 None(여기서 받지 않음 — 원래 경로로)."""
    from app.services.chat import cooking_tip, dish_ctx

    t = (text or "").strip()
    if not t:
        return None
    if _SUMMARY.search(t) and len(t) <= 30 and not _SHORTAGE.search(t):     # '부족한 재료만 다시 정리해 줘'는 살 재료 정리
        return ("summary", None)
    if cooking_tip.source_question(t):
        return ("source", None)
    # 2026-12-11 국·찌개 상담 (soup_tip.py) — 문장 속 국·찌개 이름이 먼저, 없으면 지금 요리가 국·찌개일 때
    from app.services.chat import soup_tip

    soup = soup_tip.dish_in(t)
    if not soup and soup_tip.soup_dish(anchor(state)):
        soup = anchor(state)
    if not soup and soup_tip.soup_dish((state.get("cook_note") or {}).get("dish")):
        soup = state["cook_note"]["dish"]          # 앞 차례 국·찌개 상담을 이어 가는 말
    if soup and (sd := soup_tip.detect(t, soup, state.get("cook_note"))):
        return ("soup", sd)
    # 2026-12-11 볶음·고기 구이·생선 구이·면 상담 (dish_tip.py) — 같은 순서: 문장 속 이름 → 지금 요리 → 앞 상담
    from app.services.chat import dish_tip

    other = dish_tip.dish_in(t)
    if not other and dish_tip.group_of(anchor(state)):
        other = anchor(state)
    if not other and dish_tip.group_of((state.get("cook_note") or {}).get("dish")):
        other = state["cook_note"]["dish"]
    if other and (od := dish_tip.detect(t, other, state.get("cook_note"))):
        return ("dish_tip", od)
    # 2026-12-11 사용자 화면: '해물파전을 했는데 처음부터 눅눅하고 가운데가 축축해' — 문장에 요리가 있는데 새 대화라
    #   기억된 요리가 없다고 "어떤 요리를 만들고 계신가요?"로 되물었다. 문장 속 요리가 먼저다.
    named = dish_ctx.find(t) or cooking_tip._dish_of(t)
    if named and cooking_tip.pan_dish(named) and (found := cooking_tip.detect(t, {"dish": named})) and found["kind"] != "tip":
        return ("cook", found)
    if named and cooking_tip.pan_dish(named) and not anchor(state) and cooking_tip.state_only(t) and len(t) <= 20:
        # 2026-12-14 시험 표 빈틈: 새 대화 '해물파전이 눅눅' → 상품 검색. 언제부터인지 모르는 증상은 그것부터 묻는다
        from app.services.kitchen import extract

        if "vague_soggy" in (extract.read(t, {}).get("symptoms") or []):
            return ("state_only", named)
    if _SHORTAGE.search(t):
        return ("shortage", anchor(state))      # 요리를 모르면 그 차례에서 묻는다(검색하지 않음)
    if (sw := _SWITCH.search(t)) and (cur := anchor(state)) and sw["dish"] != cur and not dish_ctx.same(sw["dish"], cur):
        return ("switch", (sw["dish"], cur))
    dish = anchor(state)
    if not dish:
        # 2026-12-11 GPT 검토: 요리 없이 증상만('처음부터 눅눅해요') — 상품 검색으로 넘기지 않고 어떤 요리인지 묻는다
        if cooking_tip.state_only(t) and cooking_tip.detect(t, {"dish": "전"}):
            return ("ask_dish", None)
        return None
    if _RECIPE_EDIT.search(t) and recipe_open(state):
        return None  # 인분·레시피 바꾸기는 레시피가 맡는다
    # 2026-12-11 사용자 질문('마른오징어무국에도 같은 로직?'): 굽기·눅눅함 상담은 전·부침개용 지식이다 — 국·찌개에 내밀지 않는다.
    #   그 밖의 요리는 레시피가 열려 있으면 레시피 상담이, 아니면 아래 '다른 요리 조리 질문'이 받는다
    pan = cooking_tip.pan_dish(dish)
    if pan:
        found = cooking_tip.detect(t, {"dish": dish})
        if found:
            return ("cook", found)
        # 앞 답의 버튼을 나중에 누른 경우('바로 지글지글했어' 뒤 '한동안 조용했어') — 앞 질문의 답을 고친 것으로 읽는다
        if (late := cooking_tip.late_answer(t, dish, state.get("cook_tip") or {})) is not None:
            return ("cook_answer", late)
    ctx = dish_ctx.current(state)
    if ctx:
        if (un := dish_ctx.unhave_items(t)) and (names := dish_ctx.known_names(ctx, un)):
            return ("unhave", names, un)
        back = dish_ctx.reinclude_items(t)
        if back == [] and (gone := dish_ctx.said(ctx, "exclude")):
            return ("reinclude", gone, gone)          # 이름 없이 '다시 넣어 줘' — 지금 뺀 재료
        if back and (names := dish_ctx.known_names(ctx, back)):
            return ("reinclude", names, back)
        if put := dish_ctx.put_back_items(t, ctx):
            return ("reinclude", put, put)
        if eo := dish_ctx.exclude_only(t):
            return ("only", eo)
        if (have := dish_ctx.have_items(t)) and not (recipe_open(state) and dish_ctx.bare_amount_have(t)) \
                and (names := dish_ctx.known_names(ctx, have)):
            # 레시피가 열려 있으면 '버터 50g 있어요'(조사 없음)는 레시피가 원문 그대로 읽는다 (재료가 둘이면 고르게 함)
            return ("have", names, have)
        if (ex := dish_ctx.exclude_items(t)) and (names := dish_ctx.known_names(ctx, ex)):
            return ("exclude", names, ex)
    if cooking_tip.state_only(t):
        if pan:
            return ("state_only", dish)
        if not recipe_open(state):
            return ("cook_other", dish)
    return None


def summary_md(state: dict) -> tuple[str, list[str]]:
    """지금 대화가 기억하는 조건만 — 요리 · 레시피 · 재료 기록 · 조리 상담 답 · 마지막 상품 검색 · 소스."""
    from app.services.chat import dish_ctx, pairing

    lines, chips = ["**지금 조건 정리**"], []
    ctx = dish_ctx.current(state)
    if ctx:
        lines.append(f"- 요리: **{ctx['dish']}**")
        if recipe_open(state):
            lines.append(
                "- 레시피: 열려 있어요"
                + (f" · {state['servings']}인분" if state.get("servings") else "")
                + " (재료별 '구매 필요' 표시는 레시피 카드에서)"
            )
        # 2026-12-13 GPT 검토: 요약은 화면과 같은 최신 기록(plan_view)으로 — 인분 · 충분(손님 확인) · 없음(구매 미정)까지
        if ctx.get("servings") and not recipe_open(state):
            lines[-1] += f" · {ctx['servings']}인분"
        if pl := ctx.get("plan"):
            # 2026-12-14 GPT 검토(문어무국): 준비 시점·여유·목적 — 말한 그대로 (날짜·배송 기한으로 바꾸지 않는다)
            goal = " + ".join({"recipe": "레시피 확인", "buy_list": "구매 준비"}[g] for g in pl.get("goals") or [])
            bits = [x for x in (pl.get("when"), pl.get("pace"), f"목적: {goal}" if goal else "") if x]
            if bits:
                lines.append("- 준비: " + " · ".join(bits))
        if ctx.get("base") and not recipe_open(state):
            lines.append(f"- 필요량 기준: {ctx['base']['source']} {ctx['base']['servings']}인분 (일반 정보)")
        rows = dish_ctx.plan_view(ctx)["rows"]
        st = {"have": [n for n, x in rows if x == "have"], "none": [n for n, x in rows if x == "none"],
              "exclude": [n for n, x in rows if x == "exclude"]}
        short = [n for n, x in rows if x == "short"]
        enough = [n for n, x in rows if x == "enough"]
        if st["have"]:
            def _g(h):    # 기준 배합이 있으면 같은 단위일 때만 충분·부족 (2026-12-13)
                g = dish_ctx.gap_of(ctx, h)
                return " (충분)" if g == "enough" else " (필요량과 비슷)" if g == "near" else f" ({g} 부족)" if g and g != "unknown" else ""

            known = [f"{h} {a}{_g(h)}" for h in st["have"] if (a := dish_ctx._amount_of(ctx, h))]
            rest = [h for h in st["have"] if not dish_ctx._amount_of(ctx, h)]
            if known:
                lines.append("- 있음: " + "·".join(known))
            if rest:
                lines.append("- 있음(양 미확인): " + "·".join(rest))
        if enough:
            mine = dish_ctx.said(ctx, "enough")
            lines.append("- 충분: " + "·".join(
                n + (" (말씀하신 판단)" if any(dish_ctx.same(n, m) for m in mine) else "") for n in enough))
        if st["none"]:
            lines.append("- 없음(구매 미정): " + "·".join(st["none"]))
        if short:
            lines.append("- 부족: " + "·".join(short))
        if st["exclude"]:
            lines.append("- 뺌: " + "·".join(st["exclude"]))
        if ctx.get("only"):
            lines.append("- 해물: " + "·".join(ctx["only"]) + "만")
        open_ = [n for n, x in rows if x == "open"]
        opt = [n for n in open_ if n in dish_ctx.ROLE_OPTIONAL or "선택" in n]
        if [n for n in open_ if n not in opt] and (any(st.values()) or short or enough):
            lines.append("- 보유 미확인: " + "·".join(n for n in open_ if n not in opt))
        if opt and (any(st.values()) or short or enough):
            lines.append("- 선택 재료: " + "·".join(opt) + " (넣을지 미정)")
        if not any(st.values()) and not short and not enough and not ctx.get("only"):
            lines.append("- 재료: 있음·없음을 아직 말씀하지 않으셨어요")
        chips += ["준비 재료 보기"]
        rf = state.get("recipe_facts") or {}
        if recipe_open(state) and rf.get("recipe_id") == state.get("recipe_id"):
            from app.services.recipe_chat import meat_plan

            lines += meat_plan.summary_lines(rf)      # 2026-12-21: 부채살로 바꿈 · 사지 않기 · 사람별 굽기 · 소스
    tip = state.get("cook_tip") or {}
    if ctx and tip.get("dish") and tip["dish"] != ctx["dish"]:
        tip = {}  # 다른 요리의 조리 상담·조건은 지금 요리 정리에 넣지 않는다 (GPT 검토 ⑩)
    if not ctx and tip.get("dish"):
        # 2026-12-14 GPT 검토: 조리 상담만 한 대화도 지금 요리·목적을 먼저
        goal = {"done": "완성된 음식 보완", "cooking": "굽는 중 해결", "next": "다음에 잘 만들기"}.get(
            tip.get("state") or tip.get("when") or "")
        lines.append(f"- 요리: **{tip['dish']}**" + (f" · 목적: {goal}" if goal else ""))
    if tip.get("answers"):
        said = {
            "sogginess_stage": "눅눅한 때",
            "sizzle": "반죽 올릴 때 소리",
            "center_cause": "가운데 원인",
            "pan_sound": "팬 소리",
            "surface": "겉면",
            "cook_when": "상태",
        }
        val = {
            "from_start": "처음부터",
            "after_plating": "접시에 놓은 뒤",
            "wet_center": "가운데",
            "both": "둘 다",
            "sizzled": "바로 지글지글",
            "quiet": "한동안 조용",
            "much_filling": "해물이 많음",
            "thin_batter": "반죽이 묽음",
            "crisp_in_pan": "팬에선 바삭",
            "soft_in_pan": "팬에서도 눅눅",
            "browned": "노릇함",
            "pale": "색이 연함",
            "cooking": "굽는 중",
            "done": "다 구움",
            "next": "다음에 잘 만들기",
        }
        ans = {k: v for k, v in tip["answers"].items() if k != "stages"}
        if tip["answers"].get("stages"):
            sw = {"from_start": "처음부터 눅눅", "after_plating": "접시에서 눅눅", "wet_center": "가운데 축축"}
            lines.append("- 증상: " + " · ".join(sw.get(x, x) for x in tip["answers"]["stages"]))
        if ans:
            lines.append("- 조리 상담: " + " · ".join(f"{said.get(k, k)} {val.get(v, v)}" for k, v in ans.items()))
    if tip.get("state") == "done":
        lines.append("- 조리 단계: 이미 다 구움")          # 2026-12-14 사용자 PDF
    if (h := tip.get("history")):
        oil = {"plenty": " · 기름 넉넉히", "little": " · 기름 조금"}.get(h.get("oil") or "", "")
        lines.append(f"- 조리 이력: {'·'.join(h.get('used') or []) or '—'} 사용{oil} (지금 있는지는 따로)")
    if tip.get("tried"):
        # 2026-12-14 2단계: 해 본 조치와 결과 — 다음 안내에서 다시 권하지 않는 근거를 손님도 볼 수 있게
        from app.services.kitchen import advice

        res = {"hard_outside": "겉만 딱딱해짐", "worse": "더 나빠짐", "burnt": "탐", "no_change": "그대로", "better": "나아짐"}
        lines.append("- 해 본 조치: " + " · ".join(
            f"{advice.ACTION.get(t['action'], t['action'])}({res.get(t.get('result'), '결과 모름')})" for t in tip["tried"]))
    cond = tip.get("cond") or {}
    if cond:
        words = {"keep_flour": "지금 가루 그대로", "flour_only": "부침가루만", "low_oil": "기름 적게",
                 "method_only": "굽는 방법만(소스 제외)", "no_add": "재료 추가 없음"}
        lines.append("- 조리 조건: " + " · ".join(words[k] for k in cond if k in words))
    note = state.get("cook_note") or {}
    if note.get("dish") and (not ctx or note["dish"] == ctx["dish"]):
        sw = {"salty": "짬", "bland": "싱거움", "flat": "맛이 밋밋함", "fishy": "비린내", "cloudy": "국물이 탁함",
              "mushy_radish": "무가 물러짐", "tough_squid": "오징어가 질김", "soggy": "질음", "burning": "바닥이 탐",
              "tough": "질김", "raw": "속이 덜 익음", "burnt": "겉이 탐", "stick": "팬에 달라붙음", "thin_sauce": "소스가 묽음",
              "mushy": "면이 퍼짐", "sticky": "면이 뭉침", "thin": "국물이 묽어짐"}
        tw = {"salt": "간을 이미 함", "water": "물을 이미 넣음", "boil_more": "더 끓여 봄"}
        cw = {"keep_thick": "농도 유지", "no_more_salt": "소금 더 넣지 않기", "no_alcohol": "술 쓰지 않기",
              "only_grill": "굽는 방법만", "noodle_done": "면은 이미 익음"}
        parts = [" · ".join(sw[x] for x in note.get("sym") or [] if x in sw)] if note.get("sym") else []
        if note.get("tried"):
            parts.append("해 본 것: " + " · ".join(tw[x] for x in note["tried"] if x in tw))
        if note.get("tried_results"):
            from app.services.kitchen import advice

            res = {"thin": "너무 묽어짐", "salty_now": "오히려 짜짐", "tough_now": "더 질겨짐", "burnt": "탐", "worse": "더 나빠짐",
                   "no_change": "그대로", "hard_outside": "겉만 딱딱해짐", "better": "나아짐"}
            parts.append("해 본 조치: " + " · ".join(f"{advice.ACTION.get(t['action'], t['action'])}({res.get(t.get('result'), '결과 모름')})"
                                                     for t in note["tried_results"]))
        if note.get("cond"):
            parts.append("조건: " + " · ".join(cw[x] for x in note["cond"] if x in cw))
        if any(parts):
            lines.append(f"- {note['dish']} 조리 상담: " + " / ".join(p for p in parts if p))
    seen = (state.get("seen") or [{}])[-1] or {}
    from app.services.chat import brief as _brief

    if (b := _brief.active(dict(state, turns=[{"stage": "brief"}])) if state.get("brief") else None) and _brief.conds(b):
        lines.append(f"- 상품 조건: {' · '.join(_brief.conds(b))}")  # 2026-12-17 시험 PDF 1: 조건을 물었는데 마지막 상품만 말했다
    if seen.get("query"):
        lines.append(
            f"- 마지막으로 본 상품: '{seen['query']}'" + (f" · 예산 {seen['budget']}" if seen.get("budget") else "")
        )
    from app.services.chat import cond_state as _cst

    from app.services.chat import topics as _tp

    # 2026-12-21 사용자 PDF '주제 전환': 요리를 정리할 때는 그 요리에 말한 구매 조건만 (간식 예산이 스테이크에 붙었다)
    mine = dict(state, buy_conds=_tp.conds_of(state, "dish")) if ctx else state
    if bc := _cst.lines(mine, with_food=False):
        lines.append("- 구매 조건: " + " · ".join(bc))  # 2026-12-18 시험 대화: 1만 원 상한·체험을 말했는데 '조건 없음'이라 했다
    if state.get("pair_ctx"):
        lines.append("- 소스: " + pairing.summary_md(state["pair_ctx"]).split("\n", 1)[-1].replace("\n", " "))
    if len(lines) == 1:
        lines.append("아직 정리할 조건이 없어요 — 만들 요리나 찾는 상품을 말씀해 주세요.")
    if ctx and "전" in ctx["dish"]:
        chips.append(f"{ctx['dish']} 바삭하게 굽는 팁")
    return "\n".join(lines), chips
