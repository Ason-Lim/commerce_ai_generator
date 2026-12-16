"""① 읽기 — 손님 말 한 줄에서 요리·단계·증상·조건·재료·질문·요청·금지를 꺼낸다 (상태는 바꾸지 않는다).

2026-12-14 1단계: 지금 흩어진 판정 규칙(cooking_tip·soup_tip·dish_tip·dish_ctx·kitchen_gate)을 **읽기 전용**으로 모아
Reading 하나로 돌려준다. 답을 고르지 않는다 — 기억 갱신(memory.apply)과 회귀 시험 표의 재료.
"""

from __future__ import annotations

import re
from typing import Any

_STAGE_NEXT = re.compile(r"다음에\s*(?:는|엔)?\s*(?:잘|더|제대로)|다음번|담에")
_QUESTION = re.compile(r"\?|(?:나요|까요?|ㄹ까|죠|어때|되나|인가|할까|해야\s*(?:돼|해))$")
_RECIPE_REQ = re.compile(r"레시피|만드는\s*(?:법|방법)")
# 상품 찾기 부탁 — '부족한 재료만 보여줘'·'살 재료 알려줘'는 재료 정리 부탁이지 상품 검색이 아니다 (2026-12-14 시험 표)
_SEARCH_REQ = re.compile(
    r"추천\s*해|(?:상품|제품|파는\s*곳|최저가)\S*\s*(?:찾아|보여|알려)|사\s*(?:려고|고\s*싶)|살\s*(?:래|게)|주문할|구매할\s*(?:래|게)|"
    r"최저가|어디서\s*사"
)
_SHORT_SET = re.compile(r"(?:부족한|없는|모자란)\s*재료")  # '살 재료'는 buy_list (계획 말과 함께면 준비 계획)
_TARGET = re.compile(r"^(.+?)\s*(?:상품\s*|제품\s*)?(?:좀\s*)?(?:추천|보여|찾아|알려|검색)")
_BUY_LIST = re.compile(r"(?:살|사야\s*(?:할|하는|될)|구매할|준비할|필요한)\s*(?:재료|것|거)|장\s*(?:볼|봐야)|장보기")
# 2026-12-14 사용자 PDF('주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘'): 앞으로 만들 계획 · 시점 · 여유
_PLAN = re.compile(
    r"(?:해|만들어|끓여|부쳐|구워|볶아)\s*먹(?:으려|을\s*(?:거|건데|래|까)|고\s*싶)|만들(?:려|려고|\s*(?:거|건데|예정))|"
    r"끓이(?:려|려고)|준비(?:하려|할\s*(?:거|건데|래|게|예정)|해\s*(?:보려|두려))|할\s*(?:거|건데|예정)"
)
_WHEN = re.compile(
    r"(?:이번\s*)?(?:주말|내일|모레|오늘|다음\s*주|명절|추석|설날|생일)(?:\s*(?:저녁|점심|아침))?|손님\s*올\s*때"
)
_PACE = [
    ("여유 있게", re.compile(r"여유\s*(?:있게|롭게)|천천히|시간\s*(?:들여|여유)")),
    ("간단하게", re.compile(r"간단(?:히|하게)|빨리|후다닥|바쁘|금방")),
]
# 2026-12-14 GPT 설계 ①: 해 본 조치와 그 결과 — 실패한 방법을 다시 권하지 않도록 (예: '다시 구웠는데 겉만 딱딱해졌어')
_TRY_ACTS = [
    ("recook", re.compile(r"다시\s*(?:구웠|부쳤|데웠|볶았)|한\s*번\s*더\s*(?:구웠|부쳤)|더\s*(?:구웠|부쳤|익혔)")),
    ("heat_up", re.compile(r"불\S*\s*(?:을|를)?\s*(?:세게|키웠|올렸|강하게)")),
    ("heat_down", re.compile(r"불\S*\s*(?:을|를)?\s*(?:줄였|약하게|낮췄)")),
    ("lid", re.compile(r"뚜껑\S*\s*(?:을|를)?\s*(?:덮었|닫았)")),
    ("oil_more", re.compile(r"기름\S*\s*(?:을|를)?\s*(?:더|추가로)\s*(?:둘렀|넣었|부었)")),
    ("microwave", re.compile(r"전자\s*레인지\S*\s*(?:에|로)?\s*(?:돌렸|데웠)")),
    ("air_fryer", re.compile(r"에어\s*프라이어\S*\s*(?:에|로)?\s*(?:돌렸|데웠|구웠)")),
    ("water_more", re.compile(r"물\S*\s*(?:을|를)?\s*(?:더|추가로)\s*(?:넣었|부었)")),
    ("salt_more", re.compile(r"(?:소금|간장|액젓)\S*\s*(?:을|를)?\s*(?:더|추가로|조금)\s*(?:넣었|쳤)")),
    ("boil_more", re.compile(r"(?:더|오래)\s*끓였|졸였")),
]
_TRY_RESULT = [
    ("thin", re.compile(r"(?:너무\s*)?묽어졌|묽어져\s*버|싱거워졌|맹탕\s*됐")),
    ("salty_now", re.compile(r"(?:오히려\s*|더\s*)?짜졌|짜져\s*버")),
    ("tough_now", re.compile(r"더\s*질겨|질겨졌")),
    ("worse", re.compile(r"더\s*(?:눅눅|축축|짜|싱거|질겨|딱딱|타)|오히려|망했|최악")),
    ("hard_outside", re.compile(r"겉(?:만|은)?\s*(?:딱딱|질겨|탔|까매)")),
    ("burnt", re.compile(r"탔|타\s*버|까맣게|눌었")),
    ("no_change", re.compile(r"그대로|여전히|똑같|소용\s*없|안\s*(?:돼|됐|되|바뀌|나아)|효과\s*없|별로|마찬가지")),
    ("better", re.compile(r"나아졌|좋아졌|괜찮아졌|됐어|해결")),
]
_RESULT_CUE = re.compile(r"는데|지만|더니|어도|아도|도\s")
# 모르는 정보·답하지 않겠다는 정보 — 다시 묻지 않는다 (GPT 설계 ③ '모른다고 하거나 거절한 항목')
_UNKNOWN = [
    (
        "weight",
        re.compile(
            r"(?:무게|몇\s*(?:g|그램|킬로))\S*\s*(?:는|은|도)?\s*(?:몰라|모르|잘\s*모)|저울\S*\s*(?:이|도|은)?\s*없"
        ),
    ),
    ("amount", re.compile(r"(?:양|얼마나\s*(?:남|있))\S*\s*(?:는|은|도|지는)?\s*(?:몰라|모르|잘\s*모)")),
    ("servings", re.compile(r"(?:몇\s*인분|인분)\S*\s*(?:는|은)?\s*(?:아직\s*)?(?:몰라|모르|미정|안\s*정)")),
    ("stage", re.compile(r"(?:구웠는지|익었는지|다\s*된\s*건지)\S*\s*(?:잘\s*)?(?:몰라|모르)")),
]
_DECLINE = re.compile(
    r"(?:그건|그거|그만)\s*묻지\s*마|(?:말하기|알려\s*주기|답하기)\s*(?:싫|어려|곤란)|그건\s*(?:됐고|넘어가|패스)|패스"
)
# 이 요리에만 / 늘 — '해물파전에는 대파 빼 줘'(요리 조건) vs '나는 원래 고수 안 먹어'(손님의 늘 피하는 재료)
_ALWAYS_AVOID = re.compile(
    r"(?:원래|평소에?|항상|늘|절대)\s*([가-힣]{1,6})\S*\s*(?:은|는|을|를)?\s*(?:안\s*먹|못\s*먹|싫어|피해)"
)
_VAGUE_PAN = re.compile(r"눅눅|축축|질척|물컹|바삭하지\s*않|안\s*바삭")
_NOT_SYMPTOM = re.compile(r"안\s*눅눅|눅눅하지\s*않|눅눅해지지\s*않")
# '그 방법도 해 봤는데 안 됐어' — 앞서 권한 조치를 해 봤다는 말 (지금 단계에서 권한 조치로 푼다)
_THAT_METHOD = re.compile(
    r"(?:그|그런|말한|알려\s*준|권한)\s*(?:방법|대로|식으로)\S*\s*(?:도|은|는)?\s*.{0,6}(?:해\s*봤|했)"
)
_ADVISED_BY_STAGE = {"done": "recook", "cooking": "cook_more"}
_SERVINGS = re.compile(r"(\d{1,2})\s*(?:인\s*분|인|명|사람)")
_SERVINGS_WORD = {"혼자": 1, "둘이": 2, "셋이": 3, "넷이": 4}


