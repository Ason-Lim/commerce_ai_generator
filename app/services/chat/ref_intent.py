"""'두 번째 거 살래'·'3번 상품 링크 줘' — 직전에 보여 준 상품을 순서로 짚는 말 (2026-12-04 사용자 결정).

답은 상품명을 짚고 판매처 이동 카드만 보여 준다. '구매 완료'처럼 보이지 않게 — 우리는 판매처로 연결만 한다.
'이거'·'이 상품'처럼 순서가 없는 말은 대상이 불분명해 잡지 않는다.
"""

from __future__ import annotations

import re

_KO = {"첫": 1, "첫째": 1, "두": 2, "둘째": 2, "세": 3, "셋째": 3, "네": 4, "넷째": 4, "다섯": 5, "여섯": 6, "일곱": 7,
       "여덟": 8, "아홉": 9, "열": 10}
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_NTH = re.compile(r"^(?:(?P<ko>첫|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*번\s*째|(?P<ko2>첫째|둘째|셋째|넷째)|"
                  r"(?P<num>\d{1,2})\s*번(?:\s*째)?)\s*(?:거|것|꺼|상품|제품)?\s*(?:은|는|을|를|로|으로|이|가)?\s*"
                  r"(?P<tail>.*)$")
_BUY = re.compile(r"할게|살래|살게|사고\s*싶|살\s*거|구매|주문|살까|담을래|이걸로|그걸로|링크|어디서\s*사|판매처|사러")
_SHOW = re.compile(r"보여|볼래|보고\s*싶|자세히|상세|뭐야|뭐였|다시")
_END = re.compile(r"^(?:요|해|할래|할게|해요|줘|주세요|[?.!~\s])*$")


def parse(text: str) -> dict | None:
    """{'n': 2, 'buy': True} 또는 None. 짧은 지칭 문장만 (상품 검색 문장은 잡지 않는다)."""
    t = " ".join((text or "").split())
    if not t or len(t) > 25:
        return None
    m = _NTH.match(t)
    if not m:
        return None
    n = _KO.get(m["ko"] or "") or _KO.get(m["ko2"] or "") or (int(m["num"]) if m["num"] else 0)
    tail = m["tail"] or ""
    if not 1 <= n <= 20:
        return None
    buy = bool(_BUY.search(tail))
    rest = _END.sub("", _SHOW.sub("", _BUY.sub("", tail)))
    if rest.strip():
        return None
    if not tail.strip() and not re.search(r"번\s*째|째|거|것|상품|제품", t):
        return None                     # '3번' 만 — 지칭인지 불분명
    return {"n": n, "buy": buy}


def circled(n: int) -> str:
    return _CIRCLED[n - 1] if 1 <= n <= len(_CIRCLED) else f"{n}번"


# ── 2026-12-04 ③단계: 보여 준 상품에 대한 짧은 질문 — '왜 이 상품 골랐어?' · '이 가격에 배송비 포함이야?' ─────────────
_ORD_ANY = re.compile(r"(?:(?P<ko>첫|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*번\s*째|(?P<ko2>첫째|둘째|셋째|넷째)|"
                      r"(?P<num>\d{1,2})\s*번(?:\s*째)?|(?P<c>[①-⑳]))")
_WHY = re.compile(r"왜\s*(?:이|그|저|이런|그런)?\s*(?:상품|제품|거|걸|것|애|놈)?\s*(?:을|를)?\s*(?:골랐|고른|추천|뽑|선택|1등|첫\s*번째)"
                  r"|(?:추천|고른|선택한)\s*이유|이유가\s*(?:뭐|뭔)")
# 2026-12-08 GPT 검토: '추천해 주신 단감 당도는 어떤가요?' 를 가격 목록 다시 보기로 처리했다 — 보여 준 상품의 당도 표기로 답한다
_SWEET = re.compile(r"당도|brix|브릭스|얼마나\s*달|단맛|달(?:아|까|나|은가|죠|지)\s*(?:요)?\s*\?", re.I)
# 2026-12-08 사용자(단감): '맛있는 감은 위의 추천 중 어느 것인가요?' 를 새 검색('맛있 감은 위의')으로 처리했다.
#   맛을 견주는 말 + (어느 것·뭐가·제일·이 중…) 일 때만 — '맛있는 단감 중 제일 싼 거'·'맛있는 단감 찾아줘'·
#   '어떤 단감이 맛있어?'(품종 일반 질문일 수 있음)는 잡지 않는다.
_TASTE = re.compile(r"(?:(?:어느|어떤)\s*(?:게|것이|거|것|걸|상품이|제품이)|뭐가|무엇이).{0,12}맛(?:있|좋|나|난)"
                    r"|맛(?:있|좋|나|난)\S*\s*(?:\S+\s*){0,4}?(?:(?:어느|어떤)\s*(?:것|거|게|걸|상품|제품)|뭐가|무엇이)"
                    r"|(?:제일|가장|더)\s*맛(?:있|좋|나|난)"
                    r"|(?:위의?|위에|이\s*중|그\s*중|이\s*가운데|추천\s*(?:한|해\s*준|하신|해\s*주신)).{0,15}맛(?:있|좋|나|난)")
_SHIP = re.compile(r"배송비\s*(?:포함|있|없|얼마|붙|나와|드|별도|무료|따로|도\s*내)|무료\s*배송\s*(?:이야|인가|맞|이에요|돼)|배송비는")


def card_question(text: str) -> dict | None:
    """{'kind': 'why'|'shipping'|'sweet'|'taste', 'n': 2|None} 또는 None — 40자 안의 짧은 질문만 (새 검색 문장은 잡지 않는다)."""
    t = " ".join((text or "").split())
    if not t or len(t) > 40 or re.search(r"추천\s*해\s*(?:줘|주세요)", t):
        return None
    kind = ("why" if _WHY.search(t) else "shipping" if _SHIP.search(t) else "sweet" if _SWEET.search(t)
            else "taste" if _TASTE.search(t) else None)
    if not kind:
        return None
    m = _ORD_ANY.search(t)
    n = None
    if m:
        n = (_KO.get(m["ko"] or "") or _KO.get(m["ko2"] or "") or (int(m["num"]) if m["num"] else 0)
             or (_CIRCLED.index(m["c"]) + 1 if m["c"] else 0)) or None
    return {"kind": kind, "n": n}
