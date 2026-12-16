"""조리 팁·문제 진단 — 짧은 질문은 짧게, 상품 검색·레시피 생성 없이 (2026-12-10 사용자 PDF · GPT 검토).

문제(PDF '파전을 과자처럼 빠삭하게 구울 수 있는 팁을 주세요'): 부침가루 추천 다음의 좁은 조리 질문에 답이 나오지 않고
'응답이 늦어지고 있어요'로 끝났다. 팁 질문에 레시피 작성·AI 검토·상품 검색 같은 무거운 처리가 걸린 것으로 보인다.
→ 전(부침개) 굽기 팁은 미리 정리한 내용으로 바로 답한다 (외부 호출 0회).

원칙 (GPT 검토 그대로)
- '과자처럼'은 식감을 말하는 표현 — 과자를 찾거나 튀김가루 구매를 붙이지 않는다.
- 묻지 않은 구매·재료 교체·전체 레시피 변경 없음. 확인되지 않은 배합 비율(가루:물, 튀김가루 섞는 비율)을 짓지 않는다.
- 원인을 단정하지 않고 쉬운 조정 하나 + 가장 쓸모 있는 질문 하나.
- 대화 상태에는 요리 이름과 손님이 말한 조리 조건(지금 가루 그대로·기름 적게·부침가루만)만 남긴다.

근거: 팬 예열·얇게 펴기·기름이 고르게 닿게·완성 뒤 철망에 올려 수증기 빼기 — 해물파전 조리 자료(새미네부엌 레시피 연구소
'해물파전')와 일반 조리 원리. 이 밖의 줄은 일반 조리 원리로 쓰고, 시간·온도·비율 숫자는 넣지 않는다.
"""

from __future__ import annotations

import re

from app.services.chat import blocks as B

SOURCE = (
    "팬 예열·얇게 펴기·기름 고르게·철망에서 수증기 빼기는 해물파전 조리 자료(새미네부엌 레시피 연구소)에도 나와요. "
    "숫자(온도·시간·배합 비율)는 가루 제품과 반죽 상태에 따라 달라 정하지 않았어요."
)

_DISH = re.compile(
    r"(해물\s*파전|김치\s*전|부추\s*전|감자\s*전|호박\s*전|녹두\s*전|빈대떡|파전|부침개|지짐이|장떡|전(?=을|이|은|\s*부치|\s*굽|\s*바삭))"
)
_CRISP = re.compile(r"바삭|빠삭|파삭|과자처럼|크리스피|눅눅(?:하지|해지지)\s*않|안\s*눅눅")
_TIP = re.compile(
    r"팁|요령|방법|하는\s*법|굽는\s*법|비법|노하우|어떻게|하려면|굽는\s*법|부치는\s*법|구울\s*수|부칠\s*수|알려|있을까|돼\?|되나"
)
_BUY = re.compile(r"추천|사고|살\s*(?:게|래|만한)|구매|주문|어디서\s*사|최저가|가격")

# 문제 진단 (증상 → 쉬운 조정 하나 + 질문 하나)
_SYMPTOMS: list[tuple[str, re.Pattern, str, str, list[str]]] = [
    (
        "soggy_center",
        re.compile(r"(가운데|속|안쪽|중간)\S*\s*(?:이|가)?\s*(?:축축|질척|덜\s*익|안\s*익|물컹|떡)"),
        "가운데 반죽이나 재료가 두껍게 몰리면 겉은 바삭해도 속이 축축하기 쉬워요.",
        "다음 장은 더 **작고 얇게** 펴 보세요. 재료가 한곳에 겹치지 않게 펼쳐 주세요.",
        ["해물을 많이 넣었어", "반죽이 묽은 것 같아"],
    ),
    (
        "soggy_after",
        re.compile(r"(접시|놓으면|두면|식으면|담으면|포개|쌓)\S*\s*.*(눅눅|축축|질겨|흐물)"),
        "구운 뒤 수증기가 빠지지 못하면 금방 눅눅해져요.",
        "완성한 전은 **포개지 말고** 철망 같은 데 잠깐 올려 김을 빼 주세요.",
        ["여러 장 미리 만들어야 해"],
    ),
    (
        "tear",
        re.compile(r"(뒤집|넘기)\S*\s*.*(찢어|부서|깨지|갈라|흩어)"),
        "전이 크고 얇은 데다 아랫면이 덜 굳었을 때 뒤집으면 찢어지기 쉬워요.",
        "우선 **작은 크기**로 부치고, 아랫면 가장자리가 굳어 팬에서 잘 움직일 때 뒤집어 보세요.",
        ["팬에 달라붙어", "프라이팬이 작아"],
    ),
    (
        "stick",
        re.compile(r"(팬|바닥)\S*\s*.*(달라붙|눌어|붙어)"),
        "팬이 덜 달궈졌거나 기름이 바닥 전체에 닿지 않으면 잘 달라붙어요.",
        "팬을 충분히 **예열**하고 기름을 바닥에 고르게 두른 뒤 반죽을 올려 보세요.",
        [],
    ),
    (
        "soggy_start",
        re.compile(r"(처음\s*부터|첨\s*부터|구울\s*때\s*부터|부칠\s*때\s*부터|아예)\s*.*(눅눅|축축|안\s*바삭)"),
        "처음부터 눅눅하면 반죽이 두껍거나 팬·기름 온도가 낮았을 수 있어요.",
        "팬을 충분히 **예열**하고, 반죽을 **얇게** 펴서 기름이 전 아래에 고르게 닿게 해 보세요.",
        ["기름은 거의 안 쓰고 싶어"],
    ),
]
# 2026-12-11 사용자: 답에서 '수증기 빼기'를 말해 놓고 "수증기 빼기는 어떻게 해요?"에 답하지 못했다 — 답에 쓴 요령은 풀어서 답한다
_HOWTO_TOPIC = [
    ("steam", re.compile(r"수증기\s*(?:를|을)?\s*빼|김\s*(?:을)?\s*빼|철망")),
    ("preheat", re.compile(r"예열|팬\s*(?:을|이)?\s*(?:충분히\s*)?달구|달궈")),
    ("thin", re.compile(r"얇게\s*펴|얇게\s*부치")),
    ("oil", re.compile(r"기름\s*(?:을|이)?\s*고르게|기름\s*(?:은|을)?\s*얼마")),
]
_HOWTO_ASK = re.compile(r"어떻게|방법|뭐(?:야|예요|에요|죠)|무슨\s*뜻|알려|요령|하는\s*(?:법|거)|왜")
HOWTO_MD = {
    "steam": ("**수증기 빼기**는 다 부친 전을 바로 접시에 겹쳐 담지 않는 거예요.\n\n"
              "- 팬에서 꺼낸 전을 **철망(식힘망)** 이나 뒤집은 채반 위에 한 장씩 올려 아래로도 김이 빠지게 해 주세요.\n"
              "- 철망이 없으면 접시에 **키친타월**을 깔고 그 위에 올려 주세요. 키친타월은 금방 축축해지니 젖으면 바꿔 주세요.\n"
              "- **포개지 마세요.** 여러 장이면 겹치지 않게 펼쳐 두거나, 먹기 직전에 한 장씩 부치는 편이 바삭해요.\n"
              "- 썰 때도 잠깐 김을 뺀 뒤 썰면 단면이 덜 눅눅해요."),
    "preheat": ("**팬 예열**은 반죽을 올리기 전에 팬과 기름을 충분히 데워 두는 거예요.\n\n"
                "- 팬을 먼저 달군 뒤 기름을 두르고, 기름이 팬 전체에 퍼질 때까지 잠깐 더 둬요.\n"
                "- **반죽을 조금 떨어뜨려 보세요.** 바로 지글지글 소리가 나면 준비된 거예요. 조용하면 조금 더 기다려요.\n"
                "- 한 번에 많이 올리면 팬 온도가 떨어져요 — 작게 여러 장으로 나눠 부쳐 주세요."),
    "thin": ("**얇게 펴기**는 반죽과 재료가 한곳에 두껍게 몰리지 않게 하는 거예요.\n\n"
             "- 파를 먼저 깔고 반죽은 재료를 겨우 덮을 만큼만 올려 주세요.\n"
             "- 해물은 한곳에 모으지 말고 고르게 흩어 주세요 — 몰린 곳에서 물이 나와 가운데가 축축해져요.\n"
             "- 뒤집개로 가장자리부터 살짝 눌러 두께를 고르게 맞춰 주세요."),
    "oil": ("**기름 고르게**는 전 아래 전체에 기름이 닿게 하는 거예요.\n\n"
            "- 기름을 팬 바닥 전체에 두르고, 굽는 동안 기름이 마르면 **가장자리에** 조금 더 둘러 주세요.\n"
            "- 팬을 살짝 기울여 기름이 전 아래로 들어가게 하면 가장자리까지 바삭해져요.\n"
            "- 기름이 너무 적으면 바삭함보다 구운 빵처럼 마르기 쉬워요."),
}
HOWTO_CHIP = {"steam": "수증기 빼기는 어떻게 해요?", "preheat": "팬 예열은 어떻게 해요?", "thin": "얇게 펴기는 어떻게 해요?",
              "oil": "기름은 어떻게 둘러요?"}
