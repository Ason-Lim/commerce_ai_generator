"""'왜 이 상품인가' — 추천 사유를 계산으로만 만든다 (2026-11-01).

검색 결과를 순서대로 보여 주면 판매처 검색과 다를 게 없다.  후보 전체를 같은 기준으로 견준 뒤
역할이 다른 상품을 하나씩 고른다:

    value  가성비     100g당(또는 개당) 가격이 가장 낮은 상품 — 비교할 양이 없으면 '최저가'
    fast   빠른 배송  판매처가 '로켓배송'으로 표시한 상품 중 가장 저렴한 것
    ample  넉넉한 양  용량이 가장 큰 상품 (가성비 상품보다 30% 이상 많을 때만)
    gift   선물용     선물을 찾는 말이 있고, 상품명에 선물세트 등의 표기가 있을 때 (판매자 표기)
    alt    다른 선택  역할이 겹쳐 빈자리를 채우는 후보

사유(why)의 근거(basis)는 셋 중 하나다 — 화면은 이 구분을 그대로 보여 준다.
    calc  우리가 후보끼리 계산한 값 (상품명 표기 중량·판매가 기준)
    mall  판매처 API가 준 표시 (로켓배송·무료배송)
    you   고객이 말한 조건 (예산)

판매자 문구(고당도·1++·국내산 …)는 사유·순서에 쓰지 않고 seller_claims 로만 따로 내려 보낸다.
평점·후기·도착일은 쿠팡·네이버 검색 API가 주지 않는다 → 만들지 않고 판매처 확인 안내(check_at_mall).
"""
from __future__ import annotations

import hashlib
import re

from app.services.chat import cheese_talk as _cheese_talk
from app.services.chat import fillet as _fillet
from app.services.chat.budget import fits
from app.services.commerce import label_mark, use_fit

# app.admin.shared.markets.base.parse_units 와 같은 규칙 — 대화 서비스가 관리자 패키지(pydantic)를 불러오지 않도록 옮겨 둠
_FRUIT_TITLE = re.compile(r"딸기|토마토|방울토마토|샤인머스캣|포도|사과|배\b|복숭아|자두|키위|망고|체리|감귤|귤|한라봉|천혜향|레드향|단감|홍시")
_FRUIT_PIECES = re.compile(r"\(?\d+\s*(?:[~∼～\-]\s*\d+\s*)?구\)?")
_UNIT_RE = re.compile(r"(\d+)\s*(?:개입|개|입|팩|봉|구)\b")
# 2026-11-20: 대략의 낱개 수 — '3~7개 내외'·'10개 정도'는 상자에 든 개수의 범위일 뿐 개수가 아니다
# ('천수무 5kg 3~7개 내외'를 7개로 읽어 '개당 2,041원'을 냈고, 5kg 중량도 '개당·전체 불명'으로 버렸다).
_APPROX_COUNT_RE = re.compile(r"\d+\s*[~∼～\-]\s*\d+\s*(?:개입|개|입|과|구|수|미)|"
                              r"\d+\s*(?:개입|개|입|과|구|수|미)\s*(?:내외|안팎|정도|전후|이상|이내)")


def _without_approx(text: str) -> str:
    return _APPROX_COUNT_RE.sub(" ", text or "")
# 2026-11-11: '\b' 대신 '영문자가 뒤따르지 않음' — '4kg내외'·'10kg박스'처럼 한글이 바로 붙어도 읽는다
_WEIGHT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g)(?![A-Za-z])", re.IGNORECASE)
# 2026-12-24 실제 사이트: '크래커 1키로 … 당류0g'을 중량 미확인으로 두고, 더 비싼 상품을 '단가 최저'라고 했다 —
#   한글 단위는 kg·g 로 읽고, 당류 함량과 0g 은 파는 양이 아니라 뺀다
_KG_WORD = re.compile(r"(?<=\d)\s*(?:(?:킬로|키로)(?:그램|그람)?(?!\s*(?:칼로리|미터|와트|cal))|㎏)")
_G_WORD = re.compile(r"(?<=\d)\s*(?:그램|그람)")
_NOT_AMOUNT = re.compile(r"당류\s*(?:함량\s*)?\d+(?:\.\d+)?\s*g(?![A-Za-z])|(?<![\d.,])0(?:\.0+)?\s*(?:kg|g)(?![A-Za-z])", re.IGNORECASE)


def _plain_weight(text: str) -> str:
    return _NOT_AMOUNT.sub(" ", _G_WORD.sub("g", _KG_WORD.sub("kg", text)))


# 2026-11-12: 포장 단위 수량 — 쉼표 앞뒤('1kg, 2개' · '2개, 1kg') 또는 바로 뒤('100g 10팩').  낱알 수(입·구·과)는 제외
_PACK = r"(?:개|팩|봉지|봉|박스|상자|병|캔|통|EA|ea)(?![가-힣A-Za-z\d])"
_PAREN = r"(?:\s*\([^)]*\))?"
# 쉼표 없이 바로 붙은 수('100g 10팩')는 포장 단위만 — '사과 3kg 10개'의 '개'는 낱알일 수 있어 곱하지 않는다
_BOX = r"(?:팩|봉지|봉|박스|상자|병|캔|통)(?![가-힣A-Za-z\d])"


_ROUGH_BOX = re.compile(r"(?<![\d.])(\d+)\s*개\s*,\s*(\d+(?:\.\d+)?)\s*kg\s*(?:내외|안팎|정도|전후)", re.IGNORECASE)


_INNER_RE = re.compile(r"\s*,\s*(\d+)\s*(?:개입|입)(?![가-힣A-Za-z\d])")


def _pack_matches(text: str, unit: str, conv) -> list[tuple[float, str, tuple[int, int]]]:
    """[(총량, '1kg×2', span)] — 수량이 2 이상인 것만."""
    # 2026-12-28: '190g, 1개입, 2개' — 1개입짜리 2개는 380g
    after = re.compile(r"(\d+(?:\.\d+)?)\s*" + unit + r"(?![A-Za-z])" + _PAREN + r"(?:\s*,\s*1\s*개입(?=\s*,))?"
                       + r"(?:\s*,\s*(\d+)\s*" + _PACK + r"|\s*(\d+)\s*" + _BOX + ")", re.IGNORECASE)
    before = re.compile(r"(?<![\d.])(\d+)\s*" + _PACK + r"\s*,\s*(\d+(?:\.\d+)?)\s*" + unit + r"(?![A-Za-z])", re.IGNORECASE)
    out = []
    for m in after.finditer(text):
        # 2027-01-01 실제 사이트: '60g, 4개, 20개입'을 240g 으로 읽어 100g당 36,000원이라 했다 — 낱개 수가 더 적혀 있으면 전체 양을 모른다
        if (more := _INNER_RE.match(text, m.end())) and int(more[1]) > 1:
            continue
        each, n = conv(m.group(1), m.group(2)), int(m.group(3) or m.group(4))
        out.append((each, n, m.span()))
    for m in before.finditer(text):
        if any(a <= m.start() < b or a < m.end() <= b for _, _, (a, b) in out):
            continue
        each, n = conv(m.group(2), m.group(3)), int(m.group(1))
        out.append((each, n, m.span()))
    fmt = _wtext if conv is _grams else _vtext
    return [(each * n, f"{fmt(each)}×{n}", span) for each, n, span in out if n >= 2]

_MULTIPLY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g)\s*[x×X*]\s*(\d+(?:\.\d+)?)(?!\s*(?:kg|g)(?![A-Za-z]))", re.IGNORECASE)
# 2026-11-03 p34: 곱한 수 뒤에 또 곱하기가 이어지면('500g × 2팩 × 3세트') 일부만 계산하지 않는다
_CHAINED_RE = re.compile(r"\s*[가-힣A-Za-z]{0,4}\s*[x×X*]\s*\d")

