"""검색을 기본값으로 쓰지 않기 (2026-12-15 사용자 PDF '해물파전 2인분 준비' · GPT 검토).

준비 중인 요리·방금 보여 준 상품 목록이 있을 때, 상품을 찾아 달라는 말이 아닌데 문장이 검색어로 넘어가던 말을 먼저 가른다:
  - 화면 조작 설명('상품 카드의 [이 상품으로 선택] 클릭')      → 버튼은 화면에서 눌러야 한다고 알림 (검색 없음)
  - 인분 바꾸기('4인분으로 바꿔 줘'·'다시 2인분으로 할게')        → 준비 기록의 인분 (기준 레시피가 없으면 계산만 보류)
  - 가리키는 말만 있는 빼기('그건 빼 줘')                         → 무엇을 뺄지 묻기 (필터로 등록하지 않음)
  - 빼지 말고 양만 미확인('쪽파는 빼지 말고, 양만 미확인으로 둬') → 포함 유지 + 양 미확인
  - 지금 후보끼리 단가 비교·'용량 모르는 상품이 제일 싼 거야?'   → 방금 보여 준 후보 안에서 (새로 찾지 않음)
  - 선택 취소('방금 고른 … 선택 취소해 줘')                       → 고른 상품 기록이 없으면 그렇다고
  - 추천 상품 바꾸기('다른 상품으로 바꿀래')                      → 구매 후 교환 안내가 아니라 다른 후보·조건
  - 대신 쓰기('반쎄오 믹스를 같은 양으로 넣으면 돼?')             → 지금 요리 재료를 바꾸는 질문 (요리 이름을 만들지 않음)
판정만 한다. 답 만들기는 ChatService 가 한다.
"""

from __future__ import annotations

import re

UI = re.compile(r"\[[^\]]{1,20}\]\s*(?:버튼\s*)?(?:을|를)?\s*(?:클릭|누름|누르기|탭|눌러)|"
                r"버튼\s*(?:을|를)?\s*(?:빠르게\s*)?(?:두\s*번\s*)?(?:클릭|누름)|(?:버튼|카드).{0,12}클릭\s*$")
SERVINGS = re.compile(r"^\s*(?:그럼\s*|그러면\s*)?(?:다시\s*)?(\d{1,2})\s*인분\s*(?:으로|로)?\s*"
                      r"(?:바꿔|바꿀|바꾸|할게|할래|해\s*줘|해줘|해\s*주세요|변경|늘려|줄여|만들|준비)")
REF_EXCLUDE = re.compile(r"^\s*(?:그건|그거|그것|그것도|이건|이거|저건|저거)\s*(?:은|는|도)?\s*(?:빼|제외|없애)")
KEEP_UNKNOWN = re.compile(r"^\s*([가-힣]{1,8}?)\s*(?:은|는)\s*빼지\s*말고\s*,?\s*(?:양\s*(?:만|은)?\s*(?:미확인|모름|몰라)|그대로)")
COMPARE_SEEN = re.compile(r"(?:100\s*g\s*당|단가|단위\s*가격|용량).{0,20}(?:비교|견줘|견주|따져)|"
                          r"(?:비교|견줘).{0,10}(?:100\s*g\s*당|단가)")
UNKNOWN_CHEAP = re.compile(r"용량.{0,10}(?:모르|미확인|없는).{0,15}(?:싼|저렴|최저|싸)")
SELECT_CANCEL = re.compile(r"(?:고른|선택한|담은).{0,15}(?:선택\s*)?(?:취소|해제)|선택\s*(?:을\s*)?(?:취소|해제)")
SWAP = re.compile(r"^\s*다른\s*(?:상품|거|걸|제품|것)\s*(?:으로|로)?\s*(?:바꿀|바꿔|볼래|보여|할래)")
_BOUGHT = re.compile(r"샀|구매했|주문했|받았|배송|환불|반품|교환")
SUBSTITUTE = re.compile(r"^\s*([가-힣A-Za-z ]{1,15}?)\s*(?:를|을)?\s*(?:같은\s*양\s*(?:으로|만큼)?|대신(?:에)?|대체로?)\s*"
                        r".{0,12}(?:넣|써|쓰|되|괜찮|가능)")


# 'A나 B 믹스도 보여 줘' — 두 상품을 한 검색어로 찾으면 앞 낱말('반쎄오나')만 남았다. 첫째를 찾고 둘째는 버튼으로
MULTI = re.compile(r"^\s*([가-힣A-Za-z]{2,10}?)(?:이나|나|이랑|랑|하고|또는|혹은)\s+([가-힣A-Za-z]{2,10})(?:\s+([가-힣A-Za-z]{1,6}))?"
                   r"\s*(?:도|를|을|이랑|랑)?\s*(?:보여|찾아|추천|알려)")