# 근거 자료 — 제휴 아님. 원문은 그 사이트에서 (링크만)
SOURCE_SITE = {"name": "새미네부엌 요리법연구소 (샘표)", "url": "https://www.semie.cooking/recipe-lab"}
_SOURCE_Q = re.compile(r"(?:새미네|세미네|semie)", re.I)


def source_question(text: str | None) -> bool:
    """'새미네부엌 레시피 연구소가 뭐야?'·'세미네 링크 줘' — 우리가 말한 근거 자료를 묻는 말."""
    return bool(_SOURCE_Q.search(text or "")) and not _BUY.search(text or "")


def source_blocks() -> list[dict]:
    md = ("**새미네부엌**은 샘표의 요리 브랜드예요. 거기 요리법연구소의 해물파전 자료를 조리 원리(예열·얇게 펴기·수증기 빼기)의 "
          "근거로 참고했어요. **저희와 제휴한 곳이 아니에요** — 광고·수수료 관계가 없고, 원문 내용은 그 사이트에서 확인해 주세요.")
    link = {"query": SOURCE_SITE["name"], "url": SOURCE_SITE["url"],
            "check": "해물파전 자료는 사이트에서 '해물파전'으로 찾아보세요"}
    return [B.text(md), B.search_links([link], title="근거 자료 사이트 바로가기", badge="제휴 아님 · 수수료 없음",
                                       note="외부 사이트로 연결돼요. 내용은 그 사이트 기준이에요.")]


_STAGE_CHIP = {"from_start": "처음부터 눅눅해", "after_plating": "접시에 놓으면 눅눅해", "wet_center": "겉은 바삭한데 가운데가 축축해"}


def drop_asked(blocks: list[dict], stages: list[str], cond: dict | None) -> list[dict]:
    """이미 들은 증상·조건은 다시 묻지 않는다 — 팁 끝 질문을 빼고, 말한 것과 같은 버튼을 뺀다."""
    out = []
    said = {_STAGE_CHIP[s] for s in stages if s in _STAGE_CHIP}
    if (cond or {}).get("keep_flour"):
        said.add("가루는 지금 있는 걸 쓸 거야")
    for b in blocks:
        d = b.get("data") or {}
        if b.get("type") == "text" and stages and QUESTIONS["sogginess_stage"]["ask"] in (d.get("md") or ""):
            md = re.sub(r"\s*지금은\s*\*\*처음부터 눅눅한가요, 구운 뒤 금방 눅눅해지나요\?\*\*", "", d["md"])
            words = {"from_start": "처음부터 눅눅", "after_plating": "접시에서 눅눅", "wet_center": "가운데 축축", "both": "처음부터·접시에서 눅눅"}
            md += "\n\n앞서 말씀하신 증상(" + " · ".join(words.get(s, s) for s in stages) + ") 기준으로 위 순서대로 해 보세요."
            b = dict(b, data=dict(d, md=md))
        elif b.get("type") == "chips":
            items = [c for c in d.get("items") or [] if c not in said]
            if not items:
                continue
            b = dict(b, data=dict(d, items=items))
        out.append(b)
    return out


_PAN = re.compile(r"(?:전|부침개|파전|빈대떡|지짐이|부침|전병|지짐)$")


_DONE = re.compile(r"다\s*구웠|다\s*부쳤|이미\s*(?:구운|부친|다\s*구)|완성(?:했|됐|된)|먹(?:고\s*있|는\s*중)|접시에\s*(?:담았|올렸)")
_COOKING = re.compile(r"굽는\s*중|부치는\s*중|지금\s*(?:굽|부치)|팬에\s*(?:있|올려\s*놨)")
DONE_NOW = ("**지금 있는 전은** 팬을 다시 달궈 기름을 조금 두르고, 앞뒤로 다시 구워 가운데 수분을 날려 보세요. "
            "꺼낸 뒤에는 포개지 말고 철망이나 키친타월 위에 두세요.")
DONE_SHORT = "지금 있는 전은 팬에 앞뒤로 다시 짧게 굽고, 꺼내서 포개지 않게 두세요. 아래는 다음에 부칠 때 요령이에요."


