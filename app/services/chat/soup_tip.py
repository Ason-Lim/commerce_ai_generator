"""국·찌개 조리 상담 (2026-12-11 사용자 '진행해 주세요' — GPT 검토 15:49 ③④⑤ · 다음 단계 첫 요리군).

전·부침개 상담(cooking_tip.py)과 같은 대화 흐름에 붙는 '요리군 지식'이다. 새 대화 흐름이 아니다.
지식 한 줄 = 증상 · 지금 할 조치 · 다음 조리 · 피할 조치 · 꼭 필요할 때만 묻는 질문 하나.
기억하는 것(같은 요리 안에서만): 들은 증상 · 이미 해 본 조치(소금 넣음 등) · 손님 조건(묽어지면 싫음 등).
  → 이미 해 본 조치·손님이 싫다고 한 조치는 다시 권하지 않는다 (GPT ④⑤).
원인은 후보로만 말하고 확정하지 않는다. 숫자(몇 g·몇 분)는 정하지 않는다. 상품 검색·레시피 생성 없음.
"""

from __future__ import annotations

import re

from app.services.chat import blocks as B

GROUP = "soup"
_SOUP = re.compile(r"(?:국|찌개|탕|전골|국밥|짬뽕|우동|칼국수|수제비|라면)$")
_NAME = re.compile(r"([가-힣]{1,10}(?:국|찌개|탕|전골|국밥))(?=$|[이가은는을를도에\s,.!?])")
_BUY = re.compile(r"추천|사고|살\s*(?:게|래|만한)|구매|주문|최저가|가격")


def soup_dish(dish: str | None) -> bool:
    return bool(dish) and bool(_SOUP.search(re.sub(r"\s+", "", dish)))


def dish_in(text: str | None) -> str | None:
    """'된장찌개가 너무 짜' → '된장찌개'."""
    m = _NAME.search(text or "")
    return m[1] if m and m[1] not in ("국", "찌개", "탕") else None


# ── 증상·조치·조건 낱말 ─────────────────────────────────────────
_SYM = [
    ("salty", re.compile(r"너무\s*짜|짜(?:요|다|네|서|워|ㅠ)|짭(?:짤|조름)\s*(?:해|하)|간이\s*세")),
    ("bland", re.compile(r"싱거|싱겁|밍밍|간이\s*(?:약|안\s*맞|없)|맹탕")),
    ("flat", re.compile(r"맛이\s*(?:없|밋밋|심심|약)|깊은\s*맛이\s*없|감칠맛이\s*없|뭔가\s*부족")),
    ("fishy", re.compile(r"비린|비릿|잡내|누린내")),
    ("cloudy", re.compile(r"탁해|탁하|뿌예|지저분")),
    ("mushy_radish", re.compile(r"무가\s*(?:너무\s*)?(?:물러|흐물|뭉개|으깨)|무가\s*너무\s*익")),
    ("tough_squid", re.compile(r"오징어가\s*(?:질겨|질기|딱딱|고무)")),
    ("vague_soggy", re.compile(r"눅눅|물컹")),
]
_TRIED = [
    (
        "salt",
        re.compile(
            r"(?:소금|간장|국간장|액젓|간)\s*(?:은|는|도|을|를)?\s*(?:이미|벌써|좀|더)?\s*(?:넣었|넣어\s*봤|쳤|했)"
        ),
    ),
    ("water", re.compile(r"물\s*(?:은|는|도|을|를)?\s*(?:이미|벌써|좀|더)?\s*(?:넣었|부었|타\s*봤|넣어\s*봤)")),
    ("boil_more", re.compile(r"(?:더|오래)\s*끓였|졸였")),
]
_COND = [
    (
        "keep_thick",
        re.compile(
            r"묽어|묽게|묽|싱거워[지질]|농도\s*(?:는|가|를)?\s*(?:유지|그대로)|물\s*(?:은|을|는)?\s*(?:넣기\s*)?싫|물\s*더\s*(?:넣으면|넣기)"
        ),
    ),
    (
        "no_more_salt",
        re.compile(r"소금\s*(?:은|을|는)?\s*(?:더\s*)?(?:넣기\s*)?싫|소금\s*(?:은|을)?\s*안\s*(?:넣|쓸)|저염"),
    ),
]
# 2026-12-14 사용자 PDF: '이미 다 끓였어'·'지금 먹을 국을 어떻게 하면 좋을까?'가 상품 검색('이미 끓였어'·'지금')으로 갔다
_DONE = re.compile(r"(?:이미|벌써)?\s*다\s*끓였|완성(?:했|됐)|불\s*(?:껐|끄고)|다\s*만들었")
_NOW_Q = re.compile(r"지금\s*(?:먹을|있는|끓인|끓여\s*놓은|만든)|어떻게\s*하면\s*(?:좋|될)|어떡(?:하|해)|어떻게\s*해야")
_ANS_SOGGY = [("squid", re.compile(r"오징어")), ("radish", re.compile(r"무가|무는|무$|무\s"))]
_WATER_ANS = [
    ("as_recipe", re.compile(r"(?:레시피|분량)\s*대로|맞게\s*넣|정량")),
    ("more_water", re.compile(r"(?:더|많이)\s*넣|넉넉히|많이\s*부")),
]