def _dish(t: str, anchor: str | None) -> tuple[str | None, bool]:
    from app.services.chat import cooking_tip, dish_ctx, dish_tip, soup_tip

    named = soup_tip.dish_in(t) or dish_tip.dish_in(t) or dish_ctx.find(t) or cooking_tip._dish_of(t)
    if named in ("전",) and anchor and cooking_tip.pan_dish(anchor):
        named = None  # '전'만 말하면 지금 전 요리
    if not named:
        return anchor, False
    switch = bool(anchor) and named != anchor and not dish_ctx.same(named, anchor)
    return named, switch


def _symptoms(t: str, dish: str | None) -> list[str]:
    from app.services.chat import cooking_tip, dish_tip, soup_tip

    out = [code for code, rx, *_ in cooking_tip._SYMPTOMS if rx.search(t)]
    if dish and soup_tip.soup_dish(dish):
        out = [code for code, rx in soup_tip._SYM if rx.search(t)]
    elif dish and (g := dish_tip.group_of(dish)):
        out = [k for k, rx in dish_tip._SYM[g] if re.search(rx, t)]  # 볶음·고기·생선·면 증상
    elif not out and dish and cooking_tip.pan_dish(dish) and _VAGUE_PAN.search(t) and not _NOT_SYMPTOM.search(t):
        out = ["vague_soggy"]  # '해물파전이 눅눅' — 언제부터인지 모르는 눅눅함 (2026-12-14 시험 표 빈틈)
    return out