# 2026-12-16 사용자 PDF · GPT 검토: 첫 답에 지금 장·다음 장·보관까지 한꺼번에 말해 지금 할 일이 묻혔다 — 지금 할 일만, 나머지는 접는다
COOKING_NOW = ("**지금 팬에 있는 전은** 중불에서 뒤집개로 살짝 눌러 펴고, 뚜껑 없이 조금 더 익혀 주세요.")
AFTER_QUIET = "다음 장은 팬을 충분히 **예열**하고, 반죽을 조금 떨어뜨려 **바로 지글거릴 때** 올려 보세요."
NEXT_TIME = ("- 다음 장은 **작고 얇게** 펴고, 팬을 충분히 **예열**한 뒤 부쳐 주세요.\n"
             "- 다 익으면 **포개지 말고** 철망이나 키친타월 위에 두세요.")
_SYMPTOM_SAY = {"from_start": "처음부터 눅눅했", "wet_center": "가운데도 축축했", "after_plating": "접시에 놓으면 눅눅해졌"}


def symptom_lead(stages: list[str]) -> str:
    """'처음부터 눅눅했고 가운데도 축축했군요.' — 들은 증상을 한 문장으로 (2026-12-14)."""
    parts = [_SYMPTOM_SAY[x] for x in stages if x in _SYMPTOM_SAY]
    if not parts:
        return "눅눅했군요."
    return "고 ".join(parts) + "군요."


def now_stage(text: str | None) -> str | None:
    """'다 구웠어' → done · '지금 굽는 중' → cooking · 모르면 None (묻지 않는다 — 다음 조치를 바꿀 때만 묻는다)."""
    t = text or ""
    if _DONE.search(t):
        return "done"
    if _COOKING.search(t):
        return "cooking"
    return None


def keeps_flour(text: str | None) -> bool:
    return bool(_KEEP_FLOUR.search(text or ""))


def pan_dish(dish: str | None) -> bool:
    """팬에 부치는 요리(전·부침개)인가 — 이 파일의 굽기·눅눅함 상담은 이 요리들에만 맞다."""
    return bool(dish) and bool(_PAN.search(re.sub(r"\s+", "", dish)))


def late_answer(text: str | None, dish: str, tip: dict) -> tuple[str, str] | None:
    """질문을 닫은 뒤 앞 답의 버튼을 누른 말 — 이 요리에서 이미 물었던 질문의 답이면 (질문 번호, 값)."""
    t = (text or "").strip()
    if not t or len(t) > 20 or _BUY.search(t) or tip.get("dish") != dish:
        return None
    asked = list((tip.get("answers") or {}).keys())
    for qid in [q for q in asked if q in QUESTIONS] + [q for q in QUESTIONS if q not in asked]:
        kind, val = match_answer(t, pending(qid, dish))
        if kind == "answer" and (qid in asked or t in QUESTIONS[qid]["chips"]):
            return qid, val
    return None


_FREE_QIDS = ("sizzle", "center_cause")   # 증상 질문(sogginess_stage)·팬에서의 상태(pan_sound, "눅눅" 낱말)는 상담 흐름이 받는다
_FIX = re.compile(r"아까\s*(?:잘못|틀리게)|잘못\s*말|정정|다시\s*말하면|사실은|아니\s*,|아니야\s*,?")
_BUY_REQ = re.compile(r"추천\s*해|찾아\s*(?:줘|봐)|보여\s*(?:줘|주세요)|사\s*(?:려고|고\s*싶|야\s*돼)|살\s*(?:래|게)|주문|구매")


# ── 2026-12-14 사용자 PDF('가루를 바꾸거나 재료를 더 넣고 싶지는 않아' → 레시피 만들기) · GPT 검토 ──────────────
# 부정은 앞 말 전체에 걸린다: 'A하거나 B하고 싶지 않아' = A 금지 + B 금지
_NEG_TAIL = re.compile(r"(?:싶지\s*(?:는\s*)?않|싫|하지\s*(?:마|말|않)|안\s*할|말고\s*싶|않을래|않고\s*싶)")
_NO_FLOUR = re.compile(r"가루\S*\s*(?:를|을)?\s*(?:안\s*)?(?:바꾸|바꿀|새로\s*사|다른\s*걸)")
# 2026-12-14 GPT 설계(부정 범위): '다른 재료도 추가하기 싫어'처럼 '더' 없이 '추가'만 말해도 재료 추가 없음
_NO_ADD = re.compile(r"(?:재료|다른\s*거|뭘|뭐)\S*\s*(?:를|을|도)?\s*(?:(?:더|추가로|새로)\s*(?:넣|추가|사)|추가\s*(?:하|는|로))")


def constraints(text: str | None) -> dict:
    """'가루를 바꾸거나 재료를 더 넣고 싶지는 않아' → {keep_flour, no_add}. 부정 꼬리가 없으면 빈 dict (요청일 수 있음)."""
    t = " ".join((text or "").split())
    if not _NEG_TAIL.search(t):
        return {}
    out = {}
    if _NO_FLOUR.search(t):
        out["keep_flour"] = True
    if _NO_ADD.search(t):
        out["no_add"] = True
    return out


# 조리 이력 — '오징어, 부침가루로 반죽을 만들고, 식용유로 팬에 넉넉하게 두르고 만들었어'. 쓴 재료 ≠ 지금 있는 재료 (보유로 기록 안 함)
_HISTORY = re.compile(r"(?:으로|로)\s*(?:반죽|부쳤|구웠|만들었|만들고|했)|(?:두르고|넣고|섞고)\s*(?:만들었|부쳤|구웠|했)|만들었어|부쳤어")
_OIL = {"plenty": re.compile(r"(?:기름|식용유|오일)\S*\s*(?:로|을|를)?\s*.{0,8}(?:넉넉|많이|듬뿍|흥건)"),
        "little": re.compile(r"(?:기름|식용유|오일)\S*\s*(?:로|을|를)?\s*.{0,8}(?:조금|살짝|적게|약간)")}


def history(text: str | None, dish: str | None = None) -> dict | None:
    """조리 이력 — {used: [재료], oil: plenty|little|None}. 재료 이름 둘 이상이거나 기름 양을 말했을 때만."""
    from app.services.chat import dish_ctx

    t = " ".join((text or "").split())
    if not _HISTORY.search(t) or _BUY_REQ.search(t) or "?" in t:
        return None
    pool = (dish_ctx.ingredients(dish) if dish and dish_ctx.known(dish) else []) + ["식용유", "기름", "부침가루", "튀김가루", "밀가루", "물"]
    used = []
    for p in pool:
        w = re.sub(r"\s*\(.*?\)", "", p)
        if w and w in t and w not in used:
            used.append(w)
    for w in re.findall(r"([가-힣]{2,5})(?:,|와|과|랑|하고)\s", t + " "):
        if w not in used and w not in ("반죽", "팬에", "그리고") and not re.search(r"(?:고|어|서|게|며|해)$", w):
            used.append(w)
    oil = next((k for k, rx in _OIL.items() if rx.search(t)), None)
    if len(used) < 2 and not oil:
        return None
    return {"used": used[:6], "oil": oil}