def _hits(rules, t):
    return [k for k, rx in rules if rx.search(t)]


def detect(text: str | None, dish: str, note: dict | None) -> dict | None:
    """국·찌개 조리 말인가 — 증상·해 본 조치·조건 중 하나라도 있으면. 같은 요리의 앞 상담(note)이 있으면 이어서 읽는다."""
    t = (text or "").strip()
    if not t or _BUY.search(t):
        return None
    note = note if (note or {}).get("dish") == dish else {}
    sym, tried, cond = _hits(_SYM, t), _hits(_TRIED, t), _hits(_COND, t)
    resolved = False
    if "vague_soggy" in sym and note.get("asked") == "soggy_what" or note.get("asked") == "soggy_what" and not sym:
        what = _hits(_ANS_SOGGY, t)
        if what:
            sym = [s for s in sym if s != "vague_soggy"] + (["mushy_radish"] if "radish" in what else ["tough_squid"])
            resolved = True
    if note.get("asked") == "soggy_what" and {"mushy_radish", "tough_squid"} & set(sym):
        resolved = True             # '무가 너무 물러졌다는 뜻이야' — 되물은 말의 답
    water = _hits(_WATER_ANS, t) if note.get("asked") == "water" else []
    st = []
    if note:                       # 같은 요리 상담을 이어 가는 말일 때만 (첫 말 '지금 먹을 국'은 상담이 아님)
        st = (["done"] if _DONE.search(t) else []) + (["now_q"] if _NOW_Q.search(t) else [])
    if not (sym or tried or cond or water or st):
        return None
    return {"dish": dish, "sym": sym, "tried": tried, "cond": cond, "water": water, "state": st, "resolved": resolved}