def split_two(text: str) -> tuple[str, str] | None:
    """('반쎄오 믹스', '오코노미야키 믹스') — 뒤 낱말(믹스)이 둘에 함께 걸린다. 아니면 None."""
    m = MULTI.search(" ".join((text or "").split()))
    if not m:
        return None
    a, b, head = m.group(1), m.group(2), m.group(3)
    head = re.sub(r"(?:도|를|을|랑|이랑)$", "", head or "") or None
    return (f"{a} {head}", f"{b} {head}") if head else (a, b)


# 2026-12-15 GPT 검토(관찰 정정 → 요리 전환 → 복귀 → 두 번째 장): 조리 상담 기록을 묻는 말
PIECE_SUMMARY = re.compile(r"장.{0,20}(?:정리|요약|보여|나눠|알려)|말한\s*상태.{0,10}(?:정리|요약|보여)")
WHERE_NOW = re.compile(r"(?:지금|현재)\s*(?:어떤|무슨)\s*요리|몇\s*번째\s*장\s*(?:이야기|얘기)")
RESUME = re.compile(r"([가-힣]{2,12}?)\s*(?:조리\s*)?(?:상담|이야기|얘기)?\s*(?:으로|로)\s*돌아")
# 2026-12-16 사용자 PDF: 조리 상담 중 '다음 장은 어떻게 해?'가 '다음'이라는 상품 찾기로 갔다
NEXT_PIECE = re.compile(r"다음\s*(?:장|번|판)\s*(?:은|는|에는|엔|부터)?\s*(?:어떻게|뭘|어케|어떡|뭐)")
KEEP_RECORD = re.compile(r"[.,]?\s*([가-힣]{2,12})\s*기록(?:은|도)?\s*(?:그대로\s*)?(?:남겨|놔|둬|두고|유지)[^.]*\.?\s*$")


def split_keep_record(text: str) -> tuple[str, str | None]:
    """'이제 마른오징어무국 2인분 준비할래. 해물파전 기록은 남겨 둬.' → (앞 문장, '해물파전'). 요청 문장만 길을 고르게."""
    m = KEEP_RECORD.search(text or "")
    if not m or not text[: m.start()].strip():
        return text, None
    return text[: m.start()].strip(), m.group(1)


def classify(text: str, state: dict) -> tuple[str, dict] | None:
    """(종류, 값) 또는 None — 이 말은 검색보다 먼저 받아야 하는가."""
    t = " ".join((text or "").split())
    if not t:
        return None
    if UI.search(t):
        return "ui", {}
    tip = state.get("cook_tip") or {}
    if tip.get("dish"):
        if WHERE_NOW.search(t):
            return "cook_where", {}
        if NEXT_PIECE.search(t):
            return "cook_next", {}
        if (m := RESUME.search(t)) and tip["dish"] in m.group(1):
            return "cook_resume", {}
        if PIECE_SUMMARY.search(t) and ("장" in t or "상태" in t):
            from app.services.chat.service import _piece_no

            return "cook_pieces", {"n": _piece_no(t) if not re.search(r"과|와|나눠|모두|전부", t) else None}
    from app.services.chat import dish_ctx, kitchen_gate

    dctx = dish_ctx.current(state)
    seen = (state.get("seen") or [])[-1:] if state.get("mode") == "shopping" else []
    cards = (seen[0].get("cards") or []) if seen else []
    if dctx and not kitchen_gate.recipe_open(state):
        if m := SERVINGS.search(t):
            return "servings", {"n": int(m.group(1))}
        if REF_EXCLUDE.search(t) and len(t) <= 15:
            return "ref_exclude", {}
        if m := KEEP_UNKNOWN.search(t):
            return "keep_unknown", {"name": m.group(1)}
        if (m := SUBSTITUTE.search(t)) and len(t) <= 40:
            return "substitute", {"item": m.group(1).strip()}
    if cards:
        if UNKNOWN_CHEAP.search(t):
            return "unknown_cheap", {"cards": cards, "query": seen[0].get("query")}
        if COMPARE_SEEN.search(t):
            return "compare_seen", {"cards": cards, "query": seen[0].get("query")}
        if SWAP.search(t) and not _BOUGHT.search(t):
            return "swap", {"query": seen[0].get("query")}
    if SELECT_CANCEL.search(t):
        # 준비 목록에 고른 상품이 있으면 그 취소 경로(_plan_cancel_target)가 받는다 — 여기서는 고른 기록이 없을 때만
        from app.services.chat.service import _plan_cancel_target

        if not _plan_cancel_target(t, state):
            return "select_cancel", {}
    from app.services.chat.service import feel_words

    if not (m := re.match(r"\s*(\S+)\s", t)) or not feel_words(m[0]):  # '달콤하고 바삭한 과자' 는 한 가지다
        two = split_two(t)
    else:
        two = None
    if two:
        return "two_items", {"items": list(two)}
    return None