def free_answer(text: str | None, tip: dict) -> tuple[str, str] | None:
    """2026-12-14 사용자 PDF('팬에 반죽을 넣자마자 바로 지글지글했어' → '반죽' 상품 검색): 지금 기다리는 질문이 아니어도
    이 요리 상담의 다른 질문(팬 반응·가운데 원인)의 답이면 (질문 번호, 값). 구매 부탁이 있으면 None."""
    t = " ".join((text or "").split())
    if not t or len(t) > 60 or _BUY_REQ.search(t) or not tip.get("dish"):
        return None
    t = t.replace(tip["dish"], " ").strip()        # '해물파전이 눅눅'의 '해물'을 '해물을 많이 넣었어'로 읽지 않게
    if not t or re.search(r"다시\s*넣|빼\s*(?:줘|줄래|고)|없어|있어|있네|조건|정리|레시피", t):
        return None                                 # 재료 기록·요약 같은 다른 말 ('새우도 다시 넣을래')
    for qid in _FREE_QIDS:
        if qid == "sizzle" and not re.search(r"지글|조용|소리|치익|바로", t):
            continue
        if qid == "center_cause" and not re.search(r"많이|묽|되직|질어|넣었", t):
            continue
        kind, val = match_answer(t, pending(qid, tip["dish"]))
        if kind == "answer":
            return qid, val
    return None


def is_fix(text: str | None) -> bool:
    return bool(_FIX.search(text or ""))


def restates_symptom(text: str | None, dish: str | None = None) -> bool:
    """'해물파전이 눅눅' — 이미 말한 증상을 다시 말함 (새 답이 아님).
    2026-12-14 사용자 PDF: '마른오징어무국을 만들었는데 눅눅해'를 해물파전 증상으로 읽었다 — 다른 요리 이름이 있으면 아님."""
    t = " ".join((text or "").split())
    if dish:
        t = t.replace(dish, " ").strip()
    from app.services.chat import soup_tip

    if soup_tip.dish_in(t) or _dish_of(t) or re.search(r"[가-힣]{2,}(?:국|찌개|탕|볶음|조림|구이|무침|전)(?:을|를|이|가|은|는)?\s", t + " "):
        return False
    rest = re.sub(r"^(?:이|가|은|는|도)\s*", "", t)
    return bool(re.fullmatch(r"(?:너무|좀|또|계속|자꾸|아직)?\s*(?:눅눅|축축|질척)[가-힣]{0,4}[.!~?]*", rest))


def also_from_start(text: str | None) -> bool:
    """'처음부터 눅눅하고 가운데가 축축해' — 가운데 증상과 함께 처음부터 눅눅했다고도 말했나."""
    return bool(next(rx for code, rx, *_ in _SYMPTOMS if code == "soggy_start").search(text or ""))


_SMALL_PAN = re.compile(r"(팬|프라이팬)\S*\s*(?:이|가)?\s*(작|좁)")
_MAKE_AHEAD = re.compile(r"(미리|여러\s*장|많이)\s*.*(만들|부쳐|구워)")
_LOW_OIL = re.compile(r"기름\S*\s*(?:은|을|는)?\s*(?:거의\s*)?(?:안|적게|조금만|줄이|빼고|없이)")
_MORE_OIL = re.compile(r"기름\S*\s*(?:은|을)?\s*(?:조금\s*)?(?:더|넉넉히)\s*(?:써|넣|둘러)\S*\s*(?:도\s*)?(?:돼|괜찮)")
_MIX_Q = re.compile(
    r"(튀김\s*가루|전분|감자\s*전분|얼음물|탄산수|찬물)\S*\s*.*(섞|넣|써)\S*\s*(?:도|면)?\s*(?:돼|될까|되나|괜찮|좋아)"
)
_KEEP_FLOUR = re.compile(
    r"(가루|부침가루)\S*\s*(?:는|은)?\s*(?:지금|집에)\s*(?:있는|있던)\s*(?:걸|거|것)|부침\s*가루\s*만\s*(?:으로|쓸|할)"
    # 2026-12-11 사용자 PDF '가루는 바꾸지 않고 해결하고 싶어'
    r"|(가루|부침가루)\S*\s*(?:는|은)?\s*(?:안\s*바꾸|바꾸지\s*않|안\s*바꿔|그대로)"
)
# 2026-12-11 사용자 PDF '소스 말고 굽는 방법만 간단히 알려줘' — 레시피 전체가 아니라 굽는 요령만
_HOW_COOK = re.compile(r"(?:굽|부치|지지)\S*\s*(?:는)?\s*(?:방법|법|요령)")
_WHOLE_RECIPE = re.compile(r"레시피|만드는\s*(?:법|방법)|순서|인분")
_MANY_SEAFOOD = re.compile(r"해물|오징어|새우|조개")


def _dish_of(text: str) -> str | None:
    if m := _DISH.search(text or ""):
        d = re.sub(r"\s+", "", m.group(1))
        return "전" if d == "전" else d
    return None


