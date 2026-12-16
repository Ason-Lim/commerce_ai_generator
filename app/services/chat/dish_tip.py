"""볶음·고기 구이·생선 구이·면 조리 상담 (2026-12-11 17:09 사용자 '다음 단계 진행' · GPT 검토 15:49 ⑥⑦⑧⑨).

국·찌개(soup_tip.py)와 같은 방식의 '요리군 지식'이다 — 대화 흐름은 공통(kitchen_gate), 지식만 요리군별로.
지식 한 줄 = 증상 · 지금 할 조치 · 다음 조리 · 피할 조치 · 꼭 필요할 때만 묻는 질문 하나.
기억(같은 요리 안에서만): 들은 증상 · 해 본 조치 · 손님 조건(술 안 씀·굽는 방법만 등) · 물어본 답.
  → 새 정보가 앞 조치와 부딪히면(바닥이 탐 ↔ 센 불) 앞 조치를 다시 권하지 않는다 (GPT ⑧).
원인은 후보로만. 숫자(온도·분)는 정하지 않는다. 상품 검색·레시피 생성 없음.
"""

from __future__ import annotations

import re

from app.services.chat import blocks as B

# 요리군 — 이름 끝말로 (문장 속 이름 찾기에도 씀)
GROUPS = [
    ("stirfry", r"볶음밥|[가-힣]{0,6}볶음(?:면|우동)?"),
    ("noodle", r"파스타|스파게티|[가-힣]{0,6}(?:비빔국수|쫄면|짜장면|볶음면|잔치국수)"),
    ("fish", r"[가-힣]{0,4}(?:고등어|갈치|삼치|꽁치|조기|연어|임연수|가자미|생선)(?:구이)?"),
    (
        "meat",
        r"스테이크|삼겹살|목살|[가-힣]{0,4}(?:불고기|갈비|소고기|돼지고기|닭가슴살|닭다리살|고기)(?:구이)?|[가-힣]{0,4}구이",
    ),
]
_BUY = re.compile(r"추천|사고|살\s*(?:게|래|만한)|구매|주문|최저가|가격|어디서\s*사")


def group_of(dish: str | None) -> str | None:
    d = re.sub(r"\s+", "", dish or "")
    for g, rx in GROUPS:
        if re.fullmatch(rx, d):
            return g
    return None


def dish_in(text: str | None) -> str | None:
    """'볶음밥이 질어' → '볶음밥' · '스테이크가 질겨' → '스테이크' · '고등어 비린내' → '고등어'."""
    t = text or ""
    for _g, rx in GROUPS:
        m = re.search(rf"(?<![가-힣])({rx})(?=$|[이가은는을를도에\s,.!?])", t)
        if m and m[1] not in ("구이", "고기"):
            return m[1]
    return None