_NOW = {
    "salty": "물이나 **간하지 않은 육수**를 조금씩 넣고 맛을 보세요. 냄비가 가득이면 일부를 덜어 따로 조절해도 돼요.",
    "salty_thick": (
        "농도를 지키고 싶으시면 **일부를 덜어** 따로 조절하거나, 두부·무·채소처럼 **간하지 않은 재료**를 더해 보세요. "
        "재료를 넣어도 소금이 없어지는 건 아니라서, 전체 양을 늘려 간을 맞추는 방식이에요."
    ),
    "bland": "국물을 조금 덜어 **국간장(또는 소금)을 아주 조금** 넣어 맛을 비교해 본 뒤, 괜찮으면 전체에 조금씩 더해 주세요.",
    "flat": (
        "짠맛은 나는데 맛이 비어 있다면 **간보다 국물 맛(감칠맛)이 약한 쪽**일 수 있어요. 소금은 더 넣지 말고, "
        "뚜껑을 열고 조금 더 끓여 맛을 모으거나(짜지지 않게 맛보며) 다진 마늘·대파 같은 향 재료를 조금 더해 보세요."
    ),
    "fishy": "끓일 때 **뚜껑을 열어** 냄새를 날리고, 위에 뜬 거품은 걷어 주세요. 다진 마늘·대파·후추를 조금 더하면 덜 느껴져요.",
    "cloudy": "센 불로 오래 팔팔 끓이면 탁해지기 쉬워요. **불을 낮춰** 끓이고 뜬 거품을 걷어 주세요.",
    "mushy_radish": (
        "이미 무른 무를 단단하게 되돌리기는 어려워요. 지금은 **더 오래 끓이지 않는** 쪽으로 보시고, "
        "다음에는 무를 조금 **두껍게** 썰거나 국물이 끓은 뒤에 넣어 익히는 시간을 줄여 보세요."
    ),
    "tough_squid": (
        "오징어는 오래 끓이면 질겨지기 쉬워요. 지금 것은 **잘게 썰어** 드시고, 다음에는 마른오징어를 충분히 **불린 뒤** "
        "넣거나 생오징어는 마지막에 넣어 짧게 익혀 보세요."
    ),
}
# 이미 다 끓인 국 — 지금 먹을 국을 어떻게 다룰지 (다음 조리 요령은 그다음) · 일반 조리 제안
_DONE_NOW = {
    "mushy_radish": (
        "무를 원래처럼 단단하게 되돌리기는 어려워요. 그래서 지금 국은 **더 부서지지 않게** 다루는 쪽으로 보면 좋아요. "
        "데울 때는 먹을 만큼만 덜어 **짧게** 데우고, 담을 때 무를 많이 휘젓지 마세요."
    ),
    "tough_squid": "지금 국의 오징어는 **잘게 썰어** 드시고, 다시 데울 때는 오래 끓이지 말고 짧게만 데우세요.",
    "salty": _NOW["salty"],
    "bland": _NOW["bland"],
    "fishy": "데울 때 **뚜껑을 열고** 잠깐 끓여 냄새를 날리고, 다진 마늘·대파·후추를 조금 더해 보세요.",
}
_NEXT = {
    "mushy_radish": "다음에 끓일 때는 무를 조금 **두껍게** 썰거나, 국물이 끓은 뒤에 넣어 익히는 시간을 줄여 보세요.",
    "tough_squid": "다음에는 마른오징어를 충분히 **불린 뒤** 넣어 보세요.",
}
_ASK = {
    "soggy_what": (
        "여기서 '눅눅하다'는 게 **오징어가 물컹하다**는 뜻인가요, **무가 너무 물러졌다**는 뜻인가요?",
        ["오징어가 물컹해", "무가 너무 물러졌어"],
    ),
    "water": ("물은 레시피 분량대로 넣으셨나요?", ["레시피 분량대로 넣었어", "물을 더 넣었어"]),
}