def detect(text: str | None, ctx: dict | None = None) -> dict | None:
    """{'kind': tip|symptom|mix|oil_less|oil_more|keep_flour|small_pan|make_ahead, 'dish', ...} 또는 None.
    ctx — 바로 앞 차례가 조리 팁이었으면 {'dish':…}: 요리 이름 없는 짧은 후속 말도 받는다."""
    t = (text or "").strip()
    if not t or len(t) > 80 or _BUY.search(t):
        return None
    dish = _dish_of(t)
    follow = bool(ctx and ctx.get("dish"))
    if not dish and not follow:
        return None
    dish = dish or ctx["dish"]
    for code, rx, cause, fix, chips in _SYMPTOMS:
        if rx.search(t):
            return {"kind": "symptom", "dish": dish, "code": code, "cause": cause, "fix": fix, "chips": chips}
    if follow and _HOWTO_ASK.search(t) and (topic := next((k for k, rx in _HOWTO_TOPIC if rx.search(t)), None)):
        return {"kind": "howto", "dish": dish, "topic": topic}
    if _MIX_Q.search(t):
        return {"kind": "mix", "dish": dish, "what": _MIX_Q.search(t).group(1)}
    if _MORE_OIL.search(t) and follow:
        return {"kind": "oil_more", "dish": dish}
    if _LOW_OIL.search(t):
        return {"kind": "oil_less", "dish": dish}
    if _KEEP_FLOUR.search(t) and follow:
        return {"kind": "keep_flour", "dish": dish, "only": flour_only(t)}
    if _SMALL_PAN.search(t):
        return {"kind": "small_pan", "dish": dish}
    if _MAKE_AHEAD.search(t) and follow:
        return {"kind": "make_ahead", "dish": dish}
    if follow and _MANY_SEAFOOD.search(t) and re.search(r"많이|가득|듬뿍", t):
        return {
            "kind": "symptom",
            "dish": dish,
            "code": "much_filling",
            "cause": "해물이 한곳에 겹치면 그 부분에서 물이 나와 눅눅해지기 쉬워요.",
            "fix": "해물을 **한곳에 몰지 말고 나누어** 펼쳐 주세요. 반죽에 가루를 무작정 더 넣는 방법은 권하지 않아요.",
            "chips": [],
        }
    if follow and _HOW_COOK.search(t) and not _WHOLE_RECIPE.search(t):
        return {"kind": "tip", "dish": dish, "phrase": None}
    if _CRISP.search(t) and (_TIP.search(t) or follow):
        return {"kind": "tip", "dish": dish, "phrase": (m.group(0) if (m := re.search(r"과자처럼\s*\S*", t)) else None)}
    return None


def answer(d: dict, cond: dict | None = None) -> tuple[list[dict], dict]:
    """(블록, 바뀐 조리 조건). 조건은 손님이 말한 것만: keep_flour · low_oil · flour_only."""
    cond = dict(cond or {})
    dish = d["dish"]
    k = d["kind"]
    tail = {"type": "_skip"}   # 2026-12-14 GPT 검토: 손님이 묻지 않은 시스템 동작 설명('상품은 찾지 않았어요')은 뺀다
    if k == "howto":
        topic = d["topic"]
        src = B.notice("같은 방법이 해물파전 조리 자료(새미네부엌 요리법연구소)에도 나와요 · 숫자(온도·시간)는 정하지 않았어요.")
        others = [HOWTO_CHIP[x] for x in HOWTO_CHIP if x != topic][:2] + ["새미네부엌이 어디예요?"]
        return [B.text(HOWTO_MD[topic]), src, B.chips(others)], cond
    if k == "tip":
        lead = f"과자처럼 바삭한 {dish}을 원하시면" if d.get("phrase") else f"{dish}을 바삭하게 하려면"
        md = (
            f"{lead}, 가루를 바꾸기 전에 **얇게 펴기 · 팬 예열 · 수증기 빼기**부터 해 보세요.\n\n"
            "- 반죽과 재료를 한꺼번에 두껍게 올리지 말고 **얇게** 펴세요. 큰 한 장보다 작은 여러 장이 다루기 쉬워요.\n"
            "- 팬을 충분히 **예열**하고 기름을 두른 뒤, 굽는 동안 기름이 전 아래에 **고르게** 닿게 하세요.\n"
            "- 완성한 전은 **포개지 말고** 철망 같은 데 잠깐 올려 김을 빼 주세요.\n\n"
            + ("해물은 속까지 충분히 익히면서 바삭함을 맞춰야 해요. " if "해물" in dish else "")
            + "지금은 **처음부터 눅눅한가요, 구운 뒤 금방 눅눅해지나요?**"
        )
        blocks = [
            B.text(md),
            B.notice(SOURCE),
            B.chips(
                [
                    "처음부터 눅눅해",
                    "접시에 놓으면 눅눅해",
                    "겉은 바삭한데 가운데가 축축해",
                    "가루는 지금 있는 걸 쓸 거야",
                ]
            ),
        ]
        return blocks, cond
    if k == "symptom":
        md = f"{d['cause']} {d['fix']}"
        if d["code"] == "soggy_center":
            md += (
                "\n\n원인을 하나로 단정할 수는 없어요 — 해물을 많이 넣었는지, 반죽이 묽은지 알려 주시면 더 좁혀 볼게요."
            )
        out = [B.text(md)]
        if d.get("chips"):
            out.append(B.chips(d["chips"]))
        return out + [tail], cond
    if k == "mix":
        what = re.sub(r"\s+", "", d["what"])
        if cond.get("flour_only"):
            md = f"지금은 **부침가루만** 쓰시기로 해서 {what}은 넣지 않는 쪽으로 볼게요. 굽는 방법(얇게·예열·수증기 빼기)으로 맞춰 보세요."
        else:
            md = (
                f"{what}을 섞는 방법도 있지만, 지금 쓰시는 가루 제품과 반죽 상태를 모른 채 **비율을 정하지는 않을게요.** "
                "재료를 바꾼 것으로 처리하지도 않았어요. 제품 포장의 조리법에 섞는 방법이 적혀 있으면 그것을 따르는 게 가장 안전해요."
            )
        return [B.text(md), B.chips(["아니, 부침가루만으로 할래"]), tail], cond
    if k == "oil_less":
        cond["low_oil"] = True
        md = (
            "기름을 줄이는 조건과 아주 바삭한 표면은 서로 부딪힐 수 있어요. 우선 **작고 얇게** 부치고 팬을 충분히 예열해 보세요 — "
            "다만 기름을 넉넉히 쓸 때와 같은 바삭함을 약속드리지는 못해요."
        )
        return [B.text(md), B.chips(["기름 조금 더 써도 돼"]), tail], cond
    if k == "oil_more":
        cond.pop("low_oil", None)
        md = "기름 최소화 조건은 풀게요 — 기름을 전 아래에 고르게 닿을 만큼 둘러 보세요. 다른 조건은 그대로예요."
        return [B.text(md), tail], cond
    if k == "keep_flour":
        cond["keep_flour"] = True
        if d.get("only"):
            cond["flour_only"] = True
            md = "**부침가루만** 쓰는 조건으로 둘게요. 섞는 가루 없이 굽는 방법(얇게 · 팬 예열 · 수증기 빼기)으로 맞춰 보세요."
            return [B.text(md), tail], cond
        md = "새 가루를 사지 않고, **지금 가루 그대로** 굽는 방법만 맞춰 볼게요. 얇게 펴기 · 팬 예열 · 수증기 빼기부터 해 보세요."
        return [B.text(md), tail], cond
    if k == "small_pan":
        md = "팬보다 크게 만들기보다는 **작은 전 여러 장**으로 나누는 편이 뒤집기도 쉽고 가운데까지 고르게 익어요."
        return [B.text(md), B.chips(["뒤집을 때 자꾸 찢어져"]), tail], cond
    if k == "make_ahead":
        md = (
            "여러 장을 미리 만들 때는 **한 장씩 놓을 자리**부터 마련해 포개지 않게 두세요. "
            "보관·다시 데우는 시간은 확인된 자료가 없어 지금 정해 드리지 않을게요."
        )
        return [B.text(md), tail], cond
    return [B.text("어떤 점이 궁금하신지 조금만 더 알려 주세요.")], cond