# ── 낱말 ───────────────────────────────────────────────────────────
_SYM = {
    "stirfry": [
        ("soggy", r"질어|질척|질게|떡져|눅눅|축축"),
        ("burning", r"(?:바닥|밑)\s*(?:이|은)?\s*(?:타|눌어)|타고\s*있|탔어|탄\s*냄새"),
        ("salty", r"너무\s*짜|짜(?:요|다|네|워)"),
        ("bland", r"싱거|싱겁|밍밍"),
    ],
    "meat": [
        ("tough", r"질겨|질기|퍽퍽|딱딱|뻣뻣"),
        ("raw", r"속\s*(?:이|은)?\s*(?:안|덜)\s*익|핏물|덜\s*익|안\s*익었"),
        ("burnt", r"겉\s*(?:이|만)?\s*(?:타|탔)|타\s*버렸|새까맣"),
    ],
    "fish": [
        ("fishy", r"비린|비릿|잡내"),
        ("stick", r"달라붙|껍질\s*(?:이)?\s*(?:벗겨|찢어|붙)|부서져"),
        ("raw", r"속\s*(?:이|은)?\s*(?:안|덜)\s*익|덜\s*익"),
    ],
    "noodle": [
        ("thin_sauce", r"소스\s*(?:가|는)?\s*(?:너무\s*)?묽|국물이\s*많|물이\s*많|흥건"),
        ("mushy", r"면\s*(?:이|은)?\s*(?:퍼졌|불었|퍼져|불어|흐물)|면이\s*너무\s*익"),
        ("sticky", r"면\s*(?:이|끼리)?\s*(?:달라붙|뭉쳐|엉겨)|떡이\s*됐"),
    ],
}
_COND = [
    (
        "no_alcohol",
        r"술\s*(?:은|은\s*안|을)?\s*(?:안\s*쓸|안\s*넣|빼|없이|못\s*써)|맛술\s*(?:은|을)?\s*(?:안|빼)|청주\s*(?:는|은)?\s*(?:안|빼)",
    ),
    ("only_grill", r"굽는\s*(?:방법|법)만|볶는\s*(?:방법|법)만|만드는\s*(?:방법|법)만|방법만\s*(?:간단히\s*)?알려"),
    ("noodle_done", r"면\s*(?:은|이)?\s*(?:이미|벌써)?\s*(?:푹|다)\s*익|면\s*(?:은|이)?\s*이미\s*익"),
]
_ASKS = {
    "meat_method": ("팬에 구운 고기인가요, 국이나 찜처럼 **끓인** 고기인가요?", ["팬에 구웠어", "끓였어"]),
    "fish_when": ("아직 **조리 전**인가요, 이미 굽고 있나요?", ["조리 전이야", "굽고 있어"]),
}
_ANS = {
    "meat_method": [("pan", r"팬|구웠|구운|스테이크|그릴|에어프라이어"), ("boil", r"끓였|끓인|찜|삶|조림|국")],
    "fish_when": [("before", r"조리\s*전|아직|굽기\s*전|응|네"), ("cooking", r"굽고\s*있|굽는\s*중|지금\s*구")],
}
_LONGER = re.compile(r"(?:더\s*)?오래\s*(?:구우면|구워|익히면|볶으면)|더\s*구우면")
_HOWTO = re.compile(r"(?:굽|볶)\S*\s*(?:는)?\s*(?:방법|법)|어떻게\s*(?:구워|볶아|구우|볶)")
_RECIPE = re.compile(r"만드는\s*(?:법|방법)(?!만)|레시피|요리법|조리법")


def detect(text: str | None, dish: str, note: dict | None) -> dict | None:
    t = (text or "").strip()
    g = group_of(dish)
    if not t or not g or _BUY.search(t):
        return None
    note = note if (note or {}).get("dish") == dish else {}
    sym = [k for k, rx in _SYM[g] if re.search(rx, t)]
    cond = [k for k, rx in _COND if re.search(rx, t)]
    ans = None
    if note.get("asked") in _ANS:
        ans = next((v for v, rx in _ANS[note["asked"]] if re.search(rx, t)), None)
    longer = bool(_LONGER.search(t)) and g == "meat"
    howto = bool(_HOWTO.search(t)) and g in ("fish", "meat", "stirfry")
    if not (sym or cond or ans or longer or howto):
        return None
    if _RECIPE.search(t) and not (sym or ans):
        return None          # '갈비구이 만드는 법'은 레시피 경로가 받는다
    return {"dish": dish, "group": g, "sym": sym, "cond": cond, "ans": ans, "longer": longer, "howto": howto}