def answer(d: dict, note: dict | None) -> tuple[list[dict], dict]:
    """(블록, 새 기록). 해 본 조치·싫다고 한 조치는 다시 권하지 않는다."""
    dish = d["dish"]
    note = dict(note) if (note or {}).get("dish") == dish else {"dish": dish, "group": GROUP}
    for k in ("sym", "tried", "cond"):
        note[k] = list(dict.fromkeys((note.get(k) or []) + d[k]))
    tried, cond = set(note["tried"]), set(note["cond"])
    syms = d["sym"] or [s for s in note.get("sym") or [] if s != "vague_soggy"][-1:]
    lines: list[str] = []
    ask = None
    said = []
    if d["tried"]:
        said.append(
            {
                "salt": "간(소금·간장)은 이미 넣으셨군요.",
                "water": "물은 이미 넣으셨군요.",
                "boil_more": "더 끓여 보셨군요.",
            }[d["tried"][0]]
        )
    if d["cond"]:
        said.append(
            {"keep_thick": "농도는 지키고 싶으시군요.", "no_more_salt": "소금은 더 넣지 않을게요."}[d["cond"][0]]
        )
    if d.get("resolved"):
        # 되물은 말에 대한 답 — 손님 설명을 받아 무엇을 볼지 먼저 말한다 (2026-12-14 GPT 검토)
        said.append("무가 너무 물러진 거군요. 그러면 국물 간이나 오징어보다 **무의 식감** 문제로 볼게요."
                    if "mushy_radish" in d["sym"] else "오징어 식감이 문제군요. 그쪽으로 볼게요.")
    if said:
        lines.append(" ".join(said))
    if d.get("state"):
        # 이미 다 끓였다 · 지금 먹을 국을 어떻게 — 앞서 말한 증상으로 '지금 국'부터 (같은 증상 안내를 그대로 반복하지 않음)
        if "done" in d["state"]:
            note["state"] = "done"
        known = [x for x in note.get("sym") or [] if x != "vague_soggy"]
        if "done" in d["state"] and "now_q" not in d["state"]:
            lines.append("이미 다 끓이셨군요. 그러면 다음번 조리보다 **지금 먹을 국**을 어떻게 다룰지부터 볼게요.")
        for x in known[-2:]:
            lines.append(_DONE_NOW.get(x) or _NOW.get(x, ""))
        if not known:
            lines.append("어떤 점이 아쉬운지(짠지·싱거운지·재료가 물렀는지) 알려 주시면 지금 국에 맞춰 볼게요.")
        nxt = [_NEXT[x] for x in known[-1:] if x in _NEXT]
        if nxt and "now_q" in d["state"]:
            lines.append("다음번 조리 시간을 조정하는 이야기는 그다음에 해도 돼요. " + nxt[0])
        note["asked"] = None
        return [B.text("\n\n".join(x for x in lines if x)), _tail()], note
    if "vague_soggy" in syms:
        q, chips = _ASK["soggy_what"]
        note["asked"] = "soggy_what"
        return [B.text("\n\n".join(lines + [q])), B.chips(chips), _tail()], note
    for s in syms:
        if s == "salty":
            lines.append(_NOW["salty_thick" if "keep_thick" in cond or "water" in tried else "salty"])
        elif s == "bland":
            if "salt" in tried or "no_more_salt" in cond:
                lines.append(_NOW["flat"])
                if "water" not in (note.get("answers") or {}):
                    ask = "water"
            else:
                lines.append(_NOW["bland"])
        elif s == "flat":
            lines.append(_NOW["flat"])
            if "water" not in (note.get("answers") or {}):
                ask = "water"
        elif s in _NOW:
            lines.append(_NOW[s])
    if not syms and "keep_thick" in d["cond"] and "salty" in (note.get("sym") or []):
        lines.append(_NOW["salty_thick"])
    if not syms and "salt" in d["tried"] and set(note.get("sym") or []) & {"bland", "flat"}:
        lines.append(_NOW["flat"])
        ask = "water"
    if d["water"]:
        note.setdefault("answers", {})["water"] = d["water"][0]
        lines.append(
            "물을 더 넣으셨다면 국물 맛이 옅어진 쪽일 수 있어요 — 뚜껑을 열고 조금 졸여 맛을 모아 보세요."
            if d["water"][0] == "more_water"
            else "분량대로라면 물 탓은 아닐 거예요. 재료가 충분히 우러나도록 **조금 더 끓이고**, 향 재료를 조금 더해 보세요."
        )
        ask = None
    if len(lines) == len(said):
        lines.append(
            "어떤 점이 문제인지 조금 더 말씀해 주세요 — 짠지, 싱거운지, 비린지, 재료가 너무 물렀는지에 따라 달라요."
        )
    blocks = [B.text("\n\n".join(lines))]
    if ask and note.get("asked") != ask:
        q, chips = _ASK[ask]
        note["asked"] = ask
        blocks = [B.text("\n\n".join(lines + [f"**{q}**"])), B.chips(chips)]
    else:
        note["asked"] = None
    return blocks + [_tail()], note


def _tail() -> dict:
    return {"type": "_skip"}   # 2026-12-14 GPT 검토: 묻지 않은 시스템 동작 설명은 뺀다