def flour_only(text: str) -> bool:
    return bool(re.search(r"부침\s*가루\s*만\s*(?:으로|쓸|할)", text or ""))


# ── 직전 질문의 답 (2026-12-10 사용자 PDF '처음 부터 눅눅해요' · GPT 검토) ─────────────────────────────────────
# AI 가 "처음부터 눅눅한가요, 구운 뒤 금방 눅눅해지나요?"라고 물은 뒤 손님이 "처음 부터 눅눅해요"라고 답했는데, 띄어쓰기로
# 증상 규칙을 비껴가 쇼핑으로 넘어갔고 오타 고치기가 '부터'를 '부사'(앞서 소개한 사과 품종)로 바꿔 검색했다.
# → AI 가 질문을 하면 답을 받을 틀(pending: kind=cook_q)을 대화 상태에 두고, 다음 말을 **먼저** 그 질문의 답으로 읽는다.
#   분명한 새 요청('됐고 부침가루 다시 보여줘')이면 질문을 닫고 넘긴다. 관련은 있는데 모호하면 상품 검색으로 보내지 않고 되묻는다.
QUESTIONS: dict[str, dict] = {
    "sogginess_stage": {
        "ask": "처음부터 눅눅한가요, 구운 뒤 금방 눅눅해지나요?",
        "options": ["from_start", "after_plating", "wet_center"],
        "chips": ["처음부터 눅눅해", "접시에 놓으면 눅눅해", "겉은 바삭한데 가운데가 축축해"],
    },
    "sizzle": {
        "ask": "반죽을 올렸을 때 바로 지글지글했나요, 한동안 조용했나요?",
        "options": ["sizzled", "quiet"],
        "chips": ["바로 지글지글했어", "한동안 조용했어", "잘 모르겠어"],
    },
    # 2026-12-16: 소리가 났다면 다음에 볼 것 — 두께와 물기 (답에 따라 지금 할 일이 다르다)
    "center_state": {
        "ask": "가운데가 두껍거나 물기가 모여 있나요?",
        "options": ["thick", "wet", "neither"],
        "chips": ["가운데가 두꺼워", "물기가 모여 있어", "둘 다 아니야"],
    },
    "center_cause": {
        "ask": "해물을 많이 넣었나요, 반죽이 묽은 편인가요?",
        "options": ["much_filling", "thin_batter"],
        "chips": ["해물을 많이 넣었어", "반죽이 묽은 것 같아", "잘 모르겠어"],
    },
    # 2026-12-14 GPT 검토: 다 구운 전 — 겉색에 따라 다시 굽는 불이 달라진다
    "surface": {
        "ask": "지금 겉면은 이미 많이 노릇한가요, 아니면 색도 연한 편인가요?",
        "options": ["browned", "pale"],
        "chips": ["겉은 노릇해", "색이 연해", "잘 모르겠어"],
    },
    # 2026-12-14 사용자 검토: 증상을 들으면 원인 질문보다 '지금 어떤 상태인지'를 먼저 — 안내가 달라진다
    "cook_when": {
        "ask": "지금도 팬에서 굽는 중인가요, 아니면 다 구워서 꺼내 놓은 상태인가요?",
        "options": ["cooking", "done", "next"],
        "chips": ["아직 굽고 있어", "다 구워서 꺼냈어", "다음에 잘 만들고 싶어"],
    },
    "pan_sound": {
        "ask": "다 구운 전을 팬에서 꺼내기 직전, 뒤집개로 두드리면 바삭한 소리가 났나요?",
        "options": ["crisp_in_pan", "soft_in_pan"],
        "chips": ["팬에선 바삭했어", "팬에서도 눅눅했어"],
    },
}
# 2026-12-16: '첫 번째 장이야'는 첫째 보기를 고른 말이 아니라 장 이야기다 — 뒤에 '장'이 오면 보기 번호로 읽지 않는다
_ANS: dict[str, list[tuple[str, re.Pattern]]] = {
    "surface": [
        ("pale", re.compile(r"연해|연한|하얘|허여|색이\s*(?:안|없)|두\s*번째(?!\s*장)|2\s*번")),
        ("browned", re.compile(r"노릇|갈색|진해|진한|탔|첫\s*번째(?!\s*장)|1\s*번")),
    ],
    "cook_when": [
        ("next", re.compile(r"다음에|다음번|다음엔|다음\s*장|잘\s*만들고|세\s*번째(?!\s*장)|3\s*번")),
        ("done", re.compile(r"다\s*구웠|다\s*구워|꺼냈|다\s*부쳤|완성|먹으려|먹고\s*있|접시에|두\s*번째(?!\s*장)|2\s*번")),
        ("cooking", re.compile(r"아직|굽고\s*있|굽는\s*중|부치(?:고\s*있|는\s*중)|팬에\s*있|첫\s*번째(?!\s*장)|1\s*번")),
    ],
    "sogginess_stage": [
        ("both", re.compile(r"둘\s*다|다\s*그래|모두|전부|두\s*개\s*다")),
        ("wet_center", re.compile(r"가운데|속|안쪽|중간|세\s*번째(?!\s*장)|3\s*번")),
        (
            "after_plating",
            re.compile(
                r"접시|놓으면|놓고|두면|식으면|지나면|나중|구운\s*(?:뒤|다음|후)|다\s*굽고|"
                r"두\s*번째(?!\s*장)|2\s*번|뒤에\s*(?:거|것)|금방|조금\s*있다"
            ),
        ),
        (
            "from_start",
            re.compile(
                r"처음|첨|시작|부칠\s*때|구울\s*때|굽는\s*(?:동안|중)|팬에서|첫\s*번째(?!\s*장)|1\s*번|앞에\s*(?:거|것)|"
                r"처음\s*부터|아예|원래"
            ),
        ),
    ],
    "sizzle": [
        # 2026-12-11 사용자 PDF '반죽을 올려도 지글지글하지 않아' → '바로 지글지글'로 읽었다 — 부정형을 먼저
        ("quiet", re.compile(r"조용|안\s*(?:났|나|들)|못\s*들|소리\s*(?:가\s*)?없|안\s*지글|지글\s*(?:지글)?\s*(?:하지|거리지|대지)\s*않|지글\s*(?:지글)?\s*(?:안|않|없)"
                             r"|올려도\s*(?:소리|지글)|두\s*번째(?!\s*장)|2\s*번|뒤에\s*(?:거|것)")),
        ("sizzled", re.compile(r"지글|치익|바로|소리\s*났|첫\s*번째(?!\s*장)|1\s*번|앞에\s*(?:거|것)")),
    ],
    "center_state": [
        ("neither", re.compile(r"둘\s*다\s*(?:아니|아냐|없|괜찮)|아니야|아니요|아뇨|괜찮|안\s*(?:두꺼|축축)|없어")),
        ("thick_wet", re.compile(r"둘\s*다|다\s*그래|두꺼\S*\s.*(?:물기|축축)")),
        ("thick", re.compile(r"두꺼|두껍|도톰|뚱뚱|첫\s*번째(?!\s*장)|1\s*번")),
        ("wet", re.compile(r"물기|축축|질척|물이|흥건|두\s*번째(?!\s*장)|2\s*번|^\s*(?:응|네|맞아)")),
    ],
    "center_cause": [
        ("both", re.compile(r"둘\s*다|다\s*그래|모두")),
        ("much_filling", re.compile(r"해물|오징어|새우|재료|많이|듬뿍|첫\s*번째(?!\s*장)|1\s*번")),
        ("thin_batter", re.compile(r"묽|물이\s*많|물을\s*많이|반죽|두\s*번째(?!\s*장)|2\s*번")),
    ],
    "pan_sound": [
        ("soft_in_pan", re.compile(r"팬에서도|안\s*났|눅눅|소리\s*(?:가\s*)?없|두\s*번째(?!\s*장)|2\s*번")),
        ("crisp_in_pan", re.compile(r"났|바삭|첫\s*번째(?!\s*장)|1\s*번|팬에선")),
    ],
}
# 2026-12-14 GPT 설계 ③: 답을 거절한 말('그건 패스')도 모름처럼 — 같은 질문을 다시 묻지 않고 그 칸 없이 안내한다
_UNSURE = re.compile(r"모르|몰라|글쎄|헷갈|기억\s*(?:이\s*)?안|확인\s*(?:을\s*)?못|애매|패스|넘어가|그건\s*됐|말하기\s*(?:싫|어려)")
# 분명한 새 요청 — 질문을 닫고 다른 경로로 (상품을 찾는 말·다른 일)
_NEW_REQ = re.compile(
    r"됐고|됐어\s*그냥|그만|말고\s*\S+\s*(?:추천|찾아|보여)|(?:추천|찾아|검색|보여)\s*(?:해\s*)?(?:줘|주세요|줄래)|"
    r"레시피|만드는\s*(?:법|방법)|가격|얼마|살래|살게|살\s*거|사고\s*싶|담아|담기|구매|주문|링크|판매처|상세|"
    r"\S+\s*(?:은|는)\s*(?:집에\s*)?있어|빼고|빼\s*줘"
)
_BUY_WORD = re.compile(r"추천|찾아|검색|사고|살래|주문|최저가|가격")
_STATE_WORD = re.compile(
    r"눅눅|축축|질척|물컹|떡\s*(?:졌|져)|탔|타\s*(?:버|서|요)|찢어|부서|달라붙|안\s*익|덜\s*익|퍽퍽|딱딱|질겨|기름져|느끼|"
    r"바삭(?:하지|하지가)?\s*않|안\s*바삭|흐물"
)