# 2026-11-11: 증정분 — '3kg+1kg', '5kg (+500g 증정)', '1kg 증정', '1+1'.  옵션 목록과 다르게 "증정분이 있어요"로 알린다.
#   증정분이 실제로 함께 오는지(선착순·조건)는 상품명만으로 알 수 없어 100g당은 계산하지 않는다.
_BONUS_PLUS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g)\s*\(?\s*\+\s*(\d+(?:\.\d+)?)\s*(kg|g)(?![A-Za-z])", re.IGNORECASE)
_BONUS_WORD_RE = re.compile(
    r"(?:(?:증정|덤|서비스|추가\s*증정)\s*(\d+(?:\.\d+)?)\s*(kg|g)(?![A-Za-z])|(\d+(?:\.\d+)?)\s*(kg|g)\s*\)?\s*(?:증정|덤|더\s*드림|서비스|추가\s*증정))",
    re.IGNORECASE)
_BONUS_COUNT_RE = re.compile(r"(?<![\d.])([1-9])\s*\+\s*([1-9])(?![\d.])(?!\s*(?:kg|g)(?![A-Za-z]))", re.IGNORECASE)


def _bonus(text: str) -> dict | None:
    """증정분 표기 → {'base': '3kg'|None, 'extra': '1kg'|None, 'count': '1+1'|None}"""
    m = _BONUS_PLUS_RE.search(text)
    if m:
        return {"base": _wtext(_grams(m.group(1), m.group(2))), "extra": _wtext(_grams(m.group(3), m.group(4))),
                "count": None}
    m = _BONUS_WORD_RE.search(text)
    if m:
        amount, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        extra = _grams(amount, unit)
        others = [_grams(a, u) for a, u in _WEIGHT_RE.findall(text) if round(_grams(a, u), 6) != round(extra, 6)]
        return {"base": _wtext(others[0]) if others else None, "extra": _wtext(extra), "count": None}
    m = _BONUS_COUNT_RE.search(text)
    if m:
        return {"base": None, "extra": None, "count": f"{m.group(1)}+{m.group(2)}"}
    return None


_BONUS_SAID = re.compile(r"증정|덤|추가(?!\s*할인)|서비스|사은|무료(?!\s*배송)|공짜|더\s*(?:드|줌|줍)|사면|구매\s*시")
_COUNT_TAIL = re.compile(r"[,)]\s*(\d{1,3})\s*(?:개|팩|세트|박스|봉)\s*$")
_TOTAL_RE = re.compile(r"총\s*(\d+(?:\.\d+)?)\s*(kg|g)(?![A-Za-z])", re.IGNORECASE)


def _split_w(text: str) -> tuple[str, str]:
    m = _WEIGHT_RE.fullmatch(text)
    return m.group(1), m.group(2)


def _grams(amount: str, unit: str) -> float:
    return float(amount) * (1000 if unit.lower() == "kg" else 1)


def _wtext(g: float) -> str:
    return f"{g / 1000:g}kg" if g >= 1000 else f"{g:g}g"


# 2026-12-04 (GPT 검토, 숭어 상품 '원물 1kg → 손질 후 350g'을 '중량 옵션 1kg · 350g'으로 표시):
# 생선 상품명의 '원물 1kg'·'8kg 이상급'·'10kg이상 특대'는 **고기 크기**지 파는 양이 아니다 → 중량 후보에서 뺀다.
# '원물 X → 손질 후 (약) Y'는 옵션이 아니라 수율 — kind 'yield'(100g당 계산 안 함, '원물 X 기준 · 손질 후 약 Y').
_FISH_TITLE = re.compile(r"방어|참돔|도미|숭어|밀치|광어|우럭|농어|도다리|감성돔|돌돔|줄돔|쥐치|가자미|연어|참치|민어|능성어|횟감|필렛|활어")
_FISH_SIZE_RE = re.compile(
    r"원물\s*(?:무게\s*)?(?:약\s*)?\d+(?:\.\d+)?\s*(?:[-~∼]\s*\d+(?:\.\d+)?\s*)?kg(?:\s*(?:이상|내외|급|짜리))*"
    r"|\d+(?:\.\d+)?\s*(?:[-~∼]\s*\d+(?:\.\d+)?\s*)?kg\s*(?:이상\s*)?(?:급|짜리)"
    r"|\d+(?:\.\d+)?\s*kg\s*이상(?=\s*(?:특대|대방어|중방어|방어|자연산|활|급))"
    # 2026-12-06 GPT 검토: '[10kg이상] 자연산 대방어회 필렛'(괄호 꼬리표)을 10kg 구매량으로 읽어 대용량 처리 →
    #   생선 상품명의 3kg 이상 '…kg이상'은 뒤에 무엇이 오든 고기 크기로 본다 ('구매·주문' 조건 말은 제외)
    r"|(?<![\d.])(?:[3-9]|[1-9]\d)(?:\.\d+)?\s*kg\s*이상(?!\s*(?:구매|주문))", re.IGNORECASE)
_RAW_RE = re.compile(r"원물\s*(?:무게\s*)?(?:약\s*)?(\d+(?:\.\d+)?)\s*(kg|g)(?![A-Za-z])", re.IGNORECASE)
_YIELD_RE = re.compile(r"손질\s*(?:후|하면|시)\s*(?:약\s*)?(\d+(?:\.\d+)?)\s*(kg|g)(?![A-Za-z])", re.IGNORECASE)


def _fish_yield(text: str) -> dict | None:
    raw, got = _RAW_RE.search(text), _YIELD_RE.search(text)
    if not (raw and got):
        return None
    return {"raw": _wtext(_grams(raw.group(1), raw.group(2))), "after": _wtext(_grams(got.group(1), got.group(2)))}


_MIXED = re.compile(r"([가-힣]{2,8})\s*\d+(?:\.\d+)?\s*(?:kg|g)[^+]{0,12}\+\s*([가-힣]{2,8})\s*\d", re.IGNORECASE)
_PACKS = re.compile(r"(\d+)\s*(?:포|스틱|티백)(?![가-힣])")
_OPTION_ONE = re.compile(r",\s*\d+(?:\.\d+)?\s*(?:kg|g)\s*,\s*1\s*개\s*$", re.IGNORECASE)


# 2026-12-26 실제 답: '삼립호빵 정통 단팥호빵 4개입 380g'을 '상품명에 용량이 없어'라고 했다. 호빵·찐빵 한 개는 380g 일 수 없으니
#   개수로 나눈 값이 한 개 무게다우면(40~200g) 적힌 중량을 전체로 본다. '90g 4개입'처럼 나누면 너무 작아지면 예전처럼 모른다고 둔다
_BUN = re.compile(r"호빵|찐빵")
_BUN_EACH = (40, 200)


def _bun_total(text: str, grams: float) -> bool:
    counts = [int(n) for n in _UNIT_RE.findall(text) if int(n) > 1]
    return (bool(_BUN.search(text)) and len(counts) == 1 and not re.search(r"[x×X*]\s*\d", text)
            and _BUN_EACH[0] <= grams / counts[0] <= _BUN_EACH[1])


def unclear_amount(title: str) -> str | None:
    """중량은 적혀 있지만 낱개인지 전체인지 모르는 상품명 → '380g · 4개입'. '표기가 없다'고 말하지 않으려고 쓴다."""
    parsed = parse_weight(title or "")
    if parsed["kind"] == "none":
        parsed = parse_volume(title or "")          # '우유 200ml 24개입'
    return " · ".join(dict.fromkeys(parsed["found"])) if parsed["kind"] == "count_unclear" else None


def _no_size(card: dict) -> str:
    """양을 견주지 못한 까닭 — 적혀 있는데 쓰지 못한 것을 '없다'고 하지 않는다.
    2026-12-26 실제 상품: '호빵 4개입 380g'은 같은 페이지에 11,480원·11,800원 두 구성이 있어 중량을 비워 뒀는데 '용량이 없어'라고 했다."""
    title = card.get("title") or ""
    if page_options_unclear(card):
        n = (card.get("same_name_options") or {}).get("count")
        return f"같은 상품 페이지에 판매 항목이 {f'{n}개' if n else '여러 개'}라 이 가격이 어느 구성의 것인지 몰라"
    if said := unclear_amount(title):
        return f"상품명의 {said} 표기만으로는 전체 양을 알 수 없어"
    if note := weight_note(title):
        return f"상품명에 적힌 구성({note['detail']})만으로는 전체 양을 정할 수 없어"
    return "상품명에 용량이 없어"


# 2026-12-28 사용자 PDF: '꿀고구마, 3kg(중, 60-100g내외)'를 '3kg과 100g 중량 옵션'으로 읽어 용량을 모른다고 했다 — 범위로 적은 g 은 한 개의 크기다
_PIECE_SIZE = re.compile(r"\d+\s*g?\s*[-~∼]\s*(\d+)\s*g(?![A-Za-z])\s*(?:내외|전후|안팎|정도)?", re.IGNORECASE)


def _without_piece_size(text: str) -> str:
    """한 상자 무게(kg)가 따로 적혀 있을 때만 한 개의 크기 범위를 뺀다."""
    rest = _PIECE_SIZE.sub(" ", text)
    box = [_grams(a, u) for a, u in _WEIGHT_RE.findall(rest) if u.lower() == "kg"]
    return rest if box and all(int(m[1]) * 2 <= min(box) for m in _PIECE_SIZE.finditer(text)) else text


def parse_weight(title: str, words: bool = True) -> dict:
    """상품명에서 중량(g)을 읽고, 어떻게 읽었는지 함께 돌려준다 (2026-11-03 p32).

    kind:
      'single'     중량 표기가 하나 (같은 값이 반복돼도 하나)          → weight = 그 값
      'multiplied' '500g x 2팩'처럼 곱하기가 명시됨                   → weight = 500 × 2, formula = '500g×2'
      'ambiguous'  서로 다른 중량이 2개 이상 ('5kg 10kg' 옵션 목록 등) → weight = None (어느 옵션 가격인지 모름)
      'count_unclear' 낱알 수·개입이 붙음 ('500g 10개입') → weight = None (개당·전체 불명, p33)
                    2026-11-12 사용자 결정: 포장 단위 수('1kg, 2개'·'2개, 1kg'·'100g 10팩')는 곱한다 → multiplied
      'multiply_unclear' 소수 수량·여러 번 곱하기 ('500g × 2.5팩', '500g × 2팩 × 3세트') → weight = None (p34)
      'none'       중량 표기 없음                                     → weight = None
      'bonus'      증정분 표기 ('3kg+1kg', '1kg 증정', '1+1')           → weight = None, bonus = {...} (2026-11-11)
    곱하기 결과와 나머지 표기가 모두 같은 값이면('500g x 2 총 1kg') 그 값으로 본다."""
    text = _plain_weight(title or "") if words else title or ""     # 손님 문장(asked_amount)은 kg·g 만 읽던 그대로
    if _FISH_TITLE.search(text):
        if fy := _fish_yield(text):
            return {"weight": None, "kind": "yield", "formula": None, "found": [fy["raw"], fy["after"]], "yield": fy}
        text = _FISH_SIZE_RE.sub(" ", text)
    text = _without_piece_size(text)
    bonus = _bonus(text)
    # 2026-12-06 GPT 검토: '400g 사면 100g 추가증정! 총 500g' 을 '중량 표기 없음'으로 설명했다 — 산 양(400g)과 총량이 함께
    #   적혀 있고 산 양 + 증정 = 총량이면, **산 양**을 중량으로 쓴다 (증정 조건은 여전히 모름 → 100g당은 산 양 기준, 보수적).
    if bonus and bonus["base"] and bonus["extra"] and (tot := _TOTAL_RE.search(text)):
        base_g, extra_g = _grams(*_split_w(bonus["base"])), _grams(*_split_w(bonus["extra"]))
        total_g = _grams(tot.group(1), tot.group(2))
        if abs(base_g + extra_g - total_g) < 0.5:
            # 2026-12-16 실제 서버('한돈 삼겹살 500g+500g(총1kg)' 26,900원 → 100g당 5,380원): '증정'이라는 말이 없는데 증정으로 보고
            #   반만 나눠 단가가 두 배가 됐다 — 증정 말이 없으면 나눠 담은 포장이라 **총량**이 산 양이다
            if not _BONUS_SAID.search(text):
                if (cnt := _COUNT_TAIL.search(text)) and int(cnt.group(1)) > 1:     # '…(총1kg), 2개' — 1kg 인지 2kg 인지 모른다
                    return {"weight": None, "kind": "count_unclear", "formula": None,
                            "found": [_wtext(total_g), f"{cnt.group(1)}개"]}
                return {"weight": total_g, "kind": "multiplied", "formula": f"{bonus['base']}+{bonus['extra']}",
                        "found": [bonus["base"], bonus["extra"], _wtext(total_g)]}
            bonus = dict(bonus, total=_wtext(total_g))
            return {"weight": base_g, "kind": "bonus_paid", "formula": None,
                    "found": [bonus["base"], bonus["extra"], bonus["total"]], "bonus": bonus}
    if bonus:
        found = [_wtext(_grams(a, u)) for a, u in _WEIGHT_RE.findall(text)] + ([bonus["count"]] if bonus["count"] else [])
        return {"weight": None, "kind": "bonus", "formula": None, "found": found, "bonus": bonus}
    # 2026-12-15 GPT 검토: '부침가루 1kg x 2개+튀김가루 1kg x 2개, 4kg' — 다른 상품을 묶은 구성. 4kg 을 모두 부침가루로 보지 않는다
    if (mx := _MIXED.search(text)) and mx.group(1) != mx.group(2):
        found = [_wtext(_grams(a, u)) for a, u in _WEIGHT_RE.findall(text)]
        return {"weight": None, "kind": "ambiguous", "formula": None, "found": found, "mixed": [mx.group(1), mx.group(2)]}
    totals, formulas, spans = [], [], []
    for m in _MULTIPLY_RE.finditer(text):
        # p34: 소수 수량('× 2.5팩')·여러 번 곱하기('× 2팩 × 3세트')는 지원하지 않음 → 일부만 계산하지 않고 보류
        if "." in m.group(3) or _CHAINED_RE.match(text, m.end()):
            return {"weight": None, "kind": "multiply_unclear", "formula": None,
                    "found": [re.sub(r"\s+", "", text[m.start():m.end() + 12]).strip()]}
        each, count = _grams(m.group(1), m.group(2)), int(m.group(3))
        if count >= 1:
            totals.append(each * count)
            formulas.append(f"{_wtext(each)}×{count}")
            spans.append(m.span())
    # 2026-12-28: '찰옥수수, 15개, 2.2kg 내외'를 33kg 으로 — 낱개 여럿을 어림한 전체 무게일 수 있어 곱하지 않고 보류
    if not spans and (rough := _ROUGH_BOX.search(text)) and int(rough.group(1)) >= 5:
        return {"weight": None, "kind": "count_unclear", "formula": None,
                "found": [_wtext(_grams(rough.group(2), "kg")), f"{rough.group(1)}개"]}
    pack_used = False
    for total, formula, span in _pack_matches(text, r"(kg|g)", _grams):   # 2026-11-12: '1kg, 2개' → 2kg
        if not any(a0 <= span[0] < b0 for a0, b0 in spans):
            totals.append(total)
            formulas.append(formula)
            spans.append(span)
            pack_used = True
    eaches = {round(t / int(f.rsplit("×", 1)[1]), 6) for t, f in zip(totals, formulas)}
    singles = [_grams(a, u) for m in _WEIGHT_RE.finditer(text)
               if not any(a0 <= m.start() < b0 for a0, b0 in spans)
               for a, u in [m.groups()]]
    # 2026-11-13: 곱한 식의 한 개 크기를 상품명에 한 번 더 적은 것('180g, 180g, 18개')은 같은 표기 — 옵션 목록으로 보지 않음
    singles = [v for v in singles if round(v, 6) not in eaches]
    values = totals + singles
    found = [_wtext(v) for v in values]
    if not values:
        return {"weight": None, "kind": "none", "formula": None, "found": []}
    if len({round(v, 6) for v in values}) > 1:
        if pack_used:   # 옵션 목록 근거에는 상품명에 적힌 그대로의 중량을 남긴다 (곱한 값 아님)
            found = [_wtext(_grams(a, u)) for a, u in _WEIGHT_RE.findall(text)]
        return {"weight": None, "kind": "ambiguous", "formula": None, "found": found}
    if totals:
        return {"weight": totals[0], "kind": "multiplied", "formula": formulas[0], "found": found}
    # 2026-11-03 p33: '100g 10팩'처럼 곱하기 표시 없이 개수가 붙으면 개당 중량인지 전체 중량인지 모른다 → 쓰지 않음
    # 2026-11-20: 1kg 이상 상자의 '3~7개 내외'·'10~13과'는 상자에 든 개수 범위 — 중량은 상자 전체로 본다
    # 단, '3kg이상'처럼 최소 중량만 적은 상자는 실제 중량을 몰라 그대로 '불명' (11-20 d10: 선물세트가 '가정용 양' 1위로 올라옴)
    # 2026-12-15 GPT 검토(파스키에 PDF): 'LES DELICES … 미니 팬케이크 2개입 (냉동), 320g, 1개' 를 '용량 미확인'으로 —
    #   쿠팡 상품명 끝의 '…, 320g, 1개'는 판매 단위(1개)의 중량이다. 앞의 '2개입'은 그 안에 든 낱개 수일 뿐이라
    #   총량은 320g (낱개당 중량은 계산하지 않음). 중량 표기가 이 하나뿐일 때만.
    # 2026-12-15 GPT 검토: '…다시팩 80포, 1개, 4g' 을 총 4g 으로 계산했다 — 포·스틱 수가 여럿이면 4g 이 포당인지 몰라 쓰지 않는다
    if (pk := _PACKS.search(text)) and int(pk.group(1)) > 1 and len({round(v, 6) for v in values}) == 1:
        return {"weight": None, "kind": "count_unclear", "formula": None, "found": found + [pk.group(0).replace(" ", "")]}
    if len({round(v, 6) for v in values}) == 1 and _OPTION_ONE.search(text):
        return {"weight": values[0], "kind": "single", "formula": None, "found": found}
    at_least = bool(re.search(r"\d(?:kg|g)\s*이상", text, re.IGNORECASE))
    # 2026-12-07 GPT 검토: 딸기 '가정용실속35구(750g)'·'(10-11구)350g' 의 '구'는 한 팩에 든 알 수 — 묶음 개수가 아니다
    counted = _FRUIT_PIECES.sub(" ", text) if _FRUIT_TITLE.search(text) else text
    count = _UNIT_RE.search(_without_approx(counted) if min(values) >= 1000 and not at_least else counted)
    if count and int(count.group(1)) > 1 and not _bun_total(text, values[0]):
        return {"weight": None, "kind": "count_unclear", "formula": None,
                "found": found + [count.group(0).replace(" ", "")]}
    # 2026-12-14 GPT 검토: '쌀잉어반죽5kg (3ea)' — 5kg 3개 구성인지(15kg) 5kg 하나인지 확인 전에는 단가를 정하지 않는다
    if (ea := re.search(r"(\d+)\s*ea\b", text, re.IGNORECASE)) and int(ea.group(1)) > 1:
        return {"weight": None, "kind": "count_unclear", "formula": None, "found": found + [ea.group(0).replace(" ", "")]}
    return {"weight": values[0], "kind": "single", "formula": None, "found": found}


def parse_units(title: str) -> tuple[int | None, float | None]:
    """상품명에서 개입 수·중량(g)을 읽는다 (상품명 표기 그대로).
    2026-11-03 p32: 중량은 parse_weight 규칙 — 옵션 목록처럼 중량이 여러 개면 None, '500g x 2'는 1000."""
    m = _UNIT_RE.search(_without_approx(title))
    unit = int(m.group(1)) if m else None
    return unit, parse_weight(title)["weight"]


# 2026-11-12: 액체 용량 — 100ml당 가격.  중량(g)과는 섞지 않는다 (밀도가 상품마다 달라 g=ml 로 보지 않음).
_VOL_UNIT = r"(ml|mL|ML|l|L|리터)"
_VOLUME_RE = re.compile(r"(\d+(?:\.\d+)?)\s*" + _VOL_UNIT + r"(?![A-Za-z])")
_VOL_MULTIPLY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*" + _VOL_UNIT + r"\s*[x×X*]\s*(\d+)(?![\d.])(?!\s*" + _VOL_UNIT + ")")
# '용량, 수량'('190ml, 12개')·'용량 수량'('500ml 20병')은 _pack_matches 로 계산 (중량과 같은 규칙)


def _ml(amount: str, unit: str) -> float:
    return float(amount) * (1 if unit.lower() == "ml" else 1000)


def _vtext(ml: float) -> str:
    return f"{ml / 1000:g}L" if ml >= 1000 else f"{ml:g}ml"


def parse_volume(title: str) -> dict:
    """상품명에서 용량(ml)을 읽는다 — parse_weight 와 같은 원칙.
    kind: single · multiplied('1L x 2', '190ml, 12개') · ambiguous(서로 다른 용량 여러 개) · count_unclear('200ml 24팩')
          · bonus('1+1') · has_weight(중량 표기가 있으면 용량은 쓰지 않음) · none"""
    text = title or ""
    if _WEIGHT_RE.search(_plain_weight(text)):
        return {"volume": None, "kind": "has_weight", "formula": None, "found": []}
    vols = list(_VOLUME_RE.finditer(text))
    if not vols:
        return {"volume": None, "kind": "none", "formula": None, "found": []}
    if _BONUS_COUNT_RE.search(text):
        return {"volume": None, "kind": "bonus", "formula": None, "found": [_vtext(_ml(*m.groups())) for m in vols]}
    totals, formulas, spans = [], [], []
    for m in _VOL_MULTIPLY_RE.finditer(text):
        each, count = _ml(m.group(1), m.group(2)), int(m.group(3))
        if count >= 1:
            totals.append(each * count)
            formulas.append(f"{_vtext(each)}×{count}")
            spans.append(m.span())
    for total, formula, span in _pack_matches(text, _VOL_UNIT, _ml):
        if not any(a <= span[0] < b for a, b in spans):
            totals.append(total)
            formulas.append(formula)
            spans.append(span)
    eaches = {round(t / int(f.rsplit("×", 1)[1]), 6) for t, f in zip(totals, formulas)}
    singles = [_ml(*m.groups()) for m in vols if not any(a <= m.start() < b for a, b in spans)]
    singles = [v for v in singles if round(v, 6) not in eaches]   # 2026-11-13: '180ml, 180ml, 18개' 같은 반복 표기
    values = totals + singles
    found = [_vtext(v) for v in values]
    if len({round(v, 6) for v in values}) > 1:
        return {"volume": None, "kind": "ambiguous", "formula": None, "found": found}
    if totals:
        return {"volume": totals[0], "kind": "multiplied", "formula": formulas[0], "found": found}
    count = _UNIT_RE.search(text)      # 액체 '200ml 10~12개'는 한 개 용량일 수 있어 그대로 '개당·전체 불명
    if count and int(count.group(1)) > 1:
        return {"volume": None, "kind": "count_unclear", "formula": None,
                "found": found + [count.group(0).replace(" ", "")]}
    return {"volume": values[0], "kind": "single", "formula": None, "found": found}


VOLUME_KEYS = ("volume_ml", "volume_formula", "per100ml")


def _set_volume(card: dict, weight) -> dict:
    """중량을 쓰지 않은 카드에만 용량·100ml당을 붙인다. 용량이 없으면 키를 두지 않는다(기존 응답 모양 유지)."""
    for k in VOLUME_KEYS:
        card.pop(k, None)
    if weight or card.get("weight_source") in UNUSABLE_SOURCES:
        return card
    pv = parse_volume(card.get("title") or "")
    vol = pv["volume"] if pv["volume"] and 1 <= pv["volume"] <= 200_000 else None
    if vol:
        basis = _basis(card)
        card.update(volume_ml=vol, volume_formula=pv["formula"], per100ml=round(basis / vol * 100) if basis else None)
    return card


def weight_note(title: str) -> dict | None:
    """상세페이지를 열기 전에 알 수 있게 — 중량 옵션·증정분 안내 (2026-11-11).
    {'kind': 'options'|'bonus', 'label': '중량 옵션이 있어요', 'detail': '2kg · 5kg · 10kg'}"""
    parsed = parse_weight(title or "")
    if parsed["kind"] == "yield":
        fy = parsed["yield"]
        return {"kind": "yield", "label": "원물·손질 후 중량", "detail": f"원물 {fy['raw']} 기준 · 손질 후 약 {fy['after']}"}
    if parsed["kind"] == "ambiguous" and parsed.get("mixed"):
        return {"kind": "options", "label": "여러 상품 묶음",
                "detail": f"{' + '.join(parsed['mixed'])} 구성 — 한 상품 기준 100g당 가격은 계산하지 않았어요"}
    if parsed["kind"] == "ambiguous":
        return {"kind": "options", "label": "중량 옵션이 있어요", "detail": " · ".join(dict.fromkeys(parsed["found"]))}
    if parsed["kind"] == "bonus_paid":
        b = parsed["bonus"]
        return {"kind": "bonus", "label": "증정분이 있어요",
                "detail": f"{b['base']} + {b['extra']} 증정 (총 {b['total']}) · 100g당은 산 양 {b['base']} 기준"}
    if parsed["kind"] == "bonus":
        b = parsed["bonus"]
        if b["count"]:
            detail = f"{b['count']} 구성"
        elif b["base"]:
            detail = f"{b['base']} + {b['extra']} 증정"
        else:
            detail = f"{b['extra']} 증정"
        return {"kind": "bonus", "label": "증정분이 있어요", "detail": detail}
    return None


def page_options_text(opts: dict) -> str:
    """같은 상품 페이지로 묶은 항목 안내 (2026-12-08 '같은 이름 상품 묶기' 검토).
    같은 페이지라는 것만 확인했다 — 옵션 관계·판매자는 단정하지 않는다. 상품명 끝 꼬리(', 340g, 2개')가 있는 항목만
    구성을 원문 그대로 가격과 짝지어 보이고 (계산하지 않음), 없으면 가격 범위만 보인다."""
    n = opts.get("count") or 0
    lo, hi = opts.get("price_min"), opts.get("price_max")
    span = f"{lo:,}~{hi:,}원" if lo and hi and lo != hi else (f"{lo:,}원" if lo else "")
    rows = [r for r in (opts.get("items") or []) if isinstance(r, dict)]
    labeled = [r for r in rows if r.get("option") and r.get("price")]
    if not labeled:
        return (f"같은 상품 페이지에서 확인된 판매 항목 {n}개" + (f" · {span}" if span else "")
                + " — 항목별 구성은 판매처에서 확인해 주세요")
    shown = " · ".join(f"{r['option']} {r['price']:,}원" for r in labeled[:4])
    if len(labeled) > 4:
        shown += f" 외 {len(labeled) - 4}개"
    rest = [r for r in rows if r not in labeled]
    if rest:
        prices = [r["price"] for r in rest if r.get("price")]
        rspan = (f" ({min(prices):,}~{max(prices):,}원)" if len(set(prices)) > 1
                 else f" ({prices[0]:,}원)" if prices else "")
        shown += f" · 구성 표기 없는 항목 {len(rest)}개{rspan}"
    return f"같은 상품 페이지의 판매 항목 {n}개: {shown} (상품명 표기 그대로)"


def page_options_unclear(card: dict) -> bool:
    """같은 상품명으로 가격이 다른 항목이 묶였고 대표 항목에 구성 꼬리가 없다 → 상품명의 중량·개수가
    대표 가격의 것인지 알 수 없다 (예: 같은 제목 '…파라타 400g' 8,880원·12,880원)."""
    opts = card.get("same_name_options")
    return (isinstance(opts, dict) and opts.get("basis") == "page" and not opts.get("rep_option")
            and (opts.get("price_min") or 0) != (opts.get("price_max") or 0))


PAGE_ITEMS_LABEL = "판매 항목이 여러 개예요"


def card_weight_note(card: dict) -> dict | None:
    """weight_note + (2026-11-21) 같은 상품명으로 합친 용량·수량 옵션 — '해표 압착 올리브유' 250ml·500ml·900ml 가
    상품명에 용량 없이 같은 이름으로 와서 하나로 합쳐졌다. 고른 가격이 어느 옵션인지 상품명으로는 알 수 없음을 알린다.
    2026-12-08: 묶음 근거는 같은 상품 페이지 — '같은 이름 상품'이 아니라 '같은 상품 페이지의 판매 항목'으로 알린다."""
    opts = card.get("same_name_options")
    note = None if page_options_unclear(card) else weight_note(card.get("title") or "")
    if note or not isinstance(opts, dict) or (opts.get("count") or 0) < 2:
        return note
    return {"kind": "options", "label": PAGE_ITEMS_LABEL, "detail": page_options_text(opts)}


# 2026-11-11: 냉동 상품 — 생과·생물과 쓰임새가 달라 같은 기준(100g당·가성비)으로 견주지 않는다.
# '무냉동'·'비냉동'·'냉동 아님'·'냉동실 보관'은 냉동 상품이 아니다.
# 2026-12-10 GPT 검토(오징어): '급냉'도 냉동 — 급냉 상품만 생물 칸에 남아 나누기가 어긋났다
_FROZEN_RE = re.compile(r"(?<![무비])(?:냉동|급냉|급속\s*냉동)(?!\s*(?:아님|안\s*함|X(?![A-Za-z])|x(?![A-Za-z])|실|보관))")


def is_frozen(title: str) -> bool:
    return bool(_FROZEN_RE.search(title or ""))


def wants_frozen(text: str) -> bool:
    """고객이 냉동을 찾을 때는 나누지 않는다 ('냉동 블루베리', '냉동 딸기 추천').
    2026-12-03: '생지'(굽기 전 반죽)는 원래 냉동으로 팔리는 말이라 냉동을 찾은 것으로 본다 ('파라타생지 추천해줘')."""
    t = text or ""
    return "냉동" in t or "생지" in t


def frozen_by_nature(cards: list[dict]) -> bool:
    """2026-12-03 후보 절반 이상이 냉동이면 그 품목은 원래 냉동으로 팔린다 — 생과처럼 따로 나누지 않는다 (파라타·만두…)."""
    n = len(cards or [])
    return n > 0 and sum(1 for c in cards if is_frozen(c.get("title") or "")) * 2 >= n


WEIGHT_SOURCE = {"single": "title", "multiplied": "title_multiplied", "ambiguous": "title_ambiguous", "bonus": "title_bonus",
                 "bonus_paid": "title_bonus_paid",
                 "yield": "title_yield", "count_unclear": "title_count_unclear", "multiply_unclear": "title_multiply_unclear"}
UNUSABLE_TITLE_KINDS = ("ambiguous", "bonus", "count_unclear", "multiply_unclear", "yield")   # 중량 표기는 있으나 총중량 확정 불가
UNUSABLE_SOURCES = tuple(WEIGHT_SOURCE[k] for k in UNUSABLE_TITLE_KINDS)

# 2026-11-03 p39: 개수의 적용 범위가 불명확한 표기 — 개당 가격을 계산하지 않는다.
#   'ambiguous'(옵션 목록 '1kg … 2개, 500g')·'multiply_unclear'(소수·여러 번 곱하기)는 가격이 어느 구성의 것인지 모른다.
#   개수 표기가 서로 다른 값으로 여러 개('2개 … 3개')여도 같다.
#   'count_unclear'('100g 10팩')는 중량이 개당인지 전체인지가 불명확할 뿐, 개수는 상품명에 하나로 적혀 있어 개당 가격은 계산한다.
UNIT_UNCLEAR_KINDS = ("ambiguous", "bonus", "multiply_unclear")


def unit_scope(title: str) -> dict:
    """개수의 적용 범위 판정: {'clear': bool, 'found': [표기들]} (p39)."""
    text = title or ""
    counts = [m.group(0).replace(" ", "") for m in _UNIT_RE.finditer(_without_approx(text))]
    parsed = parse_weight(text)
    distinct = {int(m.group(1)) for m in _UNIT_RE.finditer(_without_approx(text))}
    clear = parsed["kind"] not in UNIT_UNCLEAR_KINDS and len(distinct) <= 1
    return {"clear": clear, "found": parsed["found"] + [c for c in counts if c not in parsed["found"]]}


def per_unit_price(card: dict, unit: int | None) -> int | None:
    """개당 가격 — 개수가 2 이상이고 적용 범위가 분명할 때만 (p39)."""
    basis = _basis(card)
    if not (unit and unit > 1 and basis):
        return None
    return round(basis / unit) if unit_scope(card.get("title") or "")["clear"] else None


# 2026-12-07 GPT 검토: '가성비'·'최저가'는 배송비·손질 형태를 모르는데 전체 구매 가치를 평가하는 인상 — 근거 범위대로
# 2026-12-10 GPT 검토: 중량을 모르는 '상품가 최저'가 가성비 우위로 읽히지 않게 — '표시가 최저 · 중량 미확인'
# 2026-12-12 GPT 검토(화면 개편 ②): '최저'도 앞세우지 않는다 — '표시 가격 · 용량 미확인' (용량을 알면 '표시가 최저')
ROLE_LABEL = {"value": "단가 최저", "lowest": "표시 가격 · 용량 확인 필요", "fast": "로켓배송 표시", "ample": "넉넉한 양",
              "gift": "선물용", "sweet": "당도 표기", "house": "가정용 양", "alt": "다른 선택",
              "exact": "찾으신 상품", "serving": "인분에 맞춘 선택"}
MAX_PICKS = 4
KNOWN_FIRST_MAX = 2      # 용량을 아는 하나뿐인 후보를 표시가가 가장 낮은 상품보다 먼저 둘 때, 값이 이 배수까지일 때만

_CLAIMS = (
    # 2026-11-12: 당도 문구는 모두 판매자 주장 — '고당도'뿐 아니라 당도선별·비파괴·브릭스 숫자·당도 보장까지 한 표기로
    ("당도 표기", re.compile(r"고당도|꿀\s*당도|당도\s*(?:선별|보장|\d+)|비파괴|광센서|"
                             r"(?<![\d.])\d{1,2}(?:\.\d)?\s*(?:brix|브릭스|bx)(?![a-z])", re.I)),
    ("맛 보장·환불 표기", re.compile(r"맛없으면\s*(?:100%\s*)?환불|맛\s*보장|환불\s*보장")),
    ("등급 표기", re.compile(r"1\+\+|1\+\s*등급|투뿔|1등급|특등급")),
    ("국내산 표기", re.compile(r"국내산|(?<![가-힣])국산(?!화)|우리\s*농산물")),
    ("평점 표기", re.compile(r"평점\s*\d|별점\s*\d|만족도\s*\d|리뷰\s*\d|후기\s*\d")),
    ("산지직송", re.compile(r"산지\s*직송|산지직배송|농장\s*직송")),
    ("프리미엄", re.compile(r"프리미엄|명품|최상급|특상|특품|로얄")),
    ("유기농·무농약", re.compile(r"유기농|무농약|친환경|무항생제")),
    ("선물용·세트 표기", re.compile(r"선물\s*세트|선물세트|선물용|보자기|선물\s*포장|쇼핑백")),
    # 2026-11-04: '흠과 혼합 10kg'처럼 품질 등급을 낮춘 표기도 고객이 알아야 할 판매자 표기로 보여 준다
    ("흠과·못난이 표기", re.compile(r"흠과|못난이|B급|비품|파지|상처\s*과|가정용\s*혼합")),
    ("HACCP", re.compile(r"HACCP|해썹", re.I)),
)
_BLEMISH = re.compile(r"흠과|못난이|B급|비품|파지|상처\s*과|가정용\s*혼합")   # 판매자 표기 '흠과·못난이'와 같은 말
_GIFT_TITLE = re.compile(r"선물\s*세트|선물세트|선물용|명절|보자기|쇼핑백|선물\s*포장")
_GIFT_ASK = re.compile(r"선물|부모님|명절|추석|설날|답례|집들이|어버이")
_OFFICE_TITLE = re.compile(r"탕비실|사무실|업소용|벌크")


def won(v: int | float | None) -> str:
    return "미확인" if v is None else f"{int(round(v)):,}원"


def card_key(card: dict) -> str:
    # p46: UCP 카드는 판매자 옵션 출처(호스트·상품·옵션 ID)로 — 상품명이 바뀌어도 같은 옵션이면 같은 key
    u = card.get("ucp") if isinstance(card.get("ucp"), dict) else None
    if u and u.get("host") and (u.get("variant_id") or u.get("product_id")):
        raw = f"ucp|{u['host']}|{u.get('product_id') or ''}|{u.get('variant_id') or ''}"
    else:
        raw = "|".join(str(card.get(k) or "") for k in ("mall", "pid", "url", "title"))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def seller_claims(title: str) -> list[str]:
    return [label for label, rx in _CLAIMS if rx.search(title or "")]


def trust_upstream_weight() -> bool:
    """상위 결과의 weight_g(DB 대체 경로 snapshot)를 중량으로 쓸지 (2026-11-03 p31, p33).
    기본은 끔.  켜도(CHAT_TRUST_UPSTREAM_WEIGHT=1) 행별로 상품·옵션·가격 연결을 확인했다는 표시
    (item['weight_verified'] is True)가 있는 값만 쓴다 — 원천 단위 일괄 허용은 하지 않는다."""
    import os

    return (os.getenv("CHAT_TRUST_UPSTREAM_WEIGHT") or "0").strip() == "1"


def _amount(card: dict, item: dict) -> tuple[float | None, int | None, str | None]:
    """(중량 g, 개입 수, 중량 출처).  출처: 'title'(상품명 표기) · 'upstream'(상위 weight_g) · None."""
    unit, _w = parse_units(card.get("title") or "")
    parsed = parse_weight(card.get("title") or "")
    w2 = parsed["weight"]
    weight, source = None, None
    # 2026-11-03 p33: 설정을 켜도 행별로 확인 표시(weight_verified=True)가 있는 값만 쓴다 — 일괄 복구 방지
    if trust_upstream_weight() and item.get("weight_verified") is True:
        try:
            up = item.get("weight_g")
            weight = float(up) if up not in (None, "") else None
        except (TypeError, ValueError):
            weight = None
        source = "upstream" if weight else None
    if not weight and w2:
        weight, source = w2, WEIGHT_SOURCE[parsed["kind"]]
    elif not weight and parsed["kind"] in UNUSABLE_TITLE_KINDS:
        source = WEIGHT_SOURCE[parsed["kind"]]   # 중량을 쓰지 않음 — 근거에 이유(옵션 목록·개수 불명)를 남긴다
    if weight is not None and not (1 <= weight <= 200_000):
        weight, source = None, None
    return weight, unit, source


def _basis(card: dict) -> int:
    return card["total"] if card.get("total") is not None else card.get("price") or 0


def _flag(item: dict, *names) -> bool | None:
    for n in names:
        v = item.get(n)
        if isinstance(v, bool):
            return v
    return None


# 2026-11-13 배송비 원칙(설계 v2, 사용자 11-11 결정): 배송비는 멤버십·주문 금액·판매 업체·배송지에 따라 달라 검색 단계에서
#   확정하지 않는다. 상태로만 기록한다 —
#     confirmed  주문 단계에서 판매자가 배송지 기준으로 계산한 금액 (지금은 이런 출처 없음 — 자리만 둔다)
#     free_label 판매처가 '무료배송'이라고 표시 (조건은 모름 — 0원으로 바꾸지 않음)
#     fee_label  판매처·업체가 적은 배송비 금액 (주문 때 달라질 수 있음)
#     unknown    정보 없음
#   총액(total)은 confirmed 일 때만. 최저가·예산·100g당은 그 외에는 상품가 기준.
SHIPPING_STATUSES = ("confirmed", "free_label", "fee_label", "unknown")


def shipping_fields(card: dict, free: bool | None) -> dict:
    """card 의 shipping_fee·free 표시로 {shipping_status, shipping_fee, total} 을 정한다."""
    if card.get("shipping_status") == "confirmed" and card.get("total") is not None:
        return {"shipping_status": "confirmed", "shipping_fee": card.get("shipping_fee"), "total": card["total"]}
    fee = card.get("shipping_fee")
    try:
        fee = None if fee in (None, "") else int(float(fee))
    except (TypeError, ValueError):
        fee = None
    if free is True or fee == 0:          # 예전 저장 카드(무료 표시를 0원으로 바꿔 둔 것)도 여기로
        return {"shipping_status": "free_label", "shipping_fee": None, "total": None}
    if fee is not None and fee > 0:
        return {"shipping_status": "fee_label", "shipping_fee": fee, "total": None}
    return {"shipping_status": "unknown", "shipping_fee": None, "total": None}


def shipping_note(card: dict) -> str:
    """예산·비교 문구 뒤에 붙이는 배송비 상태 한 마디."""
    st = card.get("shipping_status") or "unknown"
    if st == "free_label":
        return "무료배송 표시 (조건은 판매처에서 확인)"
    if st == "fee_label" and card.get("shipping_fee"):
        return f"배송비 {won(card['shipping_fee'])} 표시 (주문 때 확인)"
    return "배송비는 미확인"


def enrich(card: dict, item: dict) -> dict:
    """사실만 붙인다: 키 · 중량/개수 · 100g당 · 로켓/무료배송 표시 · 판매자 문구 · 판매처 확인 안내."""
    weight, unit, weight_source = _amount(card, item)
    rocket = _flag(item, "is_rocket", "isRocket")
    free = _flag(item, "is_free_shipping", "isFreeShipping")
    card.update(shipping_fields(card, free))   # 2026-11-13: 무료배송 표시를 0원·총액으로 바꾸지 않는다
    card.update(
        key=card_key(card),
        weight_g=weight,
        weight_source=weight_source,           # 2026-11-03 p31: 실제로 쓴 중량의 출처 (화면 응답에는 안 나감)
        # p34: 상위 중량을 썼을 때 그 근거(행별 확인 표시) — 저장 후보를 다시 고를 때 같은 조건을 다시 적용
        weight_verified=True if weight_source == "upstream" else None,
        # 2026-11-03 p32: 상품명에서 읽은 방식 (계산식·여러 중량) — 사유 문구·근거용, 화면 응답에는 안 나감
        weight_formula=parse_weight(card.get("title") or "")["formula"] if weight_source == "title_multiplied" else None,
        weight_found=(parse_weight(card.get("title") or "")["found"]
                      if weight_source in UNUSABLE_SOURCES + ("title_bonus_paid",) else None),
        unit_count=unit,
        per100g=round(_basis(card) / weight * 100) if weight and _basis(card) else None,
        per_unit=per_unit_price(card, unit),   # p39: 개수 적용 범위가 불명확하면 None
        rocket=rocket,
        free_shipping=free,
        seller_claims=seller_claims(card.get("title") or ""),
        weight_note=card_weight_note(card),     # 2026-11-11: 중량 옵션·증정분 안내 (화면에 나감)
        check_at_mall=True,
        delivery_hint="로켓배송 표시" if rocket else ("무료배송 표시" if free else None),
    )
    _set_volume(card, weight)
    return _blocked(card)


def _blocked(card: dict) -> dict:
    """p45: 가격 비교 금지 카드(UCP 판매자 단위가격 등)는 상품명으로 중량·100g당·개당을 다시 채우지 않는다.
    p47: 상품명 개수(unit_count)도 비운다 — 공통 모델 근거에서 '상품명 표기 기준 비교 허용'으로 나가지 않게."""
    if page_options_unclear(card):
        # 2026-12-08: 같은 제목·다른 가격 항목 묶음 — 상품명의 중량을 대표 가격과 짝지으면 100g당이 틀린다
        card.update(weight_g=None, per100g=None, per_unit=None, weight_source="page_options_unclear",
                    weight_formula=None, weight_found=None, unit_count=None)
        for k in VOLUME_KEYS:
            card.pop(k, None)
    if card.get("price_compare_blocked"):
        card.update(weight_g=None, per100g=None, per_unit=None, weight_source=None, weight_formula=None,
                    weight_found=None, unit_count=None, weight_note=None)
        for k in VOLUME_KEYS:
            card.pop(k, None)
    return card


def reweigh(card: dict) -> dict:
    """저장 카드의 중량을 지금 규칙으로 다시 계산한 사본 (p31, p32 보완).
    출처 기록이 없거나(p31 이전) 상품명에서 읽은 중량이면 상품명으로 다시 계산한다 — 상품명 해석 규칙이 바뀌어도
    (p32: 옵션 목록·곱하기) 예전 값이 남지 않게.  상위 weight_g('upstream')로 기록된 카드는 지금도 허용 조건
    (CHAT_TRUST_UPSTREAM_WEIGHT=1 + weight_verified)을 만족할 때만 그대로 두고, 아니면 상품명으로 다시 계산한다 (p34)."""
    # p34: 저장된 상위 중량도 지금의 허용 조건(설정 켬 + 행별 확인 표시)을 다시 확인한다 — 아니면 상품명으로 재계산
    if not card.get("shipping_status") and (card.get("free_shipping") is True or card.get("shipping_fee") == 0):
        card = dict(card, **shipping_fields(card, card.get("free_shipping")))   # 2026-11-13: 예전 저장 카드의 '무료=0원' 정리
    if card.get("weight_source") == "upstream" and trust_upstream_weight() and card.get("weight_verified") is True:
        return card
    unit, w = parse_units(card.get("title") or "")
    parsed = parse_weight(card.get("title") or "")
    weight = w if w is not None and 1 <= w <= 200_000 else None
    source = WEIGHT_SOURCE.get(parsed["kind"]) if (weight or parsed["kind"] in UNUSABLE_TITLE_KINDS) else None
    out = dict(card, weight_g=weight, weight_source=source, unit_count=unit, weight_verified=None,
               weight_formula=parsed["formula"] if source == "title_multiplied" else None,
               weight_found=parsed["found"] if source in UNUSABLE_SOURCES + ("title_bonus_paid",) else None)
    basis = _basis(out)
    out["per100g"] = round(basis / weight * 100) if weight and basis else None
    out["per_unit"] = per_unit_price(out, unit)   # p39: 저장 카드의 예전 개당 가격도 남기지 않는다
    out["weight_note"] = card_weight_note(card)                  # 2026-11-11
    _set_volume(out, weight)                                     # 2026-11-12: 액체 100ml당
    return _blocked(out)


# 2026-12-08 GPT 검토(단감 2차): ②·③이 모두 100g당 179원인데 '최저보다 29원 비싸요'만 되풀이했다 — 같은 단가 상품끼리는
#   상품명에 적힌 과수·크기·구성 차이를 보여 준다 (판매자 표기 그대로, 무엇이 낫다고 하지 않음).
_SPEC = re.compile(r"\d+\s*[-~]\s*\d+\s*과(?:\s*내외)?|\d+\s*과(?:\s*내외)?|\d+\s*(?:구|미|수)(?![가-힣])|"
                   r"특대과|중대과|대과|중과|소과|로얄과|꼬마|혼합|랜덤|가정용|선물용|못난이|흠과|실속|특품|정품|"
                   r"[1-3]\s*등급|1\+\+?|무농약|유기농|저농약")


def spec_bits(title: str) -> list[str]:
    out: list[str] = []
    for m in _SPEC.finditer(title or ""):
        t = re.sub(r"\s+", "", m.group(0))
        if t not in out:
            out.append(t)
    return out


def same_unit_diffs(picks: list[dict], kg: bool = False) -> dict[str, dict]:
    """100g당(100ml당) 값이 같은 추천 상품끼리 — 상품명 표기의 다른 점 한 줄. {key: why 줄}"""
    out: dict[str, dict] = {}
    groups: dict[tuple, list[int]] = {}
    for i, p in enumerate(picks):
        unit = ("g", p["per100g"]) if p.get("per100g") else ("ml", p["per100ml"]) if p.get("per100ml") else None
        if unit:
            groups.setdefault(unit, []).append(i)
    for (_u, per), idx in groups.items():
        if len(idx) < 2:
            continue
        bits = {i: spec_bits(picks[i].get("title") or "") for i in idx}
        if len({tuple(b) for b in bits.values()}) < 2:
            continue                                    # 상품명으로는 다른 점을 알 수 없음 — 줄을 만들지 않는다
        for i in idx:
            others = "·".join(chr(0x2460 + j) for j in idx if j != i)
            mine = " · ".join(bits[i]) or "과수·크기 표기 없음"
            shown = f"{wunit(kg)}당 {won(wper(per, kg))}" if _u == "g" else f"100ml당 {won(per)}"
            out[picks[i]["key"]] = {"text": f"{others} 상품과 같은 {shown} — "
                                            f"이 상품 표기: {mine} (판매자 표기)", "basis": "mall"}
    return out


def _amount_basis(c: dict) -> str:
    """2026-12-08 GPT 검토(그래놀라 400g×3 → 1,736원/100g 을 1kg당으로 오해): 100g당 값 앞에 계산에 쓴 총중량을 밝힌다."""
    w = c.get("weight_g")
    if not w:
        return ""
    f = c.get("weight_formula")
    return f"{_weight_text(w)}" + (f"({f})" if f else "") + " 기준 "


def _weight_text(g: float) -> str:
    return f"{g / 1000:g}kg" if g >= 1000 else f"{g:g}g"


# 2026-12-08 사용자 결정(GPT 검토 15:26 '20kg 절임배추에 100g당 1,750원'): 3kg 이상끼리 견줄 때는 '1kg당'으로 보여 준다.
#   계산·순위는 그대로 100g당 값(per100g)을 쓰고, 보여 주는 단위만 바꾼다. 한 답변 안에서는 단위를 섞지 않는다.
BIG_UNIT_G = 3000


# 2026-12-09 GPT 검토(사과 품종별): 품종 칸마다 1kg당·100g당이 섞였다 — 한 화면의 여러 칸은 같은 단위로 (None 이면 칸마다 판단)
import contextvars as _cv

FORCE_KG: _cv.ContextVar = _cv.ContextVar("explain_force_kg", default=None)


def choose_in_unit(cards: list[dict], kg: bool, **kw) -> dict:
    token = FORCE_KG.set(kg)
    try:
        return choose(cards, **kw)
    finally:
        FORCE_KG.reset(token)


def kg_unit(cards: list[dict], asked: dict | None = None) -> bool:
    """견주는 상품의 중량이 모두 3kg 이상이거나, 고객이 3kg 이상을 말했으면 True (→ '1kg당')."""
    if asked and asked.get("field") == "weight_g" and (asked.get("value") or 0) >= BIG_UNIT_G:
        return True
    ws = [c["weight_g"] for c in cards if c.get("per100g") and c.get("weight_g")]
    return bool(ws) and min(ws) >= BIG_UNIT_G


def wunit(kg: bool) -> str:
    return "1kg" if kg else "100g"


def wper(per100g: int | float, kg: bool) -> int:
    return round(per100g * 10) if kg else per100g


def _name_scope(value: dict, lim: str, house: list[dict], every: list[dict], per: str) -> None:
    """2026-12-17 GPT 검토(LA갈비): 4kg 상품이 100g당 630원인데 2,990원짜리 1kg 상품에 '단가 최저'가 붙었다 —
    범위 밖에 더 싼 상품이 있으면 배지에도 범위를 적는다 (고르는 기준·순서는 그대로)."""
    if min(c[per] for c in every) < value[per]:
        value["role_label"] = f"{lim} 이하 단가 최저"


def _alt_text(c: dict, ref: dict | None, kg: bool = False) -> str:
    """'다른 선택'의 사유 (2026-11-04): 양이 다른 상품끼리 총액만 견주면 '10kg보다 56,100원 저렴'처럼 오해가 생긴다.
    둘 다 중량 표기가 있으면 100g당으로, 같은 중량이면 총액으로, 아니면 견줄 수 없다고 말한다."""
    if c.get("made_of"):                         # 2026-12-24: 케이크·키트는 크기와 구성이 달라 양으로 견주지 않는다 (bake_kind.py)
        return c["made_of"]
    if ref is None:
        return "다른 구성으로 비교해 볼 만한 후보예요"
    label = ref.get("role_label") if ref["role"] == "value" and ref.get("role_label") else ROLE_LABEL[ref["role"]]
    if use_fit.differ(c, ref):                   # 2027-01-02: 육수용과 안주용의 단가 차이는 뜻이 없다
        return f"상품명에 적힌 쓰임({'·'.join(map(use_fit.label, c['uses']))})이 {label} 상품과 달라 가격 차이는 견주지 않았어요"
    if c.get("per100g") and ref.get("per100g"):
        u, mine = wunit(kg), wper(c["per100g"], kg)
        diff = mine - wper(ref["per100g"], kg)
        if not diff:
            return f"{label} 상품과 {u}당 가격이 같아요 ({won(mine)}/{u})"
        return f"{u}당 {won(mine)}으로 {label} 상품보다 {u}당 {won(abs(diff))} {'비싸요' if diff > 0 else '저렴해요'}"
    if c.get("per100ml") and ref.get("per100ml"):
        diff = c["per100ml"] - ref["per100ml"]
        if not diff:
            return f"{label} 상품과 100ml당 가격이 같아요 ({won(c['per100ml'])}/100ml)"
        return f"100ml당 {won(c['per100ml'])}으로 {label} 상품보다 100ml당 {won(abs(diff))} {'비싸요' if diff > 0 else '저렴해요'}"
    if c.get("weight_g") and c.get("weight_g") == ref.get("weight_g"):
        diff = _basis(c) - _basis(ref)
        if diff:
            return f"같은 중량인 {label} 상품보다 {won(abs(diff))} {'비싸요' if diff > 0 else '저렴해요'}"
    # 2026-11-21: '다른 선택'이 왜 보이는지 먼저 말한다 (자리를 채운 기준 = 원래 검색 순서). 표기가 없는 쪽을 정확히 밝힌다.
    # 2026-12-06 GPT 검토: '검색 결과 앞쪽'은 추천 근거가 아니라 노출 위치 → '추가 검색 결과'로 이름만 밝힌다
    head = "추가 검색 결과"
    if not (c.get("weight_g") or c.get("volume_ml")):
        note = c.get("weight_note") or {}
        if note.get("kind") in ("bonus", "options", "yield"):     # 표기는 있는데 총량을 확정하지 못한 경우 — '표기 없음'이라 하지 않음
            return f"{head} · {note.get('label')} ({note.get('detail')}) — 양 기준 가격은 견주지 못했어요 (판매처에서 확인)"
        if said := unclear_amount(c.get("title") or ""):
            return f"{head} · 전체 양 확인 필요 — 상품명의 {said} 표기만으로는 전체 양을 알 수 없어요 (판매처에서 확인)"
        return f"{head} · 중량 미확인 — 상품명에 중량·용량 표기가 없어 양 기준 가격은 견주지 못했어요 (판매처에서 양 확인)"
    # 2026-12-10 GPT 검토: 내부 처리 설명('추가 검색 결과 · 최저가 상품에 중량이 없어') 대신 고객에게 필요한 사실만
    amount = _weight_text(c["weight_g"]) if c.get("weight_g") else _vtext(c["volume_ml"])
    who = "표시가가 가장 낮은 상품" if ref.get("role") == "lowest" else f"{label} 상품"
    return f"{amount} 구성이 확인되는 후보예요 — {who}은 중량이 없어 같은 양 기준으로 비교하지 못했어요"


# 2026-11-12 사용자 결정 — 가정 기준 양: 과일·채소·식료품은 가정에서 1~2kg 수준, 10kg 등은 식당·업소용.
#   대용량은 고객이 요청할 때만 함께 견준다. 요청이 없으면 추천(역할)에서 빼고 '다른 후보' 맨 뒤에 이유와 함께 둔다.
#   예외: 쌀·물처럼 한 번에 10~20kg 사는 품목은 기준을 따로 둔다.
BULK_G = 5000                    # 이보다 무거우면 대용량 (5kg 상자까지는 가정용으로 봄)
BULK_ML = 5000                   # 액체
BULK_EXCEPTIONS = (              # (품목 말, 중량 기준 g, 용량 기준 ml)
    (re.compile(r"(?<![가-힣])(?:쌀|백미|현미|찹쌀)(?![가-힣])|햅쌀|쌀\s*\d"), 20000, None),
    (re.compile(r"생수|먹는\s*샘물|(?<![가-힣])물(?![가-힣])|삼다수|에비앙|아이시스|백산수"), None, 24000),
    # 2026-11-13 사용자 결정(e2 사람 평가 5명 중 3명이 두 질의 모두 10kg 선택): 귤은 겨울에 상자로 산다 — 10kg 까지 가정용
    (re.compile(r"귤|밀감|만다린"), 10000, None),
    # 2026-12-10 사용자 결정(찐빵 밀가루 PDF — 곰표 2.5kg×2): 밀가루도 쌀·물처럼 한 번에 많이 산다 — 쌀과 같은 기준(20kg까지 가정용 예외,
    #   가성비 1위 범위 10kg). 쌀가루·부침가루는 이 예외가 아님
    (re.compile(r"밀가루|중력분|강력분|박력분"), 20000, None),
    # 2026-12-24 사용자 PDF('조미김 고를 때 뭘 봐야 해?'에 384개 130,490원·400개 172,500원): 김은 가벼워 1.92kg 도 가정용으로 봤다 —
    #   1kg(5g짜리 200개)을 넘으면 대용량, 가성비 1위는 그 절반인 500g 안에서
    (re.compile(r"(?<![가-힣])(?:조미|도시락|재래|파래|구운|곱창|돌|식탁|광천|양반|김밥|맛|햇)?김(?![가-힣])"), 1000, None),
)
# 김 말고도 가벼운 낱개 포장(스틱·젤리)은 무게로 대용량이 드러나지 않는다 — 200개 이상이면서 10만 원 이상인 묶음
#   (커피믹스 220개 3만 원대처럼 집에서 흔히 사는 묶음은 넣지 않으려고 둘 다 맞을 때만)
BULK_COUNT = 200
BULK_COUNT_PRICE = 100_000
# 2026-12-25 사용자('모짜렐라 치즈 찾아줘' 1번이 2.5kg 피자치즈): 치즈는 뜯으면 오래 못 두고 한 번에 조금씩 쓴다 —
#   2kg 을 넘으면 대용량, 가성비 1위는 그 절반인 1kg 안에서. 치즈가 들어간 다른 음식(치즈돈까스·치즈볼)은 원래 기준 그대로
CHEESE_BULK_G = 2000
_CHEESE_IN_FOOD = re.compile(
    r"(?:치즈|모[짜차]렐라|체다)\S{0,2}\s*(?:팝콘|스낵|와플|소스|딥|제육|불닭|닭|돈[까가]스|고로케|호떡|핫바|육포|김치|감자|옥수수|"
    r"(?:밀\s*)?키트|(?:듬뿍\s*)?(?:넣은|넣어|들어|든|들은|올린|올라|얹은|품은|뿌린))"
)
BULK_TITLE = re.compile(r"업소용|대용량|벌크|식자재|업장용|도매용|대포장")
BULK_ASK = re.compile(
    r"대용량|업소|식당|가게|매장|단체|대가족|행사|급식|도매|벌크|박스\s*단위|넉넉|많이|대량"
    # 2026-12-18 시험 PDF('회사에서 나눠 먹을 개별 포장 과자'): 나눠 줄 용도에 '가정용으로는 큰 포장'이라며 대용량을 따로 뒀다
    r"|회사|사무실|탕비실|나눠\s*(?:먹|줄|주)|개별\s*포장|낱개\s*포장"
)


# 2026-12-10 사용자 PDF('평일 저녁 반찬으로 삼배체굴'): 12월에 상품명 '여름 제철' 상품이 첫 추천이었다 —
#   상품명에 지금과 다른 계절의 '제철'을 적은 상품은 먼저 고르지 않고 다른 후보 뒤에 (판매자 표기 · 전부 그렇다면 빼지 않음).
#   '사계절'은 계절 주장이 아님. 고객이 그 계절을 말했으면('여름 제철 굴') 적용하지 않는다.
_TITLE_SEASON = re.compile(r"(?<!사)(봄|여름|가을|겨울)\s*(?:철\s*)?제철|제철\s*(봄|여름|가을|겨울)(?!\s*내내)")


# 2026-12-10 GPT 검토(삼배체굴): 하프쉘 1kg과 껍데기째 5kg(12-15미)을 100g당으로 견줘 '단가 최저'를 붙였다 — 껍데기 무게가
#   들어 있는지가 다르면 먹는 양 기준으로 같은 비교가 아니다. 굴은 손질 형태(깐 굴 · 하프쉘 · 껍데기째)가 같은 것끼리만 견준다.
_OYSTER_ASK = re.compile(r"굴(?!비|뚝|레|착|곡|러|림)")
_OYSTER_HALF = re.compile(r"하프\s*쉘|half\s*shell|반각", re.I)
_OYSTER_WHOLE = re.compile(r"각굴|석화|통굴|껍데기|껍질\s*째|\d+\s*[-~]\s*\d+\s*미|\d+\s*미\b")
_OYSTER_SHUCKED = re.compile(r"깐\s*굴|알\s*굴|생굴\s*살|굴\s*살|탈각|봉지\s*굴|굴\s*\d+\s*g")
OYSTER_FORM_LABEL = {"shucked": "깐 굴(알맹이)", "half": "하프쉘(반쪽 껍데기)", "whole": "껍데기째"}


def oyster_form(title: str) -> str | None:
    t = title or ""
    if _OYSTER_HALF.search(t):
        return "half"
    if _OYSTER_WHOLE.search(t):
        return "whole"
    if _OYSTER_SHUCKED.search(t):
        return "shucked"
    return None


# 2026-12-10 GPT 검토(삼배체굴): 상품명 '자연산 바위굴 … 삼배체굴' — 서로 맞지 않는 표기를 함께 적은 상품.
#   삼배체굴은 종묘장에서 만든 양식 굴이라 '자연산'과 함께 맞을 수 없다 → 어느 쪽도 확정하지 않고 확인 필요를 알린다.
_TITLE_CONFLICTS = (
    (re.compile(r"자연산"), re.compile(r"삼배체"), "'자연산'과 '삼배체굴'(양식 품종)이 함께 적혀 있어 어느 표기가 맞는지 판매처에서 확인이 필요해요"),
    (re.compile(r"자연산"), re.compile(r"(?<!비)양식"), "'자연산'과 '양식'이 함께 적혀 있어 생산 방식을 판매처에서 확인이 필요해요"),
)


def title_conflicts(title: str) -> list[str]:
    t = title or ""
    return [msg for a, b, msg in _TITLE_CONFLICTS if a.search(t) and b.search(t)]


def season_now(month: int | None = None) -> str:
    import datetime as _dt

    m = month or _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=9))).month
    return "봄" if m in (3, 4, 5) else "여름" if m in (6, 7, 8) else "가을" if m in (9, 10, 11) else "겨울"