_NOW = {
    ("stirfry", "soggy"): (
        "팬에 너무 많이 담았다면 **나눠서** 볶아 수분이 빠질 자리를 만들어 주세요. 자주 뒤적이기보다 잠깐씩 두었다가 "
        "뒤집으면 물기가 날아가요. 다음에는 **식은 밥**과 물기를 뺀 재료를 쓰면 덜 질어요."
    ),
    ("stirfry", "burning"): (
        "바닥이 타고 있다면 **불부터 낮추세요.** 아직 타지 않은 윗부분은 다른 팬으로 옮겨 조금씩 볶는 편이 좋아요. "
        "지금은 센 불로 계속 볶는 방법은 쓰지 않을게요."
    ),
    (
        "stirfry",
        "salty",
    ): "밥이나 간하지 않은 재료(달걀·채소)를 더해 **전체 양을 늘려** 간을 맞춰 주세요. 간장·소금은 더 넣지 마세요.",
    ("stirfry", "bland"): "간장이나 소금을 **조금씩** 팬 가장자리에 둘러 볶으며 맛을 보세요. 한 번에 많이 넣지 마세요.",
    ("meat", "tough_pan"): (
        "구운 고기라면 오래 익힌 정도·부위·써는 방향이 영향을 줄 수 있어요. 이미 익힌 고기는 **결을 가로질러 얇게** "
        "썰어 드시는 방법부터 보세요. 다음에는 덜 익힌 상태에서 불을 끄고 잠깐 두었다가 써는 편이 부드러워요."
    ),
    ("meat", "tough_boil"): (
        "끓인 고기가 질기다면 아직 덜 무른 단계일 수 있어요. 국·찜처럼 오래 끓이는 부위라면 **약불로 더** 끓여 "
        "부드러워지는지 보세요. 지나치게 센 불로 팔팔 끓이면 오히려 퍽퍽해질 수 있어요."
    ),
    ("meat", "raw"): (
        "불을 **낮추고 뚜껑을 덮어** 속까지 익혀 주세요. 두꺼우면 반으로 갈라 익힐 수도 있어요. **닭고기·돼지고기는 속까지 "
        "완전히** 익혀 드세요."
    ),
    (
        "meat",
        "burnt",
    ): "탄 부분은 잘라 내고, 남은 고기는 **불을 낮춰** 속을 익혀 주세요. 양념한 고기는 설탕 때문에 겉이 먼저 타기 쉬워요.",
    ("fish", "fishy"): (
        "표면과 **배 안쪽의 핏물·잔여물**을 정리하고 키친타월로 물기를 잘 닦아 주세요. 굽는 동안에는 **환기**를 해 "
        "주세요."
    ),
    ("fish", "stick"): (
        "팬을 충분히 달군 뒤 기름을 두르고, 생선을 올린 뒤에는 **익어서 저절로 떨어질 때까지 건드리지 마세요.** "
        "물기를 잘 닦을수록 덜 달라붙어요."
    ),
    ("fish", "raw"): "불을 낮추고 뚜껑을 덮어 속까지 익혀 주세요. 두꺼운 생선은 칼집을 내면 고르게 익어요.",
    (
        "noodle",
        "thin_sauce",
    ): "면과 소스를 함께 팬에서 **조금 더 조리해** 농도를 맞출 수 있어요. 다만 면이 이미 많이 익었다면 소스만 따로 조절하는 편이 좋아요.",
    ("noodle", "thin_sauce_done"): (
        "면은 더 익지 않게 **먼저 건져 두고**, 소스만 팬에서 졸인 다음 마지막에 면을 넣어 **짧게** 섞어 주세요."
    ),
    ("noodle", "mushy"): (
        "이미 퍼진 면은 되돌리기 어려워요. 지금은 소스와 오래 두지 말고 바로 드세요. 다음에는 포장 안내보다 **조금 덜** "
        "삶고 팬에서 마무리해 보세요."
    ),
    (
        "noodle",
        "sticky",
    ): "삶은 물을 조금 넣어 풀어 주거나 기름을 아주 조금 둘러 섞어 주세요. 다음에는 넉넉한 물에 삶고 바로 소스와 섞어요.",
}
_HOW_MD = {
    "fish": (
        "굽는 방법만 말씀드릴게요. 팬을 **충분히 데운 뒤** 기름을 두르고 생선을 올려, 표면이 익어 팬에서 떨어질 때까지 **자주 건드리지 "
        "마세요.** 속까지 익는 동안 겉이 타면 불을 낮춰 조절하세요."
    ),
    "meat": (
        "굽는 방법만 말씀드릴게요. 고기 표면의 물기를 닦고, 팬을 충분히 달군 뒤 올려 **자주 뒤집지 말고** 한 면씩 익혀 주세요. "
        "다 익으면 바로 썰지 말고 잠깐 두었다가 결을 가로질러 썰어요."
    ),
    "stirfry": (
        "볶는 방법만 말씀드릴게요. 팬을 먼저 달구고, **익는 데 오래 걸리는 재료부터** 넣어 볶은 뒤 밥이나 면은 나중에 넣어요. "
        "한 번에 많이 넣지 말고 나눠 볶으면 물기가 덜 생겨요."
    ),
}


