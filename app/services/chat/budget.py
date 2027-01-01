"""예산 — 클릭 대신 고객의 말에서 읽는다 (2026-11-01).

    parse_budget("3만원 이하")   → {"max": 30000, "min": None, "soft": False, "label": "3만원 이하"}
    parse_budget("5만원 정도")   → {"max": 55000, "min": None, "soft": True,  "label": "5만원 정도"}
    parse_budget("10만원대")     → {"min": 100000, "max": 199999, ...}
    parse_budget("2~3만원")      → {"min": 20000, "max": 30000, ...}
    parse_budget("예산 상관없어") → {"none": True, "label": "예산 상관없음"}

금액에는 반드시 '원'·'만'·'천' 중 하나가 붙어야 한다 ('800g', '3인분'은 예산이 아님).
"""
from __future__ import annotations

import re

_NUM = r"(\d[\d,]*(?:\.\d+)?)"
_UNIT = r"\s*(만|천)?\s*원?"
_RANGE = re.compile(_NUM + r"\s*(만|천)?\s*원?\s*(?:~|-|에서)\s*" + _NUM + r"\s*(만|천)?\s*원")
_RANGE_MAN = re.compile(_NUM + r"\s*(?:~|-)\s*" + _NUM + r"\s*(만|천)\s*원?")
_DAE = re.compile(_NUM + r"\s*(만|천)\s*원\s*대")
_ONE = re.compile(_NUM + r"\s*(?:(만|천)\s*원?|원)")
_HARD_MAX = re.compile(r"^\s*(컷|이하|이내|언더|안쪽|안으로|안에서|안|까지|미만|밑|아래|(?:은|는|을)?\s*넘지\s*(?:않|마|말)|(?:은|는|을)?\s*넘기기\s*(?:는\s*)?싫|(?:은|는|을)?\s*넘기지\s*(?:않|마|말)|넘으면\s*안)")
# 2026-12-30: '2만원 넘는 건 빼고'·'3만원 이상은 말고' — 그 금액까지만 보라는 말이다 (전에는 2만 원 이상으로 읽거나 못 읽었다)
_OVER_OUT = re.compile(r"^\s*(?:을|를|이|은)?\s*(?:넘는|넘어가는|초과(?:하는|한|되는)?|이상(?:인|짜리)?)\s*(?:거|것|건|게|상품|제품|애)?(?:들)?(?:은|는|을|를)?\s*(?:다\s*|전부\s*|모두\s*|좀\s*)?"
                       r"(?:빼|말고|제외|치워|걸러|지워|싫|부담|안\s*(?:돼|되|살|볼|보여)|필요\s*없)")
_DAE_MAX = re.compile(r"^\s*(?:이하|이내|까지|안쪽|안으로|아래|밑)")
_MIN = re.compile(r"^\s*(이상|넘는|넘게|부터)")
_SOFT = re.compile(r"^\s*(정도|쯤|내외|안팎|선|전후|언저리)")
_NONE = re.compile(r"예산\s*(은|는)?\s*(상관\s*없|없어|없음|무관)|상관\s*없|가격\s*(은|는)?\s*상관|아무\s*거나|무관해")


def _won(num: str, unit: str | None) -> int | None:
    try:
        v = float(num.replace(",", ""))
    except ValueError:
        return None
    v *= {"만": 10_000, "천": 1_000}.get(unit or "", 1)
    return int(round(v)) if 1_000 <= v <= 100_000_000 else None


def _man(v: int) -> str:
    if v >= 10_000:
        m = v / 10_000
        if v % 1_000 == 0 and v % 10_000:
            return f"{v // 10_000}만 {v % 10_000 // 1_000}천원"
        return f"{m:g}만원"
    return f"{v:,}원"


_MIX = re.compile(r"(?<![\d.,])(\d{1,4})\s*만\s*(?:(\d)\s*천|(\d)000)(?=\s*(?:원|~|-|이하|이내|까지|정도|쯤|미만|안|이상|아래|밑|언더|컷|$))")


_BARE_MAN = re.compile(r"(?<![\d.,가-힣])만\s?원")
_BARE_MAN_CHEON = re.compile(r"(?<![\d.,가-힣])만\s*([1-9])\s*천")