def season_mismatch(title: str, ask: str = "", month: int | None = None) -> str | None:
    """상품명이 주장하는 제철 계절이 지금과 다르면 그 계절('여름'), 아니면 None."""
    m = _TITLE_SEASON.search(title or "")
    if not m:
        return None
    claimed = m.group(1) or m.group(2)
    now = season_now(month)
    if claimed == now or claimed in (ask or ""):
        return None
    return claimed


# 2026-11-13 사용자 결정 — 1위(가성비)는 가정용 양(3kg·3L 이하)에서 고른다. 3~5kg 은 '넉넉한 양' 자리.
#   고객이 양을 직접 말했거나('귤 5kg') 대용량을 찾으면 적용하지 않는다. 쌀·물은 대용량 기준의 절반.
HOUSE_G = 3000
HOUSE_ML = 3000


def _house_limits(ask: str, title: str) -> tuple[float, float]:
    for rx, g, ml in BULK_EXCEPTIONS:
        if rx.search(ask or "") or rx.search(title or ""):
            return (g or BULK_G) / 2 if g else HOUSE_G, (ml or BULK_ML) / 2 if ml else HOUSE_ML
    return (CHEESE_BULK_G / 2 if _cheese_asked(ask, title) else HOUSE_G), HOUSE_ML