def _stage(t: str, dish: str | None) -> str | None:
    from app.services.chat import cooking_tip, soup_tip

    if _STAGE_NEXT.search(t):
        return "next"
    if _PLAN.search(t):
        return "plan"
    st = cooking_tip.now_stage(t)
    if st:
        return st
    if dish and soup_tip.soup_dish(dish) and soup_tip._DONE.search(t):
        return "done"
    return None


def read(text: str | None, state: dict | None = None) -> dict[str, Any]:
    """Reading = {text, dish, switch, stage, symptoms[], answers{}, cond{}, tried[], history, inventory[], correction,
    when, pace, servings, unknown[], declined, avoid_always[], questions[], requests[], prohibits[]} — 빈 칸은 뺀다(읽은 것만 남겨 시험 표를 읽기 쉽게)."""
    from app.services.chat import cooking_tip, dish_ctx, kitchen_gate, soup_tip

    t = " ".join((text or "").split())
    state = state or {}
    if not t:
        return {"text": ""}
    # 이 기억의 지금 요리가 먼저 — 옛 기억(cook_tip)은 국으로 바꾼 뒤에도 앞 전 요리를 들고 있다 (12-14 시험 표에서 확인)
    anchor = (state.get("kitchen") or {}).get("active") or state.get("cook_focus") or kitchen_gate.anchor(state)
    dish, switch = _dish(t, anchor)
    r: dict[str, Any] = {"text": t, "dish": dish}
    if switch:
        r["switch"] = True
    if st := _stage(t, dish):
        r["stage"] = st
    if sy := _symptoms(t, dish):
        r["symptoms"] = sy
    cond = dict(cooking_tip.constraints(t))
    if dish and soup_tip.soup_dish(dish):
        cond.update({c: True for c in soup_tip._hits(soup_tip._COND, t)})
        if tried := soup_tip._hits(soup_tip._TRIED, t):
            r["tried"] = tried
    if cooking_tip.keeps_flour(t):
        cond["keep_flour"] = True
    if cond:
        r["cond"] = cond
    if dish and cooking_tip.pan_dish(dish) and (fa := cooking_tip.free_answer(t, {"dish": dish})):
        r["answers"] = {fa[0]: fa[1]}  # 원인 답('바로 지글지글'·'한동안 조용') — 기다리는 질문이 없어도 읽는다
    if dish and (h := cooking_tip.history(t, dish)):
        r["history"] = h
    ctx = dish_ctx.current(state)
    if ctx and (pt := dish_ctx.parse_turn(t, ctx)):
        r["inventory"] = [[kind, list(names), extra] for kind, names, extra in pt["changes"]]
        r["questions"] = [[k, n] for k, n in pt["questions"]]
        if pt["dont"]:
            r["prohibits"] = ["search"]
    else:
        # 준비 기억이 아직 없어도 재료 말은 읽는다 ('해물파전에는 대파 빼 줘' — 그 요리에만 적용되는 조건)
        def _clean(names):
            out = [re.sub(r"(?:에는|에선|은|는|이|가|을|를|도)$", "", n) for n in names]
            return [n for n in out if n and not (dish and (n in dish or dish in n))]

        inv = [
            [k, names, None]
            for k, f in (
                ("exclude", dish_ctx.exclude_items),
                ("unhave", dish_ctx.unhave_items),
                ("have", dish_ctx.have_items),
            )
            if (names := _clean(f(t) or []))
        ]
        if inv:
            r["inventory"] = inv[:1]
        if dish_ctx._DONT.search(t):
            r["prohibits"] = ["search"]
    if cooking_tip.is_fix(t):
        r["correction"] = True
    if w := _WHEN.search(t):
        r["when"] = re.sub(r"\s+", " ", w.group(0)).strip()
    if pace := next((k for k, rx in _PACE if rx.search(t)), None):
        r["pace"] = pace
    if n := servings(t):
        r["servings"] = n
    if tried := _tried(t, dish):
        r["tried"] = (r.get("tried") or []) + tried
    elif _THAT_METHOD.search(t) and dish:
        sess = ((state.get("kitchen") or {}).get("sessions") or {}).get(dish, {})
        tip = state.get("cook_tip") or {}
        stage = sess.get("stage") or tip.get("state")
        # 앞 답에서 권한 조치가 기록돼 있으면 그것(첫째), 없으면 그 단계에서 권하는 조치 (다 구움 → 다시 굽기)
        advised = tip.get("advised") if tip.get("dish") == dish else None
        note = state.get("cook_note") or {}
        if not advised and note.get("dish") == dish:
            advised = note.get("advised")  # 국·볶음·고기 상담에서 앞서 권한 조치
        if act := (advised[0] if advised else _ADVISED_BY_STAGE.get(stage or "")):
            tail = t[_THAT_METHOD.search(t).end() :]
            res = next((k for k, rx in _TRY_RESULT if rx.search(tail)), None) or "no_change"
            r["tried"] = [{"action": act, "result": res, "advised": True}]
    if unknown := [k for k, rx in _UNKNOWN if rx.search(t)]:
        r["unknown"] = unknown
    if _DECLINE.search(t):
        r["declined"] = True
    if m := _ALWAYS_AVOID.search(t):
        r["avoid_always"] = [m.group(1)]
    req = []
    if kitchen_gate._SUMMARY.search(t) and len(t) <= 30 and not _SHORT_SET.search(t):
        req.append("summary")
    if _RECIPE_REQ.search(t):
        req.append("recipe")
    if _BUY_LIST.search(t):
        req.append("buy_list")
    if _SHORT_SET.search(t):
        req.append("shortage")  # 대상이 생략된 말 — '부족한 재료' = 지금 요리 기록에서 없음·부족인 재료
    if _SEARCH_REQ.search(t) and "search" not in (r.get("prohibits") or []):
        req.append("search")
    if req:
        r["requests"] = req
    if "search" in req and "shortage" not in req and (tg := _target(t, dish)):
        r["targets"] = tg  # 상품 찾기 대상 ('삶은 문어 추천해 줘' → 삶은 문어)
    if not r.get("questions") and _QUESTION.search(t):
        r["questions"] = [["ask", None]]
    return r