# 2026-12-14 GPT 검토: '(으)로'·'(이)라고' 같은 조사 흔적 없이, 손님 말을 문장으로 받아 준다
NATURAL = {
    "from_start": "처음부터 눅눅했던 거군요", "after_plating": "접시에 놓은 뒤 눅눅해지는 거군요",
    "wet_center": "겉은 괜찮은데 가운데가 축축한 거군요", "both": "처음부터 눅눅하고 접시에서 더 눅눅해지는 거군요",
    "sizzled": "반죽을 넣자마자 소리가 났던 거군요", "quiet": "반죽을 넣고 한동안 소리가 없었던 거군요",
    "thick": "가운데가 두꺼웠군요", "wet": "가운데에 물기가 모였군요", "thick_wet": "가운데가 두껍고 물기도 있군요",
    "neither": "가운데는 괜찮군요",
    "much_filling": "해물을 많이 넣으셨군요", "thin_batter": "반죽이 묽었던 것 같군요",
    "crisp_in_pan": "팬에서는 바삭했군요", "soft_in_pan": "팬에서부터 눅눅했군요",
}
SAME = {
    "sizzled": "네, 반죽을 넣자마자 소리가 났던 조건으로 볼게요.", "quiet": "네, 넣고 한동안 조용했던 조건으로 볼게요.",
}


def answer_label(qid: str, val: str | None) -> str:
    """기록한 답 값 → 화면 버튼 말 ('sizzled' → '바로 지글지글했어'). 모르면 값 그대로."""
    q = QUESTIONS.get(qid) or {}
    opts, chips = q.get("options") or [], q.get("chips") or []
    if val in opts and opts.index(val) < len(chips):
        return chips[opts.index(val)]
    return {"both": "둘 다", None: "잘 모르겠어"}.get(val, str(val))


def pending(qid: str, dish: str) -> dict:
    return {"kind": "cook_q", "id": qid, "dish": dish}


def match_answer(text: str | None, pq: dict) -> tuple[str, str | None]:
    """('answer', 값) · ('unsure', None) · ('new', None) · ('clarify', None) · ('none', None)."""
    t = " ".join((text or "").split())
    if not t:
        return "none", None
    qid = pq.get("id")
    if _NEW_REQ.search(t) and not _UNSURE.search(t):
        return "new", None
    for val, rx in _ANS.get(qid, []):
        if rx.search(t):
            return "answer", val
    if _UNSURE.search(t):
        return "unsure", None
    if len(t) <= 20 and (_STATE_WORD.search(t) or re.fullmatch(r"[가-힣\s.,!?~]+", t)):
        return "clarify", None
    return "none", None


def ask_blocks(qid: str, lead: str | None = None) -> list[dict]:
    q = QUESTIONS[qid]
    md = (lead + "\n\n" if lead else "") + f"**{q['ask']}**"
    return [B.text(md), B.chips(q["chips"])]