# 2026-12-17 사용자 결정: 모임이거나 4명 이상이라고 말하면 '가정용 3kg 이하' 안에서만 고르지 않는다
_MANY_WORD = re.compile(r"모임|파티|회식|송년회|신년회|망년회|잔치|여럿|여러\s*명|단체")
_MANY_NUM = re.compile(r"(\d{1,3})\s*(?:~\s*(\d{1,3})\s*)?(?:명|인분|인\s*가족|인\s*기준|식구|분이|분\s*(?:드실|먹을))")
_MANY_KO = re.compile(r"(?:네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:명|식구|사람)")
MANY = 4


def many_people(ask: str) -> bool:
    t = ask or ""
    return bool(_MANY_WORD.search(t) or _MANY_KO.search(t)
                or any(int(m.group(2) or m.group(1)) >= MANY for m in _MANY_NUM.finditer(t)))


def _amount_asked(ask: str) -> bool:
    return bool(parse_weight(ask or "")["weight"] or parse_volume(ask or "")["volume"])


# 2026-11-13 사용자 결정 — '당도 표기' 자리: 판매자가 상품명에 당도 숫자(11Brix·15brix)를 적은 상품.
#   우리가 당도를 확인하거나 보장하지 않는다 — 표기가 있다는 사실만 알린다 ('선물용' 자리가 판매자 표기로 고르는 것과 같은 방식).
#   '최대·최고 15brix'는 상한 주장이라 이 자리에 넣지 않는다. '고당도'라는 말만 있는 상품은 너무 흔해(e2 과일 후보 65%) 쓰지 않는다.
_BRIX_NUM = re.compile(r"(\d{1,2}(?:\.\d)?)\s*(?:brix|브릭스|bx)(?![a-z])", re.I)
_BRIX_CAP = re.compile(r"(?:최대|최고|max|MAX|Max)\s*$")