def servings(text: str | None) -> int | None:
    """'2인분이야'·'둘이 먹을 거야'·'4명' → 인분 수 (1~20)."""
    t = text or ""
    if m := _SERVINGS.search(t):
        n = int(m.group(1))
        return n if 0 < n <= 20 else None
    return next((v for k, v in _SERVINGS_WORD.items() if k in t), None)


def plan_request(reading: dict) -> bool:
    """앞으로 만들 요리의 레시피·살 재료 부탁인가 — 증상·완성 단계가 없고, 계획 말이거나 '살 재료'를 부탁했을 때.
    '해물파전 레시피 알려줘'(계획 말 없음)는 레시피 경로가 그대로 받는다."""
    from app.services.recipe_chat.service import plausible_dish

    req = set(reading.get("requests") or [])
    return (
        bool(reading.get("dish"))
        and plausible_dish(reading["dish"])
        and not reading.get("symptoms")
        and reading.get("stage") in (None, "plan")
        and bool(req & {"recipe", "buy_list"})
        and (reading.get("stage") == "plan" or "buy_list" in req)
        and "search" not in req
    )


def _tried(t: str, dish: str | None) -> list[dict]:
    """해 본 조치와 결과 — [{action, result}] (결과를 말하지 않았으면 result 없음). 국의 '소금 넣었어' 같은 꼴은
    soup_tip 규칙이 먼저 읽으므로 여기서는 결과가 붙은 말·전·볶음의 조치만 더한다."""
    from app.services.chat import soup_tip

    acts = [k for k, rx in _TRY_ACTS if rx.search(t)]
    if not acts:
        return []
    tail = t[_RESULT_CUE.search(t).end() :] if _RESULT_CUE.search(t) else ""
    result = next((k for k, rx in _TRY_RESULT if rx.search(tail)), None) if tail else None
    if dish and soup_tip.soup_dish(dish) and not result:
        return []  # 결과 없는 국 조치는 soup_tip 의 tried(salt·water·boil_more)로 충분
    out = []
    for a in acts:
        out.append({"action": a, "result": result} if result else {"action": a})
    return out


def _target(t: str, dish: str | None) -> list[str]:
    """상품 찾기 대상 낱말 — 요리 이름·꾸밈말을 뗀 앞부분 ('문어무국에 넣을 삶은 문어 추천해 줘' → ['삶은 문어'])."""
    m = _TARGET.search(t)
    if not m:
        return []
    w = m.group(1)
    if dish:
        w = re.sub(rf"{re.escape(dish)}\S*\s*(?:에\s*)?(?:넣을|쓸|용)?\s*", "", w)
    w = re.sub(r"(?:은|는|이|가|을|를|도)$", "", w.strip(" ,."))
    return [w] if 1 < len(w) <= 15 else []