def answer(d: dict, note: dict | None) -> tuple[list[dict], dict]:
    dish, g = d["dish"], d["group"]
    note = dict(note) if (note or {}).get("dish") == dish else {"dish": dish, "group": g}
    note["sym"] = list(dict.fromkeys((note.get("sym") or []) + d["sym"]))
    note["cond"] = list(dict.fromkeys((note.get("cond") or []) + d["cond"]))
    if d["ans"] and note.get("asked"):
        note.setdefault("answers", {})[note["asked"]] = d["ans"]
    cond, answers = set(note["cond"]), note.get("answers") or {}
    lines: list[str] = []
    ask = None
    said = []
    if "no_alcohol" in d["cond"]:
        said.append("술(맛술·청주) 없이 할게요.")
    if "noodle_done" in d["cond"]:
        said.append("면은 이미 푹 익었군요.")
    if said:
        lines.append(" ".join(said))
    syms = d["sym"] or ([s for s in note["sym"]][-1:] if (d["ans"] or d["cond"]) else [])
    if d["longer"]:
        lines.append(
            "팬에 구운 고기를 **더 오래 구워** 부드러워지기는 어렵고, 오히려 더 질겨질 수 있어요. 오래 끓여 부드럽게 하는 방식은 "
            "찜·조림에 맞는 부위일 때 따로 쓰는 방법이에요."
        )
    for s in syms:
        if g == "meat" and s == "tough":
            how = answers.get("meat_method") or ("pan" if re.search(r"스테이크|구이|삼겹살|목살", dish) else None)
            if how is None:
                ask = "meat_method"
                lines.append(f"{dish}{'이' if _batchim(dish) else '가'} 질기면 부위와 조리 방법에 따라 해결이 달라요.")
            else:
                lines.append(_NOW[("meat", "tough_pan" if how == "pan" else "tough_boil")])
        elif g == "noodle" and s == "thin_sauce":
            lines.append(_NOW[("noodle", "thin_sauce_done" if "noodle_done" in cond else "thin_sauce")])
        elif g == "stirfry" and s == "soggy" and "burning" in note["sym"]:
            lines.append(
                "바닥이 타고 있으니 센 불로 물기를 날리는 방법은 쓰지 말고, 불을 낮춘 채 **나눠서** 볶아 주세요."
            )
        elif (g, s) in _NOW:
            lines.append(_NOW[(g, s)])
    if not syms and "noodle_done" in d["cond"] and "thin_sauce" in note["sym"]:
        lines.append(_NOW[("noodle", "thin_sauce_done")])
    if d["ans"] == "pan" and "tough" in note["sym"] and not d["sym"]:
        lines.append(_NOW[("meat", "tough_pan")])
    if d["ans"] == "boil" and "tough" in note["sym"] and not d["sym"]:
        lines.append(_NOW[("meat", "tough_boil")])
    if (d["howto"] or "only_grill" in d["cond"]) and g in _HOW_MD:
        lines.append(_HOW_MD[g])
    if g == "fish" and "fishy" in syms and "no_alcohol" not in cond and not d["howto"]:
        lines.append("원하시면 생강 같은 향 재료를 쓰는 방법도 볼 수 있어요.")
        if "fish_when" not in answers:
            ask = ask or "fish_when"
    if d["ans"] and note.get("asked") == "fish_when" and not d["sym"]:
        lines.append(
            "조리 전이라면 손질과 물기 제거부터 해 두세요. 굽는 중이라면 환기를 하고 불을 너무 세게 하지 마세요."
            if d["ans"] == "before"
            else "굽는 중이라면 환기를 하고 불을 너무 세게 하지 마세요."
        )
    lines = list(dict.fromkeys(lines))      # 2026-12-14: '팬에 구웠어' — 같은 안내가 두 번 붙던 것
    if len(lines) == len(said):
        lines.append("어떤 점이 문제인지 조금 더 말씀해 주세요.")
    # 손님 조건과 부딪히는 말은 빼고 (술 없이 → 술·맛술 언급 금지 · 굽는 방법만 → 다른 재료 제안 금지)
    if "no_alcohol" in cond:
        lines = [x for x in lines if not re.search(r"맛술|청주|소주|와인", x) or x.startswith("술(맛술")]
    if "only_grill" in cond:
        lines = [x for x in lines if "향 재료" not in x]
        ask = None
    blocks = [B.text("\n\n".join(lines + ([f"**{_ASKS[ask][0]}**"] if ask and note.get("asked") != ask else [])))]
    if ask and note.get("asked") != ask:
        blocks.append(B.chips(_ASKS[ask][1]))
        note["asked"] = ask
    else:
        note["asked"] = None
    blocks.append(
        {"type": "_skip"}   # 2026-12-14 GPT 검토: 묻지 않은 시스템 동작 설명은 뺀다
    )
    return blocks, note


def _batchim(w: str) -> bool:
    c = (w or " ")[-1]
    return "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 != 0