_KO_NUM = {"일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}
_KO_MAN = re.compile(r"(?<![가-힣])(일|이|삼|사|오|육|칠|팔|구)(십)?만(\s*원)")


_KO_MAN_CHEON = re.compile(r"(?<![가-힣\d])([일이삼사오육칠팔구]?)만\s*([일이삼사오육칠팔구])천"
                           r"(?=\s*(?:원|이하|이내|까지|정도|쯤|미만|안|아래|밑|언더|컷|으로|$))")


_KO_CHEON_BAEK = re.compile(r"(?<![가-힣\d])([일이삼사오육칠팔구]?)천\s*([일이삼사오육칠팔구])백(?=\s*원)")
# '10만 원짜리 묶음 말고 2만 5천 원 안쪽' — 싫다고 한 금액. 다른 금액이 함께 있을 때만 뺀다 (글자 자리 그대로)
_NOT_THIS = re.compile(
    _NUM + r"\s*(?:만|천)?\s*원\s*(?:짜리|대|정도|쯤)?(?:은|는|이|가|도)?\s*"
    r"(?:(?:묶음|세트|상품|제품|구성|박스|거|것|건|게)\S{0,2}\s*)?(?:말고|빼고|싫|부담|너무\s*비|비싸|아니(?:고|라))"
)


_CHEAPER = re.compile(r"싼|저렴|낮은|아래|밑|덜\s*비|부담\s*없")


def plain(text: str) -> str:
    """'1만 5천 원' → '1.5만  원' — 앞의 '1만'이나 뒤의 '5천 원'만 읽던 것 (2026-12-17 시험 PDF 1). 글자 자리(span)는 그대로."""

    def one(m: re.Match) -> str:
        d = m[2] or m[3]
        return (f"{m[1]}.{d}만" if d != "0" else f"{m[1]}만").ljust(len(m[0]))

    # 2026-12-19 시험 PDF 8: '이만 원까지'·'삼만 원 이하'의 한글 숫자를 읽지 못했다 — 원 바로 앞의 'N만'만 숫자로 (글자 자리 그대로)
    # 2026-12-21 시험 세트 9·10: '만 이천까지'·'1만 5천 아래'처럼 '원'이 없는 말도 — 뒤에 금액의 끝말이 있을 때만 (이천 쌀은 아님)
    # 2026-12-20 처음 보는 문장 평가: '만오천 원'·'이만 삼천 원' — 'N만 M천'을 'N.M만'으로 (글자 자리 그대로)
    text = _KO_MAN_CHEON.sub(
        lambda m: f"{_KO_NUM.get(m[1], 1) if m[1] else 1}.{_KO_NUM[m[2]]}만".ljust(len(m[0])), text or "")
    text = _KO_CHEON_BAEK.sub(
        lambda m: f"{_KO_NUM.get(m[1], 1) if m[1] else 1}.{_KO_NUM[m[2]]}천".ljust(len(m[0])), text)
    text = _KO_MAN.sub(lambda m: f"{_KO_NUM[m[1]] * (10 if m[2] else 1)}만".rjust(len(m[0]) - len(m[3])) + m[3], text or "")
    # 2026-12-21 저녁: '만 2천 원으로'가 2,000원이 됐다 — 앞 숫자 없는 '만 N천'은 1.N만 (글자 자리 그대로)
    text = _BARE_MAN_CHEON.sub(lambda m: f"1.{m[1]}만".ljust(len(m[0])), text or "")
    out = _MIX.sub(one, text or "")
    # 2026-12-18 시험 대화: '처음에는 만 원까지만'·'만 원 이하'의 앞 숫자 없는 '만 원'을 읽지 못해 예산을 다시 물었다
    return _BARE_MAN.sub(lambda m: "1만원" if " " in m[0] else "1만원"[: len(m[0]) + 1], out)


# 2026-12-22 처음 보는 문장 측정: '5만 원까지 올려볼까? 아니 방금 건 취소, 그냥 3만 원 이하로 유지'에 5만 원을 적었다 —
#   취소한 금액은 없던 것으로 읽는다 (글자 자리 그대로)
_UNDONE = re.compile(
    _NUM + r"\s*(?:만|천)?\s*원(?:(?!\d|주문).){0,24}?(?:취소|없던\s*(?:걸|일|것)|없었던\s*(?:걸|일|것)|무시해|잊어)[가-힣]*"
)
# '한 끼에 7천 원쯤. 이번 주문 전체는 2만 원 넘지 않게' — 끼니마다의 금액은 주문 예산이 아니다 (다른 금액이 함께 있을 때만)
_PER_MEAL = re.compile(
    r"(?:한\s*끼|끼니|끼|한\s*번|1회)(?:에|당|마다)?\s*" + _NUM + r"\s*(?:만|천)?\s*원\s*(?:정도|쯤|선|이하|안쪽|이내|까지)?"
)


def _own_amount(t: str) -> str:
    """취소한 금액과 끼니마다의 금액을 지운 글 (글자 자리 그대로)."""
    t = _UNDONE.sub(lambda m: " " * len(m[0]), t)
    if (m := _PER_MEAL.search(t)) and _ONE.search(rest := t[: m.start()] + " " * len(m[0]) + t[m.end() :]):
        return rest
    return t


def parse_budget(text: str) -> dict | None:
    t = _own_amount(plain(text))
    if (no := _NOT_THIS.search(t)) and _ONE.search(rest := t[: no.start()] + " " * len(no[0]) + t[no.end() :]):
        t = rest
    elif no:
        # 2026-12-21 저녁: '3만원짜리 말고 더 싼 거' — 싫다는 금액만 있으면 그 금액은 예산이 아니다 (전에는 '3만원 정도'로 저장)
        v = _won(no[1], re.match(r"\s*(만|천)?", t[no.end(1):])[1])
        if v and _CHEAPER.search(t[no.end():]):
            return {"min": None, "max": v - 1, "soft": False, "label": f"{_man(v)} 미만", "span": no.span()}
        return None
    if _NONE.search(t):
        return {"none": True, "min": None, "max": None, "soft": False, "label": "예산 상관없음", "span": None}
    m = _RANGE.search(t) or _RANGE_MAN.search(t)
    if m:
        if m.re is _RANGE_MAN:
            lo, hi = _won(m.group(1), m.group(3)), _won(m.group(2), m.group(3))
        else:
            lo, hi = _won(m.group(1), m.group(2) or m.group(4)), _won(m.group(3), m.group(4))
        if lo and hi and lo < hi:
            return {"min": lo, "max": hi, "soft": False, "label": f"{_man(lo)}~{_man(hi)}", "span": m.span()}
    m = _DAE.search(t)
    if m:
        lo = _won(m.group(1), m.group(2))
        if lo:
            digits = len(str(int(float(m.group(1).replace(",", "")))))
            step = 10 ** (digits - 1) * {"만": 10_000, "천": 1_000}[m.group(2)]
            if "." in m.group(1):  # '1만 5천원대' → 15,000~15,999
                step = 1_000
            if q := _DAE_MAX.match(t[m.end():]):      # '2만 원대 이하' — 아래로는 막지 않는다
                return {"min": None, "max": lo + step - 1, "soft": False, "label": f"{_man(lo)}대 이하",
                        "span": (m.start(), m.end() + q.end())}
            return {"min": lo, "max": lo + step - 1, "soft": False, "label": f"{_man(lo)}대", "span": m.span()}
    m = _ONE.search(t)
    if not m:
        return None
    v = _won(m.group(1), m.group(2))
    if not v:
        return None
    rest = t[m.end():]
    q = _OVER_OUT.match(rest) or _HARD_MAX.match(rest)
    if q:
        return {"min": None, "max": v, "soft": False, "label": f"{_man(v)} 이하", "span": (m.start(), m.end() + q.end())}
    q = _MIN.match(rest)
    if q:
        return {"min": v, "max": None, "soft": False, "label": f"{_man(v)} 이상", "span": (m.start(), m.end() + q.end())}
    q = _SOFT.match(rest)
    end = m.end() + (q.end() if q else 0)
    # '5만원' / '5만원 정도' — 조금 넘는 것(10%)까지 함께 본다
    return {"min": None, "max": int(v * 1.1), "soft": True, "label": f"{_man(v)} 정도", "span": (m.start(), end)}


_FILLER = re.compile(r"(?:해\s*줘|해\s*주세요|해\s*주실래요|부탁(?:해|드려)?(?:요)?|골라\s*줘|보여\s*줘|찾아\s*줘|다시|맞춰서?|안에서|안으로|대로)|예산|은|는|이|가|으로|로|요|이요|에요|예요|입니다|이에요|생각|해요|하고\s*있어|있어|정도|쯤|까지|만|원|[\s.,!~?]")


def is_budget_answer(text: str) -> bool:
    """'3만원 이하요', '예산은 5만원 정도' — 예산만 말한 짧은 답 (새 상품 검색이 아님)."""
    b = parse_budget(text)
    if not b:
        return False
    if b.get("none"):
        # 2026-12-09: '등급 상관없어'·'품종은 아무거나'는 예산이 아니라 다른 조건을 푸는 말
        return len(text.strip()) <= 20 and not re.search(r"등급|품종|브랜드|원산지|산지|종류|맛|크기|용량|엑스트라", text)
    s, e = b["span"]
    rest = _FILLER.sub("", text[:s] + text[e:])
    return len(rest) <= 1


def strip_budget(text: str) -> str:
    """검색어에서 예산 표현을 뺀다 ('5만원 이하 한우 등심' → '한우 등심')."""
    b = parse_budget(text)
    if not b or not b.get("span"):
        return text
    s, e = b["span"]
    out = (text[:s] + " " + text[e:])
    out = re.sub(r"(예산\s*(은|는)?\s*)", " ", out)
    out = re.sub(r"^\s*(으로|로|에|의|짜리|선에서|에서)\s+", "", out.strip())
    return re.sub(r"\s+", " ", out).strip() or text


def fits(price_basis: int, budget: dict | None) -> bool:
    if not budget or budget.get("none"):
        return True
    if budget.get("max") is not None and price_basis > budget["max"]:
        return False
    if budget.get("min") is not None and price_basis < budget["min"]:
        return False
    return True
