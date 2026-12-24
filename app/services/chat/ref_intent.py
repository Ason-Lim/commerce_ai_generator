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
    t = re.sub(r"^([①-⑳])\s*(?:번\s*(?:째)?)?", lambda c: f"{_CIRCLED.index(c[1]) + 1}번", t)     # '①번 살래' (2026-12-22)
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
                  # 2026-12-08 예시 점검: '왜 두 번째를 골랐어?' — 순서 말이 사이에 있어도
                  r"|왜\s*(?:(?:첫|두|세|네|다섯)\s*번\s*째|\d{1,2}\s*번(?:\s*째)?|[①-⑳])\s*(?:상품|거|것)?\s*(?:을|를|은|는)?\s*"
                  r"(?:골랐|고른|추천|뽑|선택)"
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
# 2026-12-08 예시 점검: '첫 번째는 몇 kg야?' — 보여 준 카드의 중량 표기로
_WEIGHT = re.compile(r"몇\s*(?:kg|키로|킬로|그램|g|과)|중량(?:은|이)?|무게(?:는|가)?|용량(?:은|이)?\s*(?:얼마|몇|어떻게)|몇\s*개\s*(?:들이|짜리|들어)",
                     re.I)
_SHIP = re.compile(r"배송비\s*(?:포함|있|없|얼마|붙|나와|드|별도|무료|따로|도\s*내)|무료\s*배송\s*(?:이야|인가|맞|이에요|돼)|배송비는")


def card_question(text: str) -> dict | None:
    """{'kind': 'why'|'shipping'|'sweet'|'taste', 'n': 2|None} 또는 None — 40자 안의 짧은 질문만 (새 검색 문장은 잡지 않는다)."""
    t = " ".join((text or "").split())
    if not t or len(t) > 40 or re.search(r"추천\s*해\s*(?:줘|주세요)", t):
        return None
    # 2026-12-08: '당도 높은 걸로'·'더 단 걸로 찾아줘' 는 보여 준 카드 질문이 아니라 조건을 바꿔 다시 찾는 말
    if re.search(r"찾아|(?:높은|센|강한|단|달달한|달콤한)\s*(?:걸로|거로|것으로|상품으로)", t):
        return None
    kind = ("why" if _WHY.search(t) else "shipping" if _SHIP.search(t) else "sweet" if _SWEET.search(t)
            else "taste" if _TASTE.search(t) else None)
    if kind is None and _WEIGHT.search(t) and _ORD_ANY.search(t):     # 중량은 번호를 짚었을 때만 ('몇 kg 사야 해?'는 아님)
        kind = "weight"
    if not kind:
        return None
    return {"kind": kind, "n": number(t)}


def number(text: str) -> int | None:
    """문장이 짚은 번호 — '3번은 왜 비싸요?' → 3."""
    m = _ORD_ANY.search(text or "")
    if not m:
        return None
    return (_KO.get(m["ko"] or "") or _KO.get(m["ko2"] or "") or (int(m["num"]) if m["num"] else 0)
            or (_CIRCLED.index(m["c"]) + 1 if m["c"] else 0)) or None


# ── 2026-12-08 GPT 검토(단감): '아까 17브릭스짜리 보여줘' 가 '17브릭스짜리' 새 검색으로 갔다 ─────────────────────────
#   앞서 보여 준 상품을 상품명 표기로 짚는 말 — 보여 준 카드에서 찾아 다시 보여 준다 (새 검색 없음).
_RECALL = re.compile(r"^(?:아까|앞에서|앞서|위에서?|방금|좀\s*전에?)\s*(?:본|보여\s*준|추천한|나온)?\s*(?P<x>.+?)\s*"
                     r"(?:짜리|인\s*거|인\s*것|인\s*상품|적힌\s*거|이라고\s*적힌\s*거|라는\s*거|상품|거|것|걸)?\s*"
                     r"(?:다시\s*)?(?:보여\s*(?:줘|주세요|줄래|줄\s*수\s*있어\??)|뭐였(?:지|어|죠)?|어디\s*있어)\s*[?.!~]*$")


def _norm(t: str) -> str:
    t = re.sub(r"\s+", "", (t or "").lower())
    return re.sub(r"브릭스|bx(?![a-z])", "brix", t)


def recall(text: str) -> str | None:
    """'아까 17브릭스짜리 보여줘' → '17브릭스'. '아까 그거 보여줘' → '' (무엇인지 되묻기). 짚는 말이 없거나 너무 길면 None."""
    t = " ".join((text or "").split())
    m = _RECALL.match(t) if t and len(t) <= 30 else None
    if not m:
        return None
    x = re.sub(r"(?:짜리|인|이라는|라는)$", "", m["x"].strip()).strip()
    if re.fullmatch(r"(?:그|이|저)(?:거|것|걸|상품)?|그\s*중|그때", x):     # '아까 그거 보여줘' — 무엇인지 모름 → 되묻기
        return ""
    return x if 1 <= len(_norm(x)) <= 15 else None


def recall_matches(term: str, cards: list[dict]) -> list[int]:
    """상품명에 그 표기가 있는 카드 번호(0부터). '17brix' 는 '최고17brix'·'17 Brix' 와 맞고 '170g'·'117brix' 와는 안 맞는다."""
    key = _norm(term)
    if not key:
        return []
    pat = re.compile(("(?<!\\d)" if key[0].isdigit() else "") + re.escape(key))
    return [i for i, c in enumerate(cards) if pat.search(_norm(c.get("title") or ""))]


# ── 2026-12-08 GPT 검토(단감): '그래도 상품 하나 추천해 주세요' 가 '그래' 검색(그래놀라)으로 갔다 ───────────────────────
#   보여 준 상품 중 하나를 골라 달라는 말 — 문장에 짚는 말·이음말만 있고 새 품목이 없을 때만.
_ONE = re.compile(r"하나(?:만)?|한\s*개(?:만)?|한\s*가지(?:만)?|딱\s*하나|1개(?:만)?")
_ONE_ASK = re.compile(r"추천|골라|고르|찍어|정해|뭐\s*살|살\s*만한|사야")
_ONE_FILLER = re.compile(r"그래도|그럼|그러면|그냥|그래서|그중에?서?|이\s*중에?서?|위에서|여기서|앞에서|보여\s*준|추천한|상품|제품|"
                         r"것|거|걸|딱|좀|만|중에|중|에서|하나|한\s*개|한\s*가지|1개|추천|골라|고르|찍어|정해|"
                         r"해\s*주세요|해\s*줘|해\s*줄래|주세요|줘|줄래요?|해요|할래|요|뭐\s*살까|뭐\s*사야|살\s*만한|사야\s*해|[?.!~,\s]")


def pick_one(text: str) -> bool:
    t = " ".join((text or "").split())
    if not t or len(t) > 30 or not _ONE.search(t) or not _ONE_ASK.search(t):
        return False
    return not _ONE_FILLER.sub("", t).strip()