def answer_pending(pq: dict, kind: str, val: str | None) -> tuple[list[dict], dict | None]:
    """(블록, 다음 pending). 원인을 단정하지 않고 쉬운 조정 하나 + 다음 판단에 필요한 질문 하나."""
    dish = pq.get("dish") or "전"
    qid = pq.get("id")
    tail = {"type": "_skip"}
    if kind == "clarify":
        return ask_blocks(qid, "앞서 여쭌 질문의 답으로 들었는데 어느 쪽인지 잘 모르겠어요."), pq
    if kind == "unsure":
        if qid == "sogginess_stage":
            return ask_blocks("pan_sound", "괜찮아요, 관찰하기 쉬운 것부터 볼게요."), pending("pan_sound", dish)
        if qid == "sizzle":
            md = (
                "다음 장을 부칠 때 반죽을 **조금만 먼저** 팬에 떨어뜨려 보세요. 바로 지글거리면 팬이 준비된 거예요 — "
                "그때 나머지 반죽을 얇게 펴 올리세요."
            )
            return [B.text(md), tail], None
        if qid == "center_state":
            md = "뒤집개로 가운데를 살짝 눌러 보세요. 푹 들어가거나 물기가 배어 나오면 **눌러 펴서 조금 더** 익혀 주세요."
            return [B.text(md), tail], None
        if qid == "center_cause":
            md = (
                "다음 장은 해물을 **한곳에 몰지 말고 나눠** 올리고, 반죽은 재료를 겨우 붙일 정도로 **얇게** 펴 보세요. "
                "그래도 가운데가 축축하면 다시 알려 주세요."
            )
            return [B.text(md), tail], None
        return ask_blocks(qid, "괜찮아요."), pq
    if qid == "sogginess_stage":
        if val in ("from_start", "both"):
            md = (
                "처음부터 눅눅하다면 **굽는 초반 상태**를 먼저 살펴보면 좋아요. 다음 장은 **작고 얇게** 펴고, 팬을 충분히 "
                "**예열**한 뒤 부쳐 보세요. 구운 뒤 김을 빼는 것보다 먼저 볼 부분이에요."
            )
            if val == "both":
                md = (
                    "둘 다라면 굽는 초반부터 먼저 잡아요. "
                    + md
                    + " 완성한 전은 포개지 말고 철망에 잠깐 올려 김도 빼 주세요."
                )
            return ask_blocks("sizzle", md), pending("sizzle", dish)
        if val == "after_plating":
            md = (
                "팬에서는 괜찮은데 접시에서 눅눅해지면 **수증기**가 빠지지 못한 경우가 많아요. 완성한 전은 **포개지 말고** "
                "철망 같은 데 잠깐 올려 김을 빼 주세요. 여러 장이면 한 장씩 놓을 자리를 먼저 마련해 두세요."
            )
            return [B.text(md), B.chips(["여러 장 미리 만들어야 해"]), tail], None
        if val == "wet_center":
            md = (
                # 2026-12-11 GPT 검토: 손님은 '처음부터 눅눅하고 가운데가 축축해'라고 했는데 '겉은 바삭한데'를 전제로 답했다
                "가운데가 축축하면 가운데에 반죽이나 재료가 **두껍게 몰렸을** 수 있어요. 다음 장은 더 작고 "
                "얇게 펴 보세요."
            )
            return ask_blocks("center_cause", md), pending("center_cause", dish)
    if qid == "surface":
        if val == "pale":
            md = ("색이 연하면 아직 겉을 더 익혀도 괜찮아요. **중불**에서 앞뒤를 1~2분씩 더 구워 색을 내면서 가운데 수분을 날려 "
                  "주세요. 꺼낸 뒤에는 포개지 말고 철망이나 키친타월 위에 두세요.")
        else:
            md = ("겉이 이미 노릇하면 센 불로 오래 다시 굽지 말고, **중약불**에서 뚜껑 없이 짧게 데워 수분만 날려 주세요. "
                  "가운데가 두꺼우면 **먹기 좋게 잘라** 단면을 팬에 잠깐 대 주면 속까지 덜 축축해져요.")
        return [B.text(md), tail], None
    if qid == "sizzle":
        if val == "quiet":
            md = (
                "팬이 덜 달궈졌을 가능성이 커요. 다음 장은 팬을 충분히 **예열**하고 기름을 두른 뒤, 반죽을 조금 떨어뜨려 "
                "**바로 지글거릴 때** 올려 보세요. 한 번에 너무 많이 올리면 팬 온도가 다시 떨어져요."
            )
        else:
            # 2026-12-12 GPT 검토: 소리 하나로 팬 온도가 충분했다고 단정하지 않는다
            # 2026-12-16 GPT 검토: 답을 들었으면 일반 요령을 되풀이하지 않고 그 답에 맞는 다음 질문으로
            q = QUESTIONS["center_state"]
            return [B.text(f"처음에는 소리가 났군요. **{q['ask']}**"), B.chips(q["chips"])], pending("center_state", dish)
        return [B.text(md), tail], None
    if qid == "center_state":
        md = {
            "thick": "두꺼우면 속이 늦게 익어요. 굽는 중이면 **가운데를 눌러 펴고**, 다음 장은 **더 작고 얇게** 펴 주세요.",
            "wet": "굽는 중이면 **뚜껑 없이** 조금 더 익혀 수분을 날려 주세요. 다음 장은 재료의 **물기를 닦고** 넣어 보세요.",
            "thick_wet": "굽는 중이면 **가운데를 눌러 펴고 뚜껑 없이** 더 익혀 주세요. 다음 장은 재료의 **물기를 닦고 얇게** 펴 보세요.",
        }.get(val or "", "그러면 **기름**을 볼게요. 팬을 살짝 기울여 기름이 전 아래까지 **고르게** 닿게 해 보세요.")
        return [B.text(md), tail], None
    if qid == "center_cause":
        if val == "much_filling":
            md = "해물이 한곳에 겹치면 그 부분에서 물이 나와 축축해지기 쉬워요. 해물을 **나누어** 펼치고 물기를 닦아 주세요."
        elif val == "thin_batter":
            md = (
                "반죽이 묽으면 가운데가 늦게 익어요. 비율을 짐작해 바꾸기보다, 쓰시는 **가루 포장의 조리법**에 적힌 물 양을 "
                "먼저 확인해 보세요. 그리고 더 얇게 펴 주세요."
            )
        else:
            md = "해물을 나누어 펼치고 물기를 닦은 뒤, 반죽을 더 얇게 펴 보세요. 가루 포장 조리법의 물 양도 확인해 보세요."
        return [B.text(md), tail], None
    if qid == "pan_sound":
        if val == "crisp_in_pan":
            return answer_pending(dict(pq, id="sogginess_stage"), "answer", "after_plating")
        return answer_pending(dict(pq, id="sogginess_stage"), "answer", "from_start")
    return ask_blocks(qid), pq


def state_only(text: str | None) -> bool:
    """상품 이름 없이 조리 상태만 말한 문장('처음 부터 눅눅해요') — 상품 검색으로 보내지 않는다."""
    t = text or ""
    return bool(_STATE_WORD.search(t)) and not _BUY_WORD.search(t) and len(t) <= 40