def brix_stated(title: str) -> str | None:
    """상품명에 적힌 당도 숫자('15') — 상한 주장('최대 15brix')은 None."""
    for m in _BRIX_NUM.finditer(title or ""):
        if not _BRIX_CAP.search((title or "")[max(0, m.start() - 4):m.start()]):
            return m.group(1)
    return None


def _cheese_asked(ask: str, title: str) -> bool:
    """치즈 자체를 찾는가 — 손님 말로 판단하고, 손님 말이 없을 때만 상품명으로."""
    text = ask or title or ""
    if _CHEESE_IN_FOOD.search(text):
        return False
    return bool(_cheese_talk._CHEESE.search(text) or _cheese_talk.names_in(text))


# 2026-12-25 사용자('모짜렐라 치즈 대용량 찾아줘' 2번이 300g): 큰 포장을 콕 집어 찾은 말 — '회사에서 나눠 먹을'·'넉넉하게'(BULK_ASK)는
#   큰 포장도 괜찮다는 말이라 작은 상품을 뒤로 보내지 않는다
BIG_ASK = re.compile(r"대용량|대포장|벌크|업소용|식자재|업장용|식당용|도매용|대량|(?:식당|가게|매장|업소)에서\s*(?:쓸|쓰|사용)")
_BIG_NOT = re.compile(r"(?:대용량|대포장|벌크|업소용|식자재|대량)\S{0,2}\s*(?:말고|빼|제외|아닌|아니|싫|부담|필요\s*없|안\s|않)\S*")


def _big_pack(card: dict, ask: str) -> bool:
    """대용량을 찾을 때 먼저 볼 상품 — 대용량 기준을 넘거나, 가정용 양을 넘거나, 상품명에 대용량이라고 적혀 있다."""
    title = card.get("title") or ""
    limit_g, limit_ml = _house_limits(ask, title)
    weight, volume = card.get("weight_g") or 0, card.get("volume_ml") or 0
    # 2026-12-25 실제 사이트: 3kg 만두를 작은 포장이라고 했다 — 기준과 같은 양도 큰 포장이다. 치즈 1kg 은 집에서 흔히 사는 봉지라 아니다
    over = weight > limit_g if _cheese_asked(ask, title) else weight >= limit_g
    return bool(bulk_size(card, ask) or BULK_TITLE.search(title) or over or volume >= limit_ml)


def wants_bulk(ask: str) -> bool:
    """고객이 대용량을 찾는가 — 낱말('대용량'·'식당' …) 또는 기준보다 큰 중량·용량을 직접 말했을 때."""
    text = _BIG_NOT.sub(" ", ask or "")
    if BULK_ASK.search(text):
        return True
    w, v = parse_weight(text)["weight"], parse_volume(text)["volume"]
    limit_g, limit_ml = _bulk_limits(text, "")
    return bool((w and w > limit_g) or (v and v > limit_ml))


def _bulk_limits(ask: str, title: str) -> tuple[float, float]:
    for rx, g, ml in BULK_EXCEPTIONS:
        if rx.search(ask or "") or rx.search(title or ""):
            return (g or BULK_G), (ml or BULK_ML)
    return (CHEESE_BULK_G if _cheese_asked(ask, title) else BULK_G), BULK_ML


def bulk_size(card: dict, ask: str = "") -> str | None:
    """대용량이면 그 표기('10kg' · '업소용 표기'), 아니면 None.
    중량·용량을 알면 그 값으로만 판단한다('2kg 대용량'은 가정용 양 — 판매자 문구보다 표기 중량).  모를 때만 낱말로."""
    title = card.get("title") or ""
    limit_g, limit_ml = _bulk_limits(ask, title)
    count = card.get("unit_count") or 0
    if count >= BULK_COUNT and _basis(card) >= BULK_COUNT_PRICE:
        return f"{count:,}개"
    if card.get("weight_g"):
        return _wtext(card["weight_g"]) if card["weight_g"] > limit_g else None
    if card.get("volume_ml"):
        return _vtext(card["volume_ml"]) if card["volume_ml"] > limit_ml else None
    m = BULK_TITLE.search(title)
    if m and m[0] == "대용량":        # 2026-12-26: '대용량 4인분'은 집에서 먹는 양 — 적힌 인분이 낱말보다 정확하다
        from app.services.chat import kit_compare

        if (rng := kit_compare.serving_range(title)) and rng[1] <= 6:
            return None
    return f"{m.group(0)} 표기" if m else None


# 2026-11-21: 고객이 말한 양('사과 5kg')을 추천 이유에 반영한다 — 순서·역할은 그대로, 맞으면 말하고 없으면 없다고 말한다.
#   '3~5kg'처럼 범위이거나 '5kg 2박스'처럼 곱한 양은 고객이 말한 그대로 옮기기 어려워 쓰지 않는다.
_AMOUNT_RANGE = re.compile(r"\d\s*[~∼\-]\s*\d+(?:\.\d+)?\s*(?:kg|g|l|ml)(?![a-z])", re.I)
AMOUNT_TOLERANCE = 0.1           # 말한 양의 ±10% 안이면 '맞는 양'


_PER_UNIT = re.compile(r"\d+(?:\.\d+)?\s*(?:g|kg|ml|mL|ML|l|L|그램|키로|킬로|개|알|입)\s*(?:당|단위|기준)", re.I)


def asked_amount(ask: str) -> dict | None:
    """고객 문장의 양 — {"field": "weight_g"|"volume_ml", "value": n, "text": "5kg"} 또는 None."""
    # 2026-12-07 GPT 검토: '100g당 가격으로 비교해서'의 100g은 비교 단위지 사려는 양이 아니다 ('100g 상품이 없어요'라고 했다)
    text = _PER_UNIT.sub(" ", _KG_WORD.sub("kg", ask or ""))         # '포기김치 3키로'에 5kg을 1번으로 권했다 (2026-12-30)
    if _AMOUNT_RANGE.search(text):
        return None
    w = parse_weight(text, words=False)
    if w["weight"] and w["kind"] == "single":
        return {"field": "weight_g", "value": w["weight"], "text": _wtext(w["weight"])}
    v = parse_volume(text)
    if v["volume"] and v["kind"] == "single":
        return {"field": "volume_ml", "value": v["volume"], "text": _vtext(v["volume"])}
    return None


def amount_fits(card: dict, asked: dict | None) -> bool:
    have = card.get(asked["field"]) if asked else None
    return bool(have and abs(have - asked["value"]) <= asked["value"] * AMOUNT_TOLERANCE)


def amount_far(card: dict, asked: dict | None) -> bool:
    """말한 양과 크게 다른가 — 절반이 안 되거나 1.5배를 넘는다. 양을 모르면 다르다고 하지 않는다."""
    have = card.get(asked["field"]) if asked else None
    return bool(have and not asked["value"] * 0.5 <= have <= asked["value"] * 1.5)


def amount_miss_note(miss: dict | None) -> str | None:
    if not miss:
        return None
    text = f"말씀하신 {miss['asked']} 상품은 추천 후보에 없어요"
    if miss.get("in_others"):
        text += f" · 다른 후보 중 {miss['asked']} 상품이 {miss['in_others']}개 있어요"
    if miss.get("nearest"):
        text += f" · 추천 후보 중 가장 가까운 양: {miss['nearest']}"
    return text + " (양은 상품명 표기 기준)"


# 2026-12-02 (사용자): 판매처 API 점검에 나온 상품명 '제철 제주 방어 대방어 특대방어 필렛, 1개, 제주대방어 5Kg 한마리'를
# 대화에 그대로 넣었는데 그 상품이 나오지 않았다 — 상품명 속 '5Kg'를 손님이 말한 양으로 읽어 '말씀하신 5kg 상품은
# 추천 후보에 없어요'라고 하고, 같은 상품을 '대용량'으로 맨 뒤로 보냈다. 상품명을 그대로 넣으면 그 상품을 맨 앞에.
_TITLE_TAG = re.compile(r"\[[^\]]*\]")
EXACT_MIN_CHARS = 8           # 너무 짧은 말('사과')은 상품명 일치로 보지 않는다
EXACT_COVER = 0.8             # 한쪽이 다른 쪽을 품을 때 길이 비율 (쿠팡 옵션 꼬리·띄어쓰기 차이 허용)


def title_key(text: str) -> str:
    """상품명 비교용 — [태그] 떼고, 글자·숫자만, 소문자."""
    return re.sub(r"[^가-힣a-z0-9]", "", _TITLE_TAG.sub(" ", text or "").lower())


def exact_title(ask: str, title: str) -> bool:
    """고객 문장이 이 상품명과 같은가 (붙여 넣은 상품명). 한쪽이 다른 쪽을 80% 이상 길이로 품으면 같다고 본다."""
    a, b = title_key(ask), title_key(title)
    if len(a) < EXACT_MIN_CHARS or len(b) < EXACT_MIN_CHARS:
        return False
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return short in long_ and len(short) >= EXACT_COVER * len(long_)


_ASKING = re.compile(r"[?？]|추천|알려|골라|비교|찾아|보여|어때|해\s*줘|할까")
_OPTION_TAIL = re.compile(r",\s*\d+\s*(?:개|팩|봉|박스|세트|입|병|캔|kg|g)\b", re.I)


