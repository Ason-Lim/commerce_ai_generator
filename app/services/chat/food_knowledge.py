"""식품 지식 저장·재사용 + 교차 확인 (2026-11-11).

식품 상담(제철·품종·보관·손질·먹는 법…)의 AI 답을 '식품 + 질문 종류'로 저장해 다시 쓴다.
"딸기 제철 언제야" 와 "딸기 언제 맛있어?" 는 같은 열쇠(딸기 | 제철)라서 두 번째부터는 AI 를 부르지 않는다.
새로 만든 답은 다른 모델(Claude)이 한 줄씩 검토해(교차 확인) 검토 결과와 함께 저장한다.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from app.services.ai import cache as ai_cache
from app.services.chat import food_tips
from app.services.reference import variety_crops

TASK = "food_knowledge"
# 검토 기준이 바뀌면 올린다 — 예전 기준으로 검토해 저장한 답은 다음에 꺼낼 때 새 기준으로 다시 검토한다
REVIEW_VERSION = 3        # 2026-11-11 v2: '다르게 알고 있으면 의견' · v3: 예시 문장을 검토 대상과 무관하게 (예시를 베끼지 않게)
DAYS = 180                # 제철·품종·손질 같은 일반 지식은 자주 바뀌지 않는다

TOPIC_RES = {
    "보관": r"보관|냉장|며칠|얼마나\s*(?:두|둬|가)|유통\s*기한|소비\s*기한|상했",
    "숙성": r"숙성|후숙|익히(?:려면|는|기)",
    "손질": r"손질",
    "세척": r"세척|씻(?:어|는|기)",
    "해동": r"해동|냉동",
    "고르기": r"고르(?:는|려면|기)|" + food_tips.PICK,  # 2026-11-25 '골라야'·'뭘 보고'도
    "비린내": r"비린내|잡내",
    "먹는 법": r"먹는\s*(?:법|방법)|맛있게\s*먹|어떻게\s*먹",
}


# 2026-11-11 (검토 반영): 안전과 관련된 질문 — 검토를 마치지 못했거나 두 AI 판단이 다르면 확정적인 답을 보류한다
SAFETY_RE = re.compile(r"해동|생식|날\s*(?:로|것)|회로|익혀\s*(?:야|먹)|덜\s*익|알레르기|알러지|아기|영유아|유아|이유식|임산부|임신|"
                       r"수유|상했|상한|상하|쉬었|변질|유통\s*기한|소비\s*기한|식중독|곰팡이|먹어도\s*(?:돼|되|괜찮)")


def is_safety(text: str) -> bool:
    return bool(SAFETY_RE.search(text or ""))


def topics(text: str) -> list[str]:
    t = text or ""
    found = [name for name, rx in TOPIC_RES.items() if re.search(rx, t)]
    if way := food_tips.cook_way(t):      # '구워 먹는 법'과 '쪄 먹는 법'은 답이 다르다 — 따로 저장한다
        found = [x for x in found if x != "먹는 법"] + [way]
    if food_tips.asks_season(t):
        found.append("제철")
    if food_tips.asks_varieties(t):
        found.append("품종")
    if food_tips.wants_companions(t):
        found.append("곁들임")
    if food_tips.asks_about(t):
        found.append("소개")
    return sorted(set(found)) or ["일반"]


def norm_food(food: str) -> str:
    return re.sub(r"\s+", "", food or "")


def key_of(food: str, text: str) -> tuple[str, str]:
    tp = topics(text)
    return f"{norm_food(food)}|{'+'.join(tp)}", f"{food} | {' · '.join(tp)}"


COOK_PARTS = (("prep", "손질"), ("heat", "불 세기"), ("done", "다 익은 모습"))


def lines_of(got: dict) -> list[tuple[str, int, str]]:
    """검토할 줄: (종류, 번호, 문장)."""
    out: list[tuple[str, int, str]] = []
    if got.get("season"):
        out.append(("season", 0, f"제철: {got['season']}"))
    for i, v in enumerate(got.get("varieties") or []):
        out.append(("variety", i, f"품종 {v['name']}: {v['note']}"))
    cook = got.get("cook") or {}
    for i, (k, name) in enumerate(COOK_PARTS):
        if cook.get(k):
            out.append(("cook", i, f"{name}: {cook[k]}"))
    for i, t in enumerate(cook.get("steps") or []):
        out.append(("step", i, f"순서 {i + 1}: {t}"))
    for i, t in enumerate(got.get("tips") or []):
        out.append(("tip", i, t))
    return out


def _review(food: str, text: str, got: dict, review: Callable | None) -> dict | None:
    if review is None:
        return None
    lines = lines_of(got)
    if not lines:
        return None
    # 2026-12-24: 검토는 Claude 가 하므로 손님 문장은 보내지 않는다 — 식품 이름과 질문 종류(보관·제철…)만.
    #   이름을 못 읽어 문장이 그대로 온 듯 길면 이름도 뺀다
    label = food if len(food or "") <= 20 else "이름을 읽지 못함"
    verdicts = review(f"식품: {label} · 질문 종류: {' · '.join(topics(text))}", [t for _k, _i, t in lines])
    if not verdicts:
        return None
    return {"by": "claude", "v": REVIEW_VERSION, "flags": [{"kind": k, "i": i, "note": v["note"]}
                                      for (k, i, _t), v in zip(lines, verdicts) if not v["ok"]]}


def same_family(writer: str | None) -> bool:
    """작성한 AI 가 검토 AI(Claude)와 같은 회사면 True — 그때는 '다른 AI 가 검토'라고 하지 않는다."""
    return str(writer or "").startswith(("anthropic", "claude"))


def _from_report(food: str, text: str) -> dict | None:
    """2026-12-26: 저장한 전문가 리포트에 있는 익히는 법은 AI 를 부르지 않고 그대로 쓴다 — 익히는 법(+어울리는 재료)만 물었을 때."""
    from app.services.chat import mushroom_talk

    way = food_tips.cook_way(text)
    if way is None or set(topics(text)) - {way, "곁들임"} or (got := mushroom_talk.cook_tips(food, text)) is None:
        return None
    return {"got": got, "food": food, "review": None, "saved_at": None, "from_cache": True, "safety": False, "cross_on": False}


def answer(text: str, food: str, generate: Callable | None, review: Callable | None = None) -> dict:
    """{'got': 검증된 답, 'food': 식품 이름, 'review': {'by','flags'}|None, 'saved_at': str|None, 'from_cache': bool}"""
    if (own := _from_report(food, text)) is not None:
        return own
    key, label = key_of(food, text)
    hit = ai_cache.get(TASK, key)
    if hit is not None:
        got = dict(hit["value"])
        rev = hit["review"]
        stale = rev is None or rev.get("v") != REVIEW_VERSION
        if stale and review is not None and not same_family(hit.get("model")):                # 검토 없이 저장됐거나 예전 기준 검토 — 이번에 검토해 남긴다
            rev = _review(got.get("_food") or food, text, got, review)
            if rev is not None:
                ai_cache.set_review(TASK, key, rev)
        from app.services.ai import usage

        usage.record(TASK, hit.get("model"), cached=True)       # 저장본을 다시 써서 부르지 않은 호출
        name = got.pop("_food", None) or food
        got, _dropped = variety_crops.clean(name, got)          # 예전에 저장된 답에도 같은 규칙
        return {"got": got, "food": name, "review": rev,
                "saved_at": hit["created_at"], "from_cache": True, "safety": is_safety(text),
                "cross_on": review is not None}
    from app.services.nlu.llm_client import LAST_ROUTE

    LAST_ROUTE.set(None)
    raw = generate(text) if generate is not None else None
    writer = LAST_ROUTE.get() or "deepseek"
    got = food_tips.validated(raw, text)
    name = ((raw or {}).get("food") or "").strip() if isinstance(raw, dict) else ""
    if not (name and re.sub(r"\s+", "", name) in re.sub(r"\s+", "", text) and 2 <= len(name) <= 20):
        name = food                                     # 문장에 실제로 있는 식품 이름일 때만 바꾼다
    # 2026-11-11: 다른 작물의 품종(복숭아 답의 '설향')은 규칙으로 뺀다 — 검토·저장 전에
    got, _dropped = variety_crops.clean(name, got)
    rev = None
    safety = is_safety(text)
    if got["tips"] or got.get("cook") or got.get("season") or got.get("varieties"):
        # 2026-11-22 (검토 의견 1): OpenAI 가 실패해 Claude 가 대신 썼으면 Claude 검토는 '다른 AI 검토'가 아니다 —
        # 검토 없이 보여 주고(화면: '아직 다른 AI 의 검토 전이에요') 저장하지 않아 다음에 다시 만든다.
        rev = None if same_family(writer) else _review(name, text, got, review)
        # 저장 규칙 (2026-11-11 검토 반영): 검토를 켜 두었는데 실패했거나, 안전 질문인데 검토가 없으면 저장하지 않는다
        # → 다음에 다시 만들고 검토한다. 검토를 아예 끈 경우(키 없음)의 일반 질문만 미검토로 저장.
        if rev is not None or (review is None and not safety):
            ai_cache.put(TASK, key, dict(got, _food=name), days=DAYS, label=label, review=rev,
                         model=writer + (f" · 검토 {rev['by']}" if rev else ""))
    return {"got": got, "food": name, "review": rev, "saved_at": None, "from_cache": False, "safety": safety,
            "cross_on": review is not None}


def variety_mix(title: str, names: list[str]) -> dict | None:
    """2026-11-11: 상품명에 품종 이름이 2개 이상이면 '여러 품종 구성' — 예: '설향딸기 금실딸기 킹스베리딸기'.
    names 는 이 답에 나온 품종 + 확인된 사실의 품종. 나온 순서대로 detail 에 적는다."""
    flat = re.sub(r"\s+", "", title or "")
    # 2026-12-07 GPT 검토: '설향보다 맛있는 장희 딸기'의 설향은 견준 대상이지 함께 파는 품종이 아니다 —
    # '○○보다·○○대신·○○말고·○○같은' 꼴로 나온 이름은 판매 품종에서 뺀다
    compared = {n for n in names if n and re.search(re.escape(n) + r"(?:딸기)?(?:보다|대신|말고|같은|처럼|못지않)", flat)}
    found = sorted({n for n in names if n and n in flat and n not in compared}, key=flat.index)
    if len(found) < 2:
        return None
    # 2026-12-09 GPT 검토: 섞어 담은 것인지 옵션 나열인지 모른다 — '구성'이라 단정하지 않는다
    return {"label": "품종 여러 개 표기", "detail": " · ".join(found)}
