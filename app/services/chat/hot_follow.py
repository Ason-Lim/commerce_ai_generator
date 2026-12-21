"""급상승 목록에 이어지는 말 — '더 알려 줄 있나요'·'두 번째 거 왜 떴어?'·'이 중에 간식은?' (2026-12-21).

사용자 화면: '지금 뜨는 식품'의 입력창에서 물으면 대화 화면으로 질문 글자만 넘어가, 보던 목록을 모르는 채
'찾으시는 식품 이름을 알려 주세요'라고 되물었다. 이제 화면이 보이던 식품 수를 함께 보내고(seen_hot),
서버가 같은 리포트에서 그 식품들을 읽어 이 대화가 방금 보여 준 목록으로 잇는다.

식품만 보여 준 목록(state['hot']['listed']) 바로 뒤에서만 받는다 — 상품 카드가 함께 나온 답 뒤의 '두 번째'는 상품이다.
식품 이름이 든 말('방어 추천해줘')은 받지 않는다. AI 호출·상품 검색 없음.
"""

from __future__ import annotations

import re

from app.services.chat import hot as hot_mod
from app.services.chat import scope_intent

_KO = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}
_ORD = re.compile(
    r"(?:(첫|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*번째|(\d{1,2})\s*번째"
    r"|(\d{1,2})\s*번(?=\s*(?:거|것|건|게|식품|은|는|이|을|왜|추천|상품|제품|레시피))|(맨\s*위|마지막|맨\s*(?:끝|아래)))"
    r"(?:\s*(?:에\s*)?(?:있는\s*)?(?:거|것|건|게|식품))?(?:은|는|이|가|을|를)?(?![가-힣])"
)
_WHY = re.compile(r"왜|이유|배경|계기|원인")
_HERE = re.compile(r"이\s*중|여기|그\s*중|목록|이것들|방금")
# 식품 이름이 없는 말인지 볼 때 지우는 말
_FILL = re.compile(
    r"왜|이유|배경|계기|원인|떴[가-힣]*|뜬|뜨[가-힣]*|올랐[가-힣]*|오른|갑자기|그건|그거|그게|이건|이거|이게|저건|저거"
    r"|자세히|자세하게|더|좀|조금|에\s*대해|대해서?|설명[가-힣]*|말해|" + scope_intent._CAN
)


def live(state: dict) -> bool:
    """식품만 보인 급상승 목록이 바로 앞에 있나 — 그 식품의 이유를 묻고 답한 차례는 건너뛴다."""
    if not ((state or {}).get("hot") or {}).get("listed"):
        return False
    for t in reversed(state.get("turns") or []):
        stage = str(t.get("stage") or "")
        if not stage.startswith(("twhy_", "cat_why_up")):
            return stage == "shopping_hot"
    return False


def read(text: str, state: dict) -> dict | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 40 or not live(state):
        return None
    listed = state["hot"]["listed"]
    if any(kw in t for kw in listed):
        return None
    if _ORD.search(t):
        said, ok = _name(t, listed)
        if not ok:
            return {"kind": "which", "why": bool(_WHY.search(t))}
        nth = [kw for kw in listed if said.startswith(kw)]
        if nth and _WHY.search(t) and _bare(said[len(nth[0]) :]):
            return {"kind": "why", "kw": nth[0]}  # '굴 왜 떴어?'처럼 짧은 이름도 다시 읽지 않고 그 식품으로
        return {"kind": "say", "text": said}
    if _HERE.search(t) and (cat := hot_mod.ask_category(t)):
        return {"kind": "category", "category": cat}
    if state["turns"][-1].get("stage") != "shopping_hot":
        return None  # '홍화씨오일 왜 떴어?' 뒤의 '더 알려줘'는 그 식품 이야기 (trend_why)
    if scope_intent.asks_more_hot(t, state):
        return {"kind": "more"}
    if (_WHY.search(t) or "자세" in t) and _bare(t):
        return {"kind": "which", "why": bool(_WHY.search(t))}
    return None


def _bare(text: str) -> bool:
    """식품 이름 없이 이유·자세히 같은 말만 남았나."""
    return not hot_mod._GENERIC.sub("", _FILL.sub(" ", text))


def _name(text: str, listed: list[str]) -> tuple[str, bool]:
    """차례 말을 그 식품 이름으로 바꾼다. 목록에 없는 차례면 (원문, False)."""
    ok = True

    def one(m: re.Match) -> str:
        nonlocal ok
        if m.group(4):
            i = 1 if "위" in m.group(4) else len(listed)
        else:
            i = _KO.get(m.group(1) or "") or int(m.group(2) or m.group(3))
        if not 1 <= i <= len(listed):
            ok = False
            return m.group(0)
        return listed[i - 1]

    out = _ORD.sub(one, text)
    return out, ok