_QTY_PART = re.compile(r"^\d+\s*(?:개|팩|봉|박스|세트|입|병|캔)$")


def title_parts(ask: str) -> tuple[str, str]:
    """붙여 넣은 상품명 → (상품 이름, 옵션). '[태그] 이름, 1개, 제주대방어 5Kg 한마리' → ('이름', '제주대방어 5Kg 한마리').
    쿠팡 상품명은 '이름, 수량, 옵션' 꼴이 많다 (2026-12-02: 같은 상품 번호의 옵션이 검색마다 다르게·짧은 이름으로 온다)."""
    t = _TITLE_TAG.sub(" ", ask or "")
    parts = [p.strip() for p in t.split(",")]
    base = re.sub(r"\s+", " ", parts[0]).strip()
    option = ", ".join(p for p in parts[1:] if p and not _QTY_PART.match(p))
    return base, option


def title_match(ask: str, title: str) -> int:
    """0 = 다른 상품, 2 = 상품명(옵션까지) 같음, 1 = 쉼표 앞 상품 이름이 같음 (같은 상품의 다른 옵션일 수 있음)."""
    if exact_title(ask, title):
        return 2
    base, option = title_parts(ask)
    if option and exact_title(base, title):
        return 1
    return 0


def pasted_title(ask: str) -> bool:
    """쇼핑몰 상품명을 붙여 넣은 꼴인가 — [태그] 또는 쉼표 옵션('…, 1개, …'). 질문 말투면 아님.
    이때만 상품명 전체로 한 번 더 찾는다 (쿠팡 호출이 늘지 않게 좁게)."""
    t = (ask or "").strip()
    return not _ASKING.search(t) and bool(_TITLE_TAG.search(t) or _OPTION_TAIL.search(t))


def looks_like_title(ask: str) -> bool:
    """상품명처럼 보이는가 — 붙여 넣은 꼴이거나, 질문 말투 없이 아주 긴 이름 (같은 상품 찾기에만 씀, 다시 찾기 아님)."""
    t = (ask or "").strip()
    return pasted_title(t) or (not _ASKING.search(t) and len(title_key(t)) >= 24)


MEAT_ASK = re.compile(r"스테이크|소고기|쇠고기|한우|육우|와규|돼지고기|한돈|삼겹|목살|등심|안심|채끝|살치살|부채살|갈비|양고기|램|"
                      r"양갈비|토마호크|립아이|티본")
MEAT_PROCESSED = re.compile(r"밀키트|직화|함박|떡갈비|완제품|조리\s*(?:된|완료)|데우기만|전자레인지|\S+맛\b|커리|훈제|너겟|패티|미트볼")


COMBO_DESSERT = re.compile(r"인절미|모찌|찹쌀떡|탕후루|크레페|타르트|설기|경단|화과자")
COMBO_FRUIT = re.compile(r"딸기|샤인머스캣|청포도|귤|감귤|키위|블루베리|망고|무화과|밤")
COMBO_SNACK = re.compile(r"과자|스낵|쿠키|크런치|칩스?|젤리|사탕|캔디|빼빼로|웨하스")
# 2026-12-08 GPT 검토(통밀 주머니빵): 상품명에 '통밀' 표기가 없는 피타브레드가 단가 최저로 1위 — 고객이 말한 원재료·제조
#   조건은 가격보다 먼저 본다. 조건 표기가 있는 상품이 하나라도 있으면, 표기 없는 상품은 '조건 확인 필요'로 다른 후보 뒤에.
#   (모두 표기가 없으면 거르지 않는다 — 상품명에 안 적었을 뿐일 수 있음)
# 2026-12-30: '무염버터'에 가염버터가 섞였다 — 무염·저염 같은 말과 같은 뜻·반대 표기는 label_mark.py
REQUIRED_ATTR = re.compile(label_mark.ASK + r"|통밀|호밀|현미|귀리|통곡물|유기농|무농약|무설탕|무가당|저당|글루텐\s*프리|비건|무첨가|무항생제")
# 냉동이 보관 상태일 뿐인 품목 — 빵·떡·만두처럼 냉동으로도 흔히 파는 가공식품은 냉동이라는 이유로 따로 나누지 않는다
KEEP_FROZEN_ASK = re.compile(r"빵|브레드|피타|베이글|또띠아|토르티야|난\b|떡|만두|피자|케이크|케익|바움쿠헨|티라미수|와플|크루아상|스콘|머핀|"
                             r"도넛|파이|번\b|바게트|치아바타|포카치아")


# 2026-12-08 GPT 검토(머랭롤): '머랭롤 추천해줘'에 머랭쿠키만 — 같은 재료 말('머랭')에 제품 형태가 다르면 다른 상품이다.
#   찾은 말이 '재료 + 형태'('머랭롤'·'소금빵'·'치즈케이크')이고, 상품명에 같은 재료의 **다른 형태**('머랭쿠키')만 있으면 다른 종류.
FORMS = ("롤케이크", "롤케익", "케이크", "케익", "쿠키", "타르트", "파이", "마카롱", "크래커", "푸딩", "무스", "젤리",
         "스콘", "머핀", "와플", "도넛", "브레드", "식빵", "빵", "롤", "칩", "스틱", "바")
_FORM_RE = re.compile(r"([가-힣]{2,6}?)(" + "|".join(FORMS) + r")(?![가-힣])")
_FORM_SAME = {"롤": ("롤",), "롤케이크": ("롤",), "롤케익": ("롤",), "케이크": ("케이크", "케익"), "케익": ("케이크", "케익"),
              "브레드": ("브레드", "빵"), "식빵": ("식빵", "빵"), "빵": ("빵", "브레드")}


def wa(word: str) -> str:
    """받침에 맞는 '와/과' ('머랭롤과' · '쿠키와')."""
    ch = (word or " ")[-1]
    return "과" if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else "와"


def asked_form(ask: str) -> tuple[str, str] | None:
    """'머랭롤 추천해줘' → ('머랭', '롤'). 형태 말이 없으면 None."""
    for tok in re.findall(r"[가-힣]+", ask or ""):
        if m := _FORM_RE.fullmatch(tok):
            return m.group(1), m.group(2)
    return None


def form_mismatch(title: str, stem: str, form: str) -> str | None:
    """상품명이 같은 재료의 다른 형태면 그 이름('머랭쿠키'), 아니면 None (형태를 알 수 없으면 None)."""
    flat = re.sub(r"\s+", "", title or "")
    if stem not in flat or any(f in flat for f in _FORM_SAME.get(form, (form,))):
        return None
    for f in FORMS:
        if f != form and re.search(re.escape(stem) + r"\S{0,2}?" + re.escape(f), flat) and f not in _FORM_SAME.get(form, ()):
            return stem + f
    return None


def required_attrs(ask: str) -> list[str]:
    flat = re.sub(r"\s+", "", ask or "")
    found = [re.sub(r"\s+", "", m.group(0)) for s in (flat, ask or "") for m in REQUIRED_ATTR.finditer(s)]
    return label_mark.wanted(list(dict.fromkeys(found)), ask)


def choose(cards: list[dict], *, budget: dict | None = None, ask: str = "", by_name: bool = True) -> dict:
    """역할별로 고르고 사유를 단다. by_name=False 면 ask 가 검색어라 이름이 같아도 '찾으신 상품'으로 보지 않는다.

    Returns {"picks": [...], "others": [...], "pool": n, "total": n, "budget_miss": bool}
    """
    cards = [{k: v for k, v in c.items() if k not in ("over_budget", "small", "twin")}
             if c.get("over_budget") or c.get("small") or c.get("twin") else c
             for c in cards]                 # 예산·찾는 크기가 바뀌면 다시 본다
    priced = [c for c in cards if (c.get("price") or 0) > 0]
    # 2026-12-02: 고객이 붙여 넣은 상품명과 같은 상품 — 예산·대용량·흠과 거르기 없이 맨 앞 '찾으신 상품'.
    # 옵션까지 같은 상품이 없으면 쉼표 앞 상품 이름이 같은 상품(같은 상품의 다른 옵션 — 쿠팡은 검색마다 다른 옵션을 준다)
    levels = {c["key"]: title_match(ask, c.get("title") or "") if by_name else 0 for c in priced}
    best_level = max(levels.values() or [0])
    exact = [c for c in priced if best_level and levels[c["key"]] == best_level][:1]
    exact_option = title_parts(ask)[1] if best_level == 1 else ""
    if exact:
        priced = [c for c in priced if c["key"] != exact[0]["key"]]
        ask = ""            # 상품명 속 중량('5Kg')·'선물세트'는 고객이 말한 조건이 아니다 — 양·선물 판단에 쓰지 않음
    pool = [c for c in priced if fits(_basis(c), budget)]
    budget_miss = bool(budget and not budget.get("none") and priced and not pool)
    if budget_miss:          # 예산 안에 없으면: 예산에 가까운(싼) 순으로, 그렇다고 말한다
        pool = sorted(priced, key=_basis)
    # 굴: 손질 형태가 다른 상품끼리는 100g당 값을 견주지 않는다 — 가장 많은 형태(같으면 깐 굴 > 하프쉘 > 껍데기째)만 견줌
    form_off: dict[str, str] = {}
    if _OYSTER_ASK.search(ask or ""):
        forms = {c["key"]: oyster_form(c.get("title") or "") for c in pool if c.get("per100g")}
        kinds = [f for f in forms.values() if f]
        if len(set(kinds)) > 1 or (kinds and len(kinds) < len(forms)):
            order = {"shucked": 0, "half": 1, "whole": 2}
            main = min(set(kinds), key=lambda f: (-kinds.count(f), order[f]))
            for c in pool:
                f = forms.get(c["key"], "skip")
                if f != "skip" and f != main:
                    form_off[c["key"]] = OYSTER_FORM_LABEL.get(f, "손질 형태 미확인")
            for c in priced:                      # 대용량으로 뒤에 둔 후보도 같은 값을 보이게 (카드 자체를 고침)
                if c["key"] in form_off:
                    c.update(per100g=None, oyster_form_note=form_off[c["key"]])
    # 2026-11-12: 대용량은 요청할 때만 — 가정용 후보가 하나라도 있으면 대용량은 고르지 않는다
    bulk_keys: dict[str, str] = {}
    bulk_kept: dict[str, str] = {}      # 2026-12-10 GPT 검토(부침가루 1kg×10): 같이 견주게 둔 대용량도 큰 포장이라고는 밝힌다
    bulk_ok = wants_bulk(ask)
    if not bulk_ok:
        bulk_keys = {c["key"]: s for c in pool if (s := bulk_size(c, ask))}
        # 2026-12-08 GPT 검토(단감): 남는 후보가 모두 중량 미확인이면 '소포장'이라고 볼 근거가 없다 — 그때는 대용량을
        # 뒤로 빼지 않고 같이 견준다 ('중량 미확인'을 '소용량'으로 취급하지 않음)
        # 2026-12-12 사용자 결정(화면 개편 ②): 대용량이 몇 개뿐이면 '대용량 보기'로 따로 접는다 — 다른 후보의 양을 몰라도
        #   (남는 후보를 '소포장'이라고 부르지는 않는다). 대용량이 절반 이상이면(절임배추 20kg처럼 그 크기가 보통) 예전처럼 함께 견준다
        rest_known = any(c.get("weight_g") or c.get("volume_ml") for c in pool if c["key"] not in bulk_keys)
        few = len(bulk_keys) * 2 < len(pool)
        # 2026-12-13 GPT 검토: '업소용' 표기 대용량(식용유 18L)은 후보가 적어도 가정용 추천과 섞지 않는다
        few = few or all(re.search(r"업소용|식당용|영업용", c.get("title") or "") for c in pool if c["key"] in bulk_keys)
        if bulk_keys and len(bulk_keys) < len(pool) and (rest_known or few):
            pool = [c for c in pool if c["key"] not in bulk_keys]
        else:
            bulk_kept = dict(bulk_keys) if len(bulk_keys) < len(pool) else {}
            bulk_keys = {}   # 전부 대용량이면 빼지 않는다 (보여 줄 것이 없어지지 않게)
    # 2026-11-13 (e2 사람 평가 '부모님 선물 사과'): 선물을 찾는데 '못난이 사과'가 가성비 1위였다 —
    # 선물 질의에서는 흠과·못난이 표기(판매자 표기) 상품을 고르지 않고 다른 후보 뒤에 둔다. 전부 그렇다면 빼지 않는다.
    blemish_keys: set[str] = set()
    if _GIFT_ASK.search(ask or ""):
        blemish_keys = {c["key"] for c in pool if _BLEMISH.search(c.get("title") or "")}
        if blemish_keys and len(blemish_keys) < len(pool):
            pool = [c for c in pool if c["key"] not in blemish_keys]
        else:
            blemish_keys = set()
    # 2026-12-04 사용자: '필렛'을 찾는데 썰어 파는 상품이 먼저 골라졌다 — 필렛 검색에서는 상품명에 썬 회 표시가 있는
    # 상품을 고르지 않고 다른 후보 뒤에 둔다(chat/fillet.py). 전부 그렇다면 빼지 않는다.
    sliced_keys: set[str] = set()
    if _fillet.FILLET_Q.search(ask or ""):
        sliced_keys = {c["key"] for c in pool if c.get("sliced") or _fillet.is_sliced(c.get("title") or "")}
        if sliced_keys and len(sliced_keys) < len(pool):
            pool = [c for c in pool if c["key"] not in sliced_keys]
        else:
            sliced_keys = set()
    # 2026-12-07 GPT 검토(크리스마스 스테이크): 밀키트·직화 조리·양념 맛 제품이 직접 굽는 원육 스테이크와 같은 추천 목록에 섞였다 —
    # 고기를 찾는데 가공·조리 제품을 찾지 않았으면 원육을 먼저 고르고 가공 제품은 다른 후보 뒤에 (전부 가공이면 빼지 않음)
    processed_keys: set[str] = set()
    if MEAT_ASK.search(ask or "") and not MEAT_PROCESSED.search(ask or ""):
        processed_keys = {c["key"] for c in pool if MEAT_PROCESSED.search(c.get("title") or "")}
        if processed_keys and len(processed_keys) < len(pool):
            pool = [c for c in pool if c["key"] not in processed_keys]
        else:
            processed_keys = set()
    # 2026-12-07 GPT 검토: '인절미 딸기' 검색에 딸기설기·쑥 인절미·딸기 크레페 과자가 섞였다 — 디저트 이름과 과일을 함께 찾으면
    # 상품명에 둘 다 있는 상품을 먼저 고르고, 한쪽만 있거나 과자·스낵이면 다른 후보 뒤에 (전부 그렇다면 빼지 않음)
    combo_keys: dict[str, str] = {}
    if (dm := COMBO_DESSERT.search(ask or "")) and (fm := COMBO_FRUIT.search(ask or "")) and not COMBO_SNACK.search(ask or ""):
        for c in pool:
            flat = re.sub(r"\s+", "", c.get("title") or "")
            if COMBO_SNACK.search(flat):
                combo_keys[c["key"]] = f"상품명에 과자·스낵 표시가 있어요 — {fm.group(0)} {dm.group(0)} 떡과는 다른 제품일 수 있어요"
            elif dm.group(0) not in flat or fm.group(0) not in flat:
                miss = dm.group(0) if dm.group(0) not in flat else fm.group(0)
                combo_keys[c["key"]] = f"상품명에 '{miss}' 표기가 없어요 — 찾으신 {fm.group(0)} {dm.group(0)}와 다른 제품일 수 있어요"
        if combo_keys and len(combo_keys) < len(pool):
            pool = [c for c in pool if c["key"] not in combo_keys]
        else:
            combo_keys = {}
    # 2026-12-24: 가공품·다른 부위·다른 보관 상태(as_asked.mark)는 맞는 상품이 있으면 뒤에 — 단가가 싸도 1번이 아니다
    off_keys = {c["key"]: c["off_ask"] for c in pool if c.get("off_ask")}
    if off_keys and len(off_keys) < len(pool):
        pool = [c for c in pool if c["key"] not in off_keys]
    season_keys: dict[str, str] = {}
    for c in pool:
        if claimed := season_mismatch(c.get("title") or "", ask):
            season_keys[c["key"]] = claimed
    if season_keys and len(season_keys) < len(pool):
        pool = [c for c in pool if c["key"] not in season_keys]
    else:
        season_keys = {}
    attr_keys: dict[str, str] = {}
    attr_none = None
    if attrs := required_attrs(ask):
        for c in pool:
            if miss := label_mark.missing(attrs, c.get("title")):
                said = "·".join(miss)
                attr_keys[c["key"]] = (f"상품명에 '{said}' 표기가 없어 찾으신 조건({said})에 맞는지 확인하지 못했어요 — "
                                       "판매처에서 원재료를 확인해 보세요 (상품명 표기 기준)")
        if attr_keys and len(attr_keys) < len(pool):
            pool = [c for c in pool if c["key"] not in attr_keys]
        else:
            if attr_keys:       # 2026-12-24: 추천한 상품 어디에도 그 표기가 없으면 없다고 말한다 (화면 안내)
                attr_none = "·".join(a for a in attrs if not any(label_mark.has(a, c.get("title")) for c in pool)) or None
            attr_keys = {}
    form_keys: dict[str, str] = {}
    form_miss = None
    if fm_ := asked_form(ask):
        stem, form = fm_
        form_keys = {c["key"]: other for c in pool if (other := form_mismatch(c.get("title") or "", stem, form))}
        if form_keys and len(form_keys) < len(pool):
            pool = [c for c in pool if c["key"] not in form_keys]
        elif form_keys:
            # 모두 다른 형태 — 후보는 남기되(고객이 볼 수 있게) 찾은 상품이 아니라고 화면에서 먼저 밝힌다
            form_miss = {"asked": stem + form, "found": sorted(set(form_keys.values()))}
            form_keys = {}
    # 2026-12-25 사용자: 대용량을 찾으면 큰 포장끼리 먼저 견준다 — 큰 포장이 하나도 없으면 빼지 않는다
    small_keys: set[str] = set()
    big_ask = bool(BIG_ASK.search(_BIG_NOT.sub(" ", ask or "")))
    if big_ask:
        small_keys = {c["key"] for c in pool if not _big_pack(c, ask)}
        if len(small_keys) < len(pool):
            pool = [c for c in pool if c["key"] not in small_keys]
        else:
            small_keys = set()
    # 2026-12-26 사용자 PDF(밀푀유나베): 인분 표기만 다른 같은 값·같은 무게 상품이 ①과 ③을 차지했다 (commerce/near_same.py)
    from app.services.commerce import near_same

    twin_of = near_same.twins([*exact, *pool])
    pool = [c for c in pool if c["key"] not in twin_of]
    # 2026-12-08 GPT 검토: '후보 4개 중 2개' 와 '후보 3개 중 최저'가 어긋나 보였다 — 조건으로 좁힌 범위를 밝힌다
    attr_said = "·".join("저당·제로·무설탕" if a == "저당" else a for a in attrs)     # 이름에 '제로'만 적힌 것을 '저당' 표기라고 말하지 않는다
    scope = f"'{attr_said}' 표기가 있는 " if attr_keys else ""
    n = len(pool)
    picks: list[dict] = []

    def take(card, role, text, basis):
        card = dict(card, role=role, role_label=ROLE_LABEL[role], why=[{"text": text, "basis": basis}])
        picks.append(card)
        return card

    if exact and not exact_option:
        take(exact[0], "exact", "입력하신 상품명과 같은 상품이에요 (상품명 기준)", "you")
    elif exact:
        take(exact[0], "exact", f"입력하신 상품과 같은 이름의 상품이에요 — '{exact_option}' 옵션은 판매처 페이지에서 "
                                "골라 주세요 (보이는 가격은 다른 옵션일 수 있어요)", "you")

    def free_(c):
        return all(p["key"] != c["key"] for p in picks)

    # 1) 가성비 — 100g당 비교가 가능한 후보가 2개 이상일 때만 '가성비'라고 부른다
    # p45: 가격 비교 금지 카드는 가성비·넉넉한 양·개당 비교에서 뺀다 (값이 남아 있어도)
    weighed = [c for c in pool if c.get("per100g") and not c.get("price_compare_blocked")]
    kg = FORCE_KG.get() if FORCE_KG.get() is not None else kg_unit(weighed, asked_amount(ask))
    U = wunit(kg)
    counted = [c for c in pool if c.get("per_unit") and not c.get("price_compare_blocked")]
    # 2026-11-13 (e2 사람 평가 '우유'): 180ml 18개와 1L 묶음을 개당 가격으로 견주면 작은 것이 늘 '가성비'가 된다 —
    # 한 개 크기가 서로 다르거나, 크기를 아는 상품과 모르는 상품이 섞이면 개당 비교를 하지 않는다
    known = [round(a / c["unit_count"]) for c in counted
             if c.get("unit_count") and (a := c.get("weight_g") or c.get("volume_ml"))]
    if known and (len(set(known)) > 1 or len(known) < len(counted)):
        counted = []
    # 2026-11-12: 액체는 100ml당 — 중량 비교가 안 될 때만, 용량끼리만 견준다 (g 와 ml 를 섞지 않음)
    volumed = [c for c in pool if c.get("per100ml") and not c.get("price_compare_blocked")]
    value = None
    big_known = False
    # 2026-11-13: 가정용 양 안에서 먼저 견준다 (후보가 2개 이상일 때만 — 아니면 전체)
    # 선물은 집에서 먹을 양이 아니다 — 선물 질의에는 가정용 양 기준을 쓰지 않는다 (d6: '부모님 선물 망고'의 선물용 자리가 사라졌다)
    many = not bulk_ok and many_people(ask)
    band = not bulk_ok and not many and not _amount_asked(ask) and not _GIFT_ASK.search(ask or "")
    house_w = [c for c in weighed if c["weight_g"] <= _house_limits(ask, c.get("title"))[0]] if band else []
    house_v = [c for c in volumed if c["volume_ml"] <= _house_limits(ask, c.get("title"))[1]] if band else []
    if len(house_w) >= 2 and len(house_w) < len(weighed):   # 가정용 양 밖 후보가 있을 때만 범위를 나눠 말한다
        lim = _wtext(max(_house_limits(ask, c.get("title"))[0] for c in house_w))
        best = min(house_w, key=lambda c: c["per100g"])
        value = take(best, "value", f"가정용 양({lim} 이하) 후보 {len(house_w)}개 중 {U}당 가장 저렴해요 "
                                    f"({_amount_basis(best)}{won(wper(best['per100g'], kg))}/{U})", "calc")
        _name_scope(value, lim, house_w, weighed, "per100g")
    elif len(weighed) >= 2:
        best = min(weighed, key=lambda c: c["per100g"])
        if len(house_w) == 1 and house_w[0]["key"] != best["key"]:
            # 가정용 양 상품이 하나뿐 — 그 상품을 먼저 보이고, 가성비(전체 100g당 최저)는 그다음
            h = house_w[0]
            take(h, "house", f"가정용 양({_wtext(_house_limits(ask, h.get('title'))[0])} 이하) 후보예요 "
                             f"({_wtext(h['weight_g'])}, {U}당 {won(wper(h['per100g'], kg))})", "calc")
        value = take(best, "value", f"{scope}후보 {len(weighed)}개 중 {U}당 가장 저렴해요 "
                                    f"({_amount_basis(best)}{won(wper(best['per100g'], kg))}/{U})",
                     "calc")
        if many and best["weight_g"] > _house_limits(ask, best.get("title"))[0]:
            value["why"].append({"text": f"여럿이 드신다고 하셔서 {_wtext(_house_limits(ask, best.get('title'))[0])} 넘는 포장도 함께 견줬어요", "basis": "you"})
            rest = [c["per100g"] for c in weighed if c["key"] != best["key"]]
            if best["per100g"] * 2 < min(rest):
                # 범위를 풀면 묶음 표기가 헷갈리는 상품('400g * 10팩' 25,200원)이 맨 앞에 설 수 있다 — 값이 맞는지 확인하게
                value["why"].append({"text": f"{U}당 가격이 다른 후보의 절반도 안 돼요 — 적힌 구성 전체의 가격인지 판매처에서 꼭 확인해 주세요",
                                     "basis": "note"})
    elif len(house_v) >= 2 and len(house_v) < len(volumed):
        lim = _vtext(max(_house_limits(ask, c.get("title"))[1] for c in house_v))
        best = min(house_v, key=lambda c: c["per100ml"])
        value = take(best, "value", f"가정용 양({lim} 이하) 후보 {len(house_v)}개 중 100ml당 가장 저렴해요 "
                                    f"({won(best['per100ml'])}/100ml)", "calc")
        _name_scope(value, lim, house_v, volumed, "per100ml")
    elif len(volumed) >= 2:
        best = min(volumed, key=lambda c: c["per100ml"])
        value = take(best, "value", f"후보 {len(volumed)}개 중 100ml당 가장 저렴해요 ({won(best['per100ml'])}/100ml)", "calc")
    elif len(counted) >= 2:
        best = min(counted, key=lambda c: c["per_unit"])
        value = take(best, "value", f"후보 {len(counted)}개 중 개당 가격이 가장 낮아요 (개당 {won(best['per_unit'])})", "calc")
    elif big_ask and weighed and not (min(pool, key=_basis).get("weight_g") or min(pool, key=_basis).get("volume_ml")):
        # 2026-12-25 실제 사이트: 중량이 안 적힌 '(대용량)' 치즈가 2.5kg 보다 앞에 섰다 — 얼마나 큰지 아는 상품을 먼저
        best = weighed[0]
        big_known = True
        value = take(best, "ample", f"큰 포장 후보 {n}개 중 상품명에서 중량을 확인한 상품이에요 "
                                    f"({_weight_text(best['weight_g'])}, {U}당 {won(wper(best['per100g'], kg))})", "calc")
    elif pool:
        best = min(pool, key=_basis)
        sized = bool(best.get("weight_g") or best.get("volume_ml"))
        # 2026-12-26 사용자(양갈비): 용량이 없는 19,900원이 800g 28,900원보다 앞에 섰다 — 양을 아는 후보가 하나뿐이면 그 상품을 먼저.
        #   값이 두 배가 넘으면(선물세트 등) 앞세우지 않는다. 같은 g·ml 후보가 둘 이상이면 위에서 이미 견줬다
        known = [*house_w, *house_v]
        if not sized and not budget_miss and len(known) == 1 and _basis(known[0]) <= _basis(best) * KNOWN_FIRST_MAX:
            h = known[0]
            per = (f"{_wtext(h['weight_g'])}, {U}당 {won(wper(h['per100g'], kg))}" if h.get("per100g") else
                   f"{_vtext(h['volume_ml'])}, 100ml당 {won(h['per100ml'])}")
            take(h, "house", f"상품명에서 용량을 확인한 후보라 먼저 보여 드려요 ({per})", "calc")
        no_size = _no_size(best)
        # 2026-12-12 GPT 검토(화면 개편 ②): 용량을 모르는 상품을 '최저'로 앞세우지 않는다 — 표시 가격 · 용량 미확인
        value = take(best, "lowest", (f"{scope}후보 {n}개 중 표시 상품가가 가장 낮아요" if sized else
                                      f"{scope}후보 {n}개 중 표시 상품가만 가장 낮아요 — {no_size} 더 경제적인지는 "
                                      "비교하지 못했어요 (양·구성은 판매처에서 확인)")
                     if n > 1 else "조건에 맞는 후보가 이 상품 하나예요", "calc")
        if n > 1 and not sized:   # 2026-12-22: 카드엔 짧게(용량 미확인 칩이 바로 위에 있음), 긴 까닭은 '근거 보기' 안에
            value["why"][0]["short"] = f"{scope}후보 {n}개 중 표시 상품가만 가장 낮아요"
        if n == 1:   # 2026-12-09 GPT 검토: 후보가 하나뿐인데 '상품가 최저'는 견준 것처럼 보인다
            value["role_label"] = "확인된 판매가"
        elif sized or best.get("made_of"):
            value["role_label"] = "표시가 최저"
        if best.get("made_of"):
            value["why"] = [*([dict(value["why"][0], text=f"{scope}후보 {n}개 중 표시 상품가가 가장 낮아요. 크기와 구성은 서로 달라요")] if n > 1 else []),
                            {"text": best["made_of"], "basis": "mall"}]
            value["why"][0].pop("short", None)

    if value and value["role"] == "value" and (value.get("shipping_status") or "unknown") == "unknown":
        # 2026-12-26: 배송비를 모르는 상품이 무료배송 상품을 단가로 이겼으면 — 순서가 바뀔 수 있다고 그 자리에서 밝힌다
        rivals = weighed if value.get("per100g") else volumed if value.get("per100ml") else counted
        if any(c.get("shipping_status") == "free_label" for c in rivals if c["key"] != value["key"]):
            value["why"].append({"text": "배송비를 빼고 견준 값이에요. 이 상품은 배송비를 확인하지 못해, 더하면 순서가 바뀔 수 있어요", "basis": "note"})

    # 1-2) 당도 표기 — 판매자가 당도 숫자를 적은 상품 (가정용 양 안에서 먼저, 100g당 → 가격 순)
    sweet = [c for c in pool if free_(c) and brix_stated(c.get("title") or "")]
    if band:
        in_house = [c for c in sweet if not c.get("weight_g") or c["weight_g"] <= _house_limits(ask, c.get("title"))[0]]
        sweet = in_house or sweet
    if sweet:
        best = min(sweet, key=lambda c: (c.get("per100g") is None, c.get("per100g") or 0, _basis(c)))
        take(best, "sweet", f"판매자가 당도 {brix_stated(best['title'])}brix라고 적은 상품이에요 (판매자 주장)", "mall")

    # 2) 빠른 배송 — 판매처의 '로켓배송' 표시 (도착일 약속은 아님)
    rockets = [c for c in pool if c.get("rocket") and free_(c)]
    # 2026-12-08 GPT 검토(절임배추 20kg): 말한 양을 확인하지 못한 로켓 상품이 '빠른 배송' 추천 자리에 — 양을 말했으면
    #   그 양인지 상품명으로 확인되는 로켓 상품만 (모르면 다른 후보에 '중량 확인 필요'로 남는다)
    asked_early = asked_amount(ask)
    if asked_early:
        rockets = [c for c in rockets if amount_fits(c, asked_early)]
    if rockets:
        best = min(rockets, key=_basis)
        all_rockets = [c for c in pool if c.get("rocket")]
        # 2026-12-07 GPT 검토: 더 싼 로켓 상품(①)이 이미 다른 이유로 뽑혔는데 '로켓배송 중 가장 저렴해요'라고 했다 — 전체에서 최저일 때만
        cheapest = len(all_rockets) > 1 and min(all_rockets, key=_basis)["key"] == best["key"]
        # 2026-12-24: 배지는 '로켓프레시'인데 설명은 '로켓배송'이었다
        mark = "로켓프레시" if "로켓프레시" in (best.get("title") or "") else "로켓배송"
        # 2026-12-26: '로켓배송 중 가장 저렴'일 때는 여전히 배지(로켓프레시)와 달랐다 — 그 상품의 표시와, 견준 범위를 나눠 말한다
        low = " 중 가장 저렴해요" if mark == "로켓배송" else "이고, 로켓 표시가 있는 상품 중 가장 저렴해요"
        take(best, "fast", f"쿠팡이 {mark}{'로' if mark == '로켓프레시' else '으로'} 표시한 상품" + (low if cheapest else "이에요"), "mall")

    # 3) 넉넉한 양
    if value and value.get("weight_g"):
        bigger = [c for c in weighed if free_(c) and c["weight_g"] >= value["weight_g"] * 1.3]
        if bigger:
            best = max(bigger, key=lambda c: (c["weight_g"], -c["per100g"]))
            # 2026-12-08 GPT 검토: '가장 많다'는 견준 후보 안에서 — 범위를 밝힌다
            take(best, "ample", f"{scope}중량을 견준 후보 {len(weighed)}개 중 양이 가장 많아요 ({_weight_text(best['weight_g'])}, "
                                f"{U}당 {won(wper(best['per100g'], kg))})", "calc")
    elif value and value.get("volume_ml") and value.get("per100ml"):
        bigger = [c for c in volumed if free_(c) and c["volume_ml"] >= value["volume_ml"] * 1.3]
        if bigger:
            best = max(bigger, key=lambda c: (c["volume_ml"], -c["per100ml"]))
            take(best, "ample", f"후보 중 양이 가장 많아요 ({_vtext(best['volume_ml'])}, 100ml당 {won(best['per100ml'])})", "calc")

    # 4) 선물용 — 고객이 선물을 찾을 때만, 판매자 표기임을 밝힌다
    if _GIFT_ASK.search(ask or ""):
        gifts = [c for c in pool if free_(c) and _GIFT_TITLE.search(c.get("title") or "")]
        if gifts:
            best = min(gifts, key=_basis)
            take(best, "gift", "상품명에 선물용·세트 표기가 있어요 (판매자 표기)", "mall")

    # 5) 남은 자리 — 원래 검색 순서대로
    # 2026-12-06 사용자 결정(GPT 검토): 1위를 100g당(100ml당)으로 골랐으면 남은 자리도 양을 아는 상품으로만 채운다.
    #   중량 모르는 상품은 단가 비교에서 빼고 '다른 후보'(접힌 목록)에만 — 대방어 ②③이 축양 500g보다 먼저 자리를 차지했다.
    by_amount = bool(value and (value.get("per100g") or value.get("per100ml")))
    # 2026-12-07 GPT 검토: 중량·부위가 적힌 한우 채끝 300g 이 접힌 후보에, 중량 모르는 상품이 추천 자리에 있었다 —
    # 남은 자리는 양을 아는 상품부터 (같은 조건이면 원래 순서)
    # 2026-12-19 시험 PDF: 선물을 찾는데 '사무실 탕비실 과자 세트'가 남은 자리를 채웠다 — 선물이면 사무실·대용량 표기를 뒤로
    gift_ask = bool(_GIFT_ASK.search(ask or ""))
    for c in sorted(pool, key=lambda c: (gift_ask and bool(_OFFICE_TITLE.search(c.get("title") or "")),
                                         not (c.get("per100g") or c.get("per100ml")),
                                         -(c.get("weight_g") or c.get("volume_ml") or 0) if big_ask else 0)):
        if len(picks) >= MAX_PICKS:
            break
        if by_amount and not big_known and not (c.get("per100g") or c.get("per100ml")):
            continue
        if free_(c):
            text = _alt_text(c, picks[0] if picks else None, kg)
            take(c, "alt", text, "calc")

    picks = picks[:MAX_PICKS]
    asked = asked_amount(ask)
    same_unit = same_unit_diffs(picks, kg)
    for p in picks:
        extra = [same_unit[p["key"]]] if p["key"] in same_unit else []
        if budget and not budget.get("none") and not budget_miss and fits(_basis(p), budget):
            if p.get("shipping_status") == "confirmed" and p.get("total") is not None:
                extra.append({"text": f"예산 {budget['label']} 안이에요 (배송비 포함 {won(p['total'])})", "basis": "you"})
            else:
                # 2026-12-07 GPT 검토: 배송비를 모르면 총액이 예산 안이라고 읽히지 않게 '별도 확인'으로
                ship = shipping_note(p)
                ship = "배송비 별도 확인 (총액은 판매처에서)" if ship == "배송비는 미확인" else ship
                extra.append({"text": f"상품가 기준 예산 {budget['label']} 안이에요 · {ship}", "basis": "you"})
        if amount_fits(p, asked):
            extra.append({"text": f"말씀하신 {asked['text']}에 맞는 양이에요 (상품명 표기 기준)", "basis": "you"})
        elif asked and not p.get(asked["field"]):
            # 2026-12-08 GPT 검토(절임배추 20kg): 중량 모르는 '빠른 배송' 상품이 20kg 상품과 나란히 — 조건 충족을 모른다고 밝힌다
            extra.insert(0, {"text": f"말씀하신 {asked['text']}인지 확인하지 못했어요 — 상품명에 양 표기가 없어요 (판매처에서 확인)",
                             "basis": "you"})
        if p.get("weight_g") and p["role"] not in ("value", "ample", "house"):
            per = f", {U}당 {won(wper(p['per100g'], kg))}" if p.get("per100g") else ""
            basis_note = (f"상품명 표기 {p['weight_formula']} 계산" if p.get("weight_formula") else "상품명 표기 기준")
            extra.append({"text": f"{_weight_text(p['weight_g'])}{per} ({basis_note})", "basis": "calc"})
        if p.get("volume_ml") and p["role"] not in ("value", "ample"):
            per = f", 100ml당 {won(p['per100ml'])}" if p.get("per100ml") else ""
            basis_note = (f"상품명 표기 {p['volume_formula']} 계산" if p.get("volume_formula") else "상품명 표기 기준")
            extra.append({"text": f"{_vtext(p['volume_ml'])}{per} ({basis_note})", "basis": "calc"})
        if p.get("off_ask"):                     # 맞는 상품이 없어 고른 것 — 다른 상품이라고 먼저 밝힌다
            p["why"] = [{"text": p["off_ask"] + ("" if p.get("off_plain") else " (상품명 표기 기준)"), "basis": "note"}, *p["why"]]
        if p["key"] in bulk_kept:
            extra.insert(0, {"text": f"대용량({bulk_kept[p['key']]}) 포장이에요 — 다른 후보의 양을 몰라 함께 두었지만 가정용으로는 큰 포장이에요",
                             "basis": "calc"})
        if p.get("rocket") and p["role"] != "fast":
            extra.append({"text": "쿠팡 로켓배송 표시 상품", "basis": "mall"})
        if is_frozen(p.get("title") or "") and (p.get("use_fit") or KEEP_FROZEN_ASK.search(ask or "")) and not wants_frozen(ask):
            # 2026-12-08: 빵·떡 등은 냉동도 같은 후보 — 냉동은 보관·해동 조건으로 알린다
            extra.insert(0, {"text": "상품명에 냉동 표기 — 보관·해동 방법은 판매처에서 확인해 주세요", "basis": "mall"})
        if p.get("free_shipping") and not p.get("rocket"):
            extra.append({"text": "무료배송 표시 상품 (조건은 판매처에서 확인)", "basis": "mall"})
        p["why"] = (p["why"] + extra)[:3]
        p["reason"] = p["why"][0]["text"]
        p["evidence"] = []          # 근거 없는 설명 문구(판매 주장 포함)는 ✓ 근거로 내보내지 않는다

    if budget_miss:       # 2026-12-24: '가격이 낮은 순으로 보여 드려요'라고 하면서 99,700원이 38,900원보다 앞에 나왔다
        picks.sort(key=lambda c: (c.get("role") != "exact", _basis(c)))
    if asked and any(amount_fits(p, asked) for p in picks):        # 2026-12-30: '포기김치 3키로'에 단가가 싼 5kg이 1번이었다 — 고른 것 안에서 말한 양을 앞에
        picks.sort(key=lambda c: not amount_fits(c, asked))
    chosen = {p["key"] for p in picks}
    others = []
    for c in cards:
        if c["key"] in chosen:
            continue
        why = []
        if budget and not budget.get("none") and not budget_miss and not fits(_basis(c), budget):
            basis_word = "" if c.get("shipping_status") == "confirmed" and c.get("total") is not None else "상품가 "
            why = [{"text": f"예산 {budget['label']} 밖이에요 ({basis_word}{won(_basis(c))})", "basis": "you"}]
            c = dict(c, over_budget=True)     # 2026-12-24: '한과 3만 원 이하'의 다른 후보에 36,900원 — 화면에서 따로 접는다
        if c.get("off_ask"):
            why = why + [{"text": c["off_ask"] + ("" if c.get("off_plain") else " (상품명 표기 기준)"), "basis": "note"}]
        elif c.get("made_of"):                   # 뒤에 둔 까닭이 없는 케이크·키트에도 크기 안내는 붙인다
            why = why + [{"text": c["made_of"], "basis": "mall"}]
        if c["key"] in blemish_keys:
            why = why + [{"text": "선물을 찾으셔서 흠과·못난이 표기 상품은 먼저 고르지 않았어요 (판매자 표기)", "basis": "you"}]
        if c["key"] in combo_keys:
            why = why + [{"text": combo_keys[c["key"]] + " (상품명 표기 기준)", "basis": "note"}]
        if c["key"] in form_keys:
            why = why + [{"text": f"상품명이 '{form_keys[c['key']]}'예요 — 찾으신 {''.join(asked_form(ask))}{wa(''.join(asked_form(ask)))} "
                                  "다른 종류일 수 있어 뒤에 두었어요 (상품명 표기 기준)", "basis": "you"}]
            c = dict(c, form_other=form_keys[c["key"]])
        if c["key"] in attr_keys:
            why = why + [{"text": attr_keys[c["key"]], "basis": "you"}]
            c = dict(c, attr_miss="·".join(label_mark.missing(attrs, c.get("title"))))
        if c["key"] in processed_keys:
            why = why + [{"text": "상품명에 밀키트·조리·양념 맛 표시가 있어 직접 굽는 원육과 따로 봤어요 (판매자 표기)",
                          "basis": "note"}]
        if c.get("oyster_form_note"):
            why = why + [{"text": f"손질 형태({c['oyster_form_note']})가 달라 껍데기 무게가 들어 있는지가 다른 상품과 같지 않아요 — "
                                  "100g당 값은 같은 형태끼리만 견줬어요 (상품명 표기 기준)", "basis": "calc"}]
        if c["key"] in season_keys:
            why = why + [{"text": f"상품명에 '{season_keys[c['key']]} 제철' 표기가 있어요 — 지금({season_now()})과 계절이 달라 "
                                  "먼저 고르지 않았어요. 입고 시기·신선도는 판매처에서 확인해 보세요 (판매자 표기)", "basis": "note"}]
        if c["key"] in sliced_keys:
            why = why + [{"text": "필렛을 찾으셔서 상품명에 썰어 판다는 표시가 있는 상품은 먼저 고르지 않았어요 (판매자 표기)",
                          "basis": "you"}]
        if c["key"] in small_keys:
            sized = c.get("weight_g") or c.get("volume_ml")
            why = why + [{"text": "대용량을 찾으셔서 큰 포장을 먼저 골랐어요 — 이 상품은 "
                                  + ("그보다 작은 포장이에요" if sized else "상품명에 양이나 대용량 표기가 없어요"), "basis": "you"}]
            c = dict(c, small=True)
        if c["key"] in bulk_kept:
            why = why + [{"text": f"대용량({bulk_kept[c['key']]}) 포장이에요 — 다른 후보의 양을 몰라 함께 두었지만 가정용으로는 큰 포장이에요",
                          "basis": "calc"}]
        if c["key"] in bulk_keys:
            size = bulk_keys[c["key"]]
            c = dict(c, bulk=c.get("weight_formula") or size)     # 2026-12-12 화면: '대용량 보기' 칸으로 따로 접는다
            head = f"상품명에 {size}가 있어" if size.endswith("표기") else f"대용량({size})이라"
            why = why + [{"text": f"{head} 가정에서 쓰기엔 큰 포장으로 보고 먼저 고르지 않았어요 · "
                                  "'대용량'이라고 하시면 함께 견줘요", "basis": "calc"}]
        if c["key"] in twin_of:
            why = [{"text": near_same.why(c, twin_of[c["key"]]), "basis": "note"}, *why]
            c = dict(c, twin=True)
        # 2026-12-07 사용자(해각포): 다른 후보가 상품가는 더 낮은데 왜 추천하지 않았는지 — 고객이 알 수 있는 말로
        if not why and by_amount and value:
            unit = U if value.get("per100g") else "100ml"
            per = c.get("per100g") if value.get("per100g") else c.get("per100ml")
            note = c.get("weight_note") or {}
            if per is None and note.get("kind") == "options" and note.get("label") == PAGE_ITEMS_LABEL:
                # 2026-12-08 GPT 검토(통밀 포켓빵): 가격 범위를 '중량 옵션' 괄호 안에 넣었다 — 판매 항목·가격·중량을 나눠 말한다
                opts = c.get("same_name_options") or {}
                lo, hi = opts.get("price_min"), opts.get("price_max")
                span = f" (가격 {lo:,}~{hi:,}원)" if lo and hi and lo != hi else ""
                why = [{"text": f"판매 항목 {opts.get('count') or '여러'}개가 있지만{span} 항목별 중량을 확인하지 못해 "
                                "단가 비교에서 뺐어요", "basis": "calc"}]
            elif per is None and note.get("kind") == "options":
                # 2026-12-08 GPT 검토: '10kg / 20kg' 이 적힌 상품에 '상품명에 중량이 없다' — 옵션은 있으나 표시 가격의 옵션을 모른다
                why = [{"text": f"상품명에 중량 옵션({note.get('detail') or '여러 개'})은 있으나 표시 가격이 어느 옵션의 가격인지 "
                                "확인하지 못해 같은 양 기준으로 견주지 않았어요 (판매처에서 옵션별 가격 확인)", "basis": "calc"}]
            elif per is None:
                cheaper = _basis(c) is not None and picks and _basis(picks[0]) is not None and _basis(c) < _basis(picks[0])
                why = [{"text": ("상품가는 1번보다 낮지만 " if cheaper else "") +
                                (f"상품명의 {said} 표기만으로는 전체 양을 알 수 없어" if (said := unclear_amount(c.get("title") or "")) else
                                 f"상품명에 {'중량' if unit != '100ml' else '용량'}이 없어") + " 같은 양 기준으로 값을 견줄 수 없었어요 — "
                                "양을 모르면 실제로 더 싼지 알 수 없어 추천 자리에는 넣지 않았어요. 판매처에서 "
                                f"{'중량' if unit != '100ml' else '용량'}을 확인해 보세요", "basis": "calc"}]
            else:
                best = value.get("per100g") if value.get("per100g") else value.get("per100ml")
                if best and use_fit.differ(c, value):
                    why = [{"text": f"상품명에 적힌 쓰임({'·'.join(map(use_fit.label, c['uses']))})이 1번과 달라 가격 차이는 견주지 않았어요", "basis": "calc"}]
                elif best and per > best:
                    if value.get("per100g"):
                        per, best = wper(per, kg), wper(best, kg)
                    why = [{"text": f"{unit}당 {won(per)}으로 1번보다 {unit}당 {won(per - best)} 비싸요", "basis": "calc"}]
        if is_frozen(c.get("title") or "") and (c.get("use_fit") or KEEP_FROZEN_ASK.search(ask or "")) and not wants_frozen(ask):
            why = why + [{"text": "상품명에 냉동 표기 — 보관·해동 방법은 판매처에서 확인해 주세요", "basis": "mall"}]
        others.append(dict(c, role=None, role_label=None, why=why, reason=why[0]["text"] if why else "", evidence=[],
                           **({"held": "processed"} if c["key"] in processed_keys else {})))
    # 2026-12-24: 화면은 대용량을 맨 뒤 칸에 접는다 — 번호도 같은 순서라야 안내의 '④은'과 '④번'이 화면의 ④를 가리킨다
    others.sort(key=lambda c: (bool(c.get("over_budget")), c["key"] in bulk_keys, bool(c.get("off_ask")),
                               c["key"] in blemish_keys or c["key"] in sliced_keys or c["key"] in processed_keys
                               or c["key"] in combo_keys or c["key"] in attr_keys or c["key"] in form_keys
                               or c["key"] in season_keys or c["key"] in small_keys))   # 흠과(선물)·썬 회(필렛)·대용량, 예산 밖은 맨 뒤로
    for rank, c in enumerate(picks + others, 1):
        c["rank"] = rank
    amount_miss = None
    if asked and picks and not any(amount_fits(p, asked) for p in picks):
        sized = [p for p in picks if p.get(asked["field"])]
        near = min(sized, key=lambda p: abs(p[asked["field"]] - asked["value"])) if sized else None
        amount_miss = {"asked": asked["text"],
                       "nearest": ((_wtext if asked["field"] == "weight_g" else _vtext)(near[asked["field"]])
                                   if near else None),
                       "in_others": sum(1 for c in others if amount_fits(c, asked))}
    for c in picks + others:                 # 서로 맞지 않는 표기는 확정하지 않고 이유에 알린다 (판매자 표기)
        for msg in title_conflicts(c.get("title") or ""):
            if not any(msg in (w.get("text") or "") for w in c.get("why") or []):
                c["why"] = list(c.get("why") or []) + [{"text": msg + " (판매자 표기)", "basis": "note"}]
    return {"picks": picks, "others": others, "pool": n, "total": len(priced), "budget_miss": budget_miss,
            "bulk_held": len(bulk_keys), "small_held": len(small_keys), "amount_miss": amount_miss, "unit": U,
            "attr": attr_said if attr_keys else None, "attr_none": attr_none, "form_miss": form_miss}


def criteria_line(picks: list[dict], budget: dict | None, unit: str = "100g", attr: str | None = None) -> str:
    used = [f"'{attr}' 표기"] if attr else []
    roles = {p["role"] for p in picks}
    if "house" in roles:
        used.append("가정용 양")
    if "value" in roles:
        value = next(p for p in picks if p["role"] == "value")
        used.append("100ml당 가격" if value.get("per100ml") and not value.get("per100g") else f"{unit}당 가격")
    elif "lowest" in roles:
        used.append("가격")
    if "fast" in roles:
        used.append("로켓배송 표시")
    if "ample" in roles:
        used.append("용량")
    if "gift" in roles:
        used.append("선물 표기")
    if "sweet" in roles:
        used.append("당도 표기(판매자)")
    if budget and not budget.get("none"):
        used.append(f"예산 {budget['label']}")
    return " · ".join(used)
