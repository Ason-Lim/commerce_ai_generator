"""대화 이어 묻기 1단계 — 조건 바꾸기 (2026-11-22, claude/chat_followup_design_2026-11-20.md · coupang_gap_design 3단계).

방금 보여 준 쇼핑 추천에 이어 짧게 말한 조건만 받는다 (규칙 사전 — AI 호출 없음):

| 말 | 의도 | 쿠팡 다시 찾기 |
|---|---|---|
| 싼 순으로 · 가격 낮은 순 · 더 싼 거 | sort(price) — 보여 준 후보를 가격 낮은 순 보기 ('추천순 아님') | 아니오 |
| 100g당 싼 순 | sort(per100g) | 아니오 |
| 함량 낮은 순 · 함량 높은 순 | sort(cacao_low / cacao_high) — 카카오 함량 조건으로 찾은 후보 (2026-11-24) | 아니오 |
| 로켓배송만 · 무료배송만 | filter — 보여 준 후보 중 표시가 있는 것만 (추천 순서 그대로) | 아니오 |
| ○○ 빼고 · ○○ 말고 | exclude — 상품명에 ○○가 없는 것만 | 아니오 |
| 2kg으로 · 1L짜리 · 10개짜리 | size/count — 검색어의 양을 바꿔 새로 찾음 | 예 |
| 선물용으로 | gift — '○○ 선물세트'로 새로 찾음 | 예 |
| 더 찾아보기 · 다른 거 더 | more — 바꿔 쓸 말로 더 찾아 '추천순 아님' 칸 | 예 |
| 해외직구 · 직구로 보여줘 | direct — 같은 품목을 해외 직구(Shopify) 칸으로 (2026-11-27, 품목표에 있을 때만 칩) | 아니오(Shopify 조회) |
| 처음 조건으로 · 원래대로 | reset — 처음 찾은 후보를 추천순으로 (저장된 후보, 새로 찾지 않음) | 아니오 |

* 문장 전체가 조건 말일 때만 잡는다 — '사과 2kg'·'올리브유 싼 거'처럼 품목이 들어가면 새 검색(평소 경로).
* 기본 추천순·고른 상품은 바꾸지 않는다(순위 동결). 정렬 보기는 '추천순 아님' 라벨 (사용자 결정 11-22).
* 쿠팡 다시 찾기는 대화(세션)당 FOLLOWUP_SEARCH_MAX(기본 10, 사용자 결정 11-22) — 넘으면 새로 찾지 않고 알린다.
  2026-11-22 외부 검토 1: '고객이 요청한 다시 찾기 횟수'(followup_searches)와 '실제 쿠팡 호출 수'(api_calls — 첫 검색·
  자동 다시 찾기·후보가 적을 때 더 찾기·실패 호출 포함, 같은 차례 같은 말은 한 번만)를 따로 센다. 이어 묻기 다시 찾기는
  둘 중 하나라도 상한(10번 / FOLLOWUP_API_MAX 40회)이면 하지 않는다.
* 보기 조건(정렬·배송 표시·빼기)은 쌓이고, 양·수량·선물·더 찾아보기로 다시 찾아도 이어 적용한다 (외부 검토 4).
  '처음 조건으로'는 한 단계 되돌리기가 아니라 **처음 찾은 후보로** 돌아가며 모든 조건을 푼다.
"""

from __future__ import annotations

import os
import re

from app.services.commerce import wheat_free

FOLLOWUP_SEARCH_MAX = 10
RESEARCH_KINDS = ("size", "count", "gift", "more")

_END = r"\s*(?:(?:으로|로)?\s*(?:보여\s*(?:줘|주세요|줄래요?)|찾아\s*(?:줘|주세요|봐(?:요|줘)?)|해\s*(?:줘|주세요)|"\
       r"할게요?|볼게요?|요|은요|는요|있어요?|없어요?|부탁해요?)?)?\s*[?.!~]*$"

_SORT_PRICE = re.compile(r"^(?:(?:가격\s*)?(?:싼|저렴한|낮은|가격\s*낮은|가격)\s*순(?:서)?|"
                         # 2026-12-08 예시 점검: '더 저렴한 걸로.' 가 '걸로' 검색으로 갔다
                         r"(?:더\s*)?(?:싼|저렴한|값싼)\s*(?:걸로|거로|것으로|상품으로)|더\s*(?:싼|저렴한)\s*(?:거|것|상품)?|"
                         r"싼\s*(?:거|것)\s*(?:부터|먼저)|가격\s*순)" + _END)
_FORM_SORT = re.compile(r"^(?P<w>(?:활|생|냉장|자숙|손질)\s?[가-힣]{2,8}?)\s*만\s*(?:다시\s*)?(?:가격|가격\s*(?:낮은|싼)|싼|저렴한|낮은)\s*순(?:서)?" + _END)
_SORT_PER100G = re.compile(r"^(?:100\s*g\s*당|그램\s*당|백\s*그램\s*당|단가(?:가|는)?)\s*(?:가격\s*)?(?:싼|저렴한|낮은)?\s*순(?:서)?" + _END)
_SORT_CACAO = re.compile(r"^(?:카카오\s*|코코아\s*)?(?:함량|비율|%)\s*(?:이|가)?\s*(?P<dir>낮은|높은)\s*(?:순(?:서)?|거|것)?(?:부터|으로|로)?" + _END)
_ROCKET = re.compile(r"^로켓\s*(?:배송|프레시|와우)?\s*(?:만|으로|상품만)" + _END)
_FREE_SHIP = re.compile(r"^무료\s*배송\s*(?:만|상품만|으로)" + _END)
_EXCLUDE = re.compile(r"^(?P<word>[가-힣A-Za-z0-9]{1,15}?)\s*(?:은|는|이|가|도)?\s*(?:빼고|말고|제외(?:하고)?|없이|빼\s*줘)" + _END)
# 2026-12-18 보류 세트 N02: '견과 들어간 애들은 치워줘'·'견과류 들어간 건 빼줘'
_EXCLUDE_HAS = re.compile(
    r"^(?P<word>[가-힣A-Za-z]{1,10}?)(?:이|가)?\s*(?:들어간|들어\s*있는|든|섞인|포함된)\s*(?:거|것|건|걸|애들?|놈들?|제품|상품)\S*\s*"
    r"(?:은|는|들은)?\s*(?:다\s*)?(?:빼\s*(?:줘|주세요|고)|치워\s*(?:줘|주세요)?|없애\s*(?:줘|주세요)?|제외(?:해\s*(?:줘|주세요))?)" + _END
)
# 2026-12-10 사용자 PDF(해물파전 부침가루): '이건 반쎄오 가루잖아. 파전용 찾았는데.' — 보여 준 상품이 용도와 다르다는 정정 → 그 표기 빼기
_CORRECT = re.compile(r"^(?:이건|이거|그건|그거|이것|그것|이게|그게)\s*(?P<word>[가-힣A-Za-z]{2,10}?)\s*(?:가루|믹스|분말|제품|상품)?\s*"
                      r"(?:이)?(?:잖아|인데|아니야)")
_CORRECT_WHY = re.compile(r"찾았|찾는|원했|원한|필요했|용\s*(?:인데|으로|이라|찾)|용이\s*아니|[가-힣]+용(?:\s|[.,!?]|$)")
_NO_HOT = re.compile(
    r"^(?:(?:너무\s*)?(?:매운|매콤한|얼큰한|칼칼한)\s*(?:건|거|것|걸|맛|음식|종류)(?:은|는)?\s*(?:빼고|말고|제외(?:하고)?|없이|빼\s*줘)"
    # 2026-12-18 사용자 의견 문서: 국밥을 보여 준 뒤 '너무 맵지는 않게요'가 follow_unclear 로 갔다
    r"|(?:너무\s*|많이\s*)?맵지\s*(?:는|도)?\s*않(?:게|은\s*(?:걸로|거|것|걸))(?:요)?"
    r"|(?:안|덜)\s*매운\s*(?:걸로|거|것|걸|거로)(?:요)?)" + _END
)
_SIZE = re.compile(r"^(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>kg|킬로(?:그램)?|g|그램|l|리터|ml|미리(?:리터)?)\s*(?:짜리|정도|용량)?" + _END,
                   re.IGNORECASE)
_COUNT = re.compile(r"^(?P<num>\d{1,3})\s*(?P<unit>개|팩|봉|병|입|박스|세트)\s*(?:짜리|들이|묶음)?" + _END)
_GIFT = re.compile(r"^선물\s*(?:용|세트)" + _END)
_MORE = re.compile(r"^(?:더\s*찾아\s*(?:보기|봐(?:요|줘)?|줘|주세요)|"
                   # 2026-12-08 예시 점검: '아까 건 빼고 다른 거.' — 보여 준 상품은 빼고 다른 후보
                   r"(?:아까|앞에|위에|방금)\s*(?:건|거|것|꺼|상품)?\s*(?:은|는)?\s*(?:빼고|말고|제외하고)\s*다른\s*(?:거|것|상품|걸로)?\s*"
                   r"(?:보여\s*(?:줘|주세요)|찾아\s*(?:줘|주세요)|추천\s*(?:해\s*)?(?:줘|주세요))?|다른\s*(?:상품|거|것)\s*(?:더|도)?\s*(?:있어요?|없어요?|보여\s*줘|찾아\s*줘)?|"
                   r"더\s*(?:보여\s*(?:줘|주세요)|있어요?|없어요?)|후보\s*더)\s*[?.!~]*$")
# 2026-12-04: 상품 목록 아래 '[귤 상품 더 보기]' 버튼 — 품목을 함께 받아, 지금 목록과 다른 품목이면 그 품목을 새로 찾는다
_MORE_ITEM = re.compile(r"^(?:(?P<item>\S(?:.{0,18}?\S)?)\s+)?상품\s*더\s*보기\s*[?.!~]*$")
# 2026-12-08 예시 점검: '국산으로만.' — 상품명에 국산·국내산 표기가 있는 후보만 (원산지 확인은 아님)
_ORIGIN = re.compile(r"^(?:국산|국내산)\s*(?:인\s*)?(?:(?:거|것|걸로)\s*만|으로만|만|제품만|상품만|으로)" + _END)
# 2026-12-18 사용자 결정: 표기 조건(유기농·무농약·국산·HACCP …)은 정렬·망설임 대응을 거쳐도 유지한다.
#   확인 기준은 언제나 **상품명 표기** — 인증서·원산지를 확인한 것이 아니다.
LABELS: dict[str, list[str]] = {
    "유기농": ["유기농"],
    "무농약": ["무농약"],
    "저농약": ["저농약"],
    "친환경": ["친환경"],
    "국산": ["국산", "국내산"],
    "HACCP": ["HACCP", "haccp", "해썹"],
    "동물복지": ["동물복지"],
    "무항생제": ["무항생제"],
    "GAP": ["GAP"],
}
_LABEL_RX = re.compile(r"유기농|무농약|저농약|친환경|국산|국내산|HACCP|haccp|해썹|동물복지|무항생제|GAP")


def labels_in(text: str) -> list[str]:
    """글에 나온 표기 조건 이름 (LABELS 의 열쇠)."""
    out = []
    for m in _LABEL_RX.finditer(text or ""):
        name = next(k for k, ws in LABELS.items() if any(m.group(0).lower() == w.lower() for w in ws))
        if name not in out:
            out.append(name)
    return out


_LABEL_ONLY = re.compile(r"^(?P<w>유기농|무농약|저농약|친환경|HACCP|haccp|해썹|동물복지|무항생제|GAP)\s*(?:인\s*)?(?:인증\s*)?"
                         r"(?:(?:거|것|걸로|제품|상품)\s*만|으로만|만|제품만|상품만)")


_RESET = re.compile(r"^(?:처음\s*(?:조건|추천|순서)?\s*(?:으로|대로)?|원래\s*(?:대로|조건으로|순서로)|추천\s*순\s*(?:으로|서로)?)" + _END)

_UNIT = {"킬로": "kg", "킬로그램": "kg", "그램": "g", "리터": "L", "l": "L", "미리": "ml", "미리리터": "ml"}
_SIZE_IN_QUERY = re.compile(r"\s*\d+(?:\.\d+)?\s*(?:kg|g|ml|l|리터|킬로)\b", re.IGNORECASE)
_COUNT_IN_QUERY = re.compile(r"\s*\d{1,3}\s*(?:개|팩|봉|병|입|박스|세트)(?:입)?")
_DELIVERY_LABEL = {"rocket": "로켓배송", "free_shipping": "무료배송"}


def search_max() -> int:
    try:
        return max(0, int(os.environ.get("CHAT_FOLLOWUP_SEARCH_MAX") or FOLLOWUP_SEARCH_MAX))
    except ValueError:
        return FOLLOWUP_SEARCH_MAX


FOLLOWUP_API_MAX = 40      # 이어 묻기로 다시 찾을 때 세션 전체의 실제 쿠팡 호출 수 상한 (자동 다시 찾기·더 찾기 포함)


def api_max() -> int:
    try:
        return max(0, int(os.environ.get("CHAT_FOLLOWUP_API_MAX") or FOLLOWUP_API_MAX))
    except ValueError:
        return FOLLOWUP_API_MAX


def base_set(state: dict) -> dict | None:
    """이어 물을 대상 — 직전이 쇼핑 답이고 저장된 후보 묶음이 있을 때 그 묶음."""
    if (state or {}).get("mode") != "shopping":
        return None
    seen = state.get("seen") or []
    fu = state.get("followup") or {}
    if fu.get("query"):
        for s in reversed(seen):
            if s.get("query") == fu["query"]:
                return s
    return seen[-1] if seen else None


_DIRECT = re.compile(r"^(?:해외\s*)?직구(?:\s*(?:상품|제품|만|도|로|으로))?" + _END)


# 2026-12-17 사용자 PDF: '그중에서 가격 낮은 순으로 다시 정렬해 줘' 가 '가격' 검색으로 갔다 — 앞말은 떼고 조건만 읽는다
_LEAD = re.compile(r"^(?:(?:그|이|여기|위)\s*중(?:에서?|엔)?|(?:위에?\s*)?(?:추천\s*(?:한|해\s*준|해\s*주신|된)|보여\s*(?:준|주신)|위의?|앞의?)\s*"
                   r"(?:거|것|상품|제품)(?:들)?\s*(?:중(?:에서?)?|가운데서?|에서|을|를)?)\s+")


def strip_lead(text: str) -> str:
    return _LEAD.sub("", " ".join((text or "").split()))


def parse(text: str) -> dict | None:
    """짧은 조건 말 → {'kind': …, …} 또는 None."""
    t = " ".join((text or "").split())
    if not t or len(t) > 30:
        return None
    if (got := _parse(t)) is not None:
        return got
    # 보여 준 후보를 가리키거나 '정렬'이라고 한 말 — 보기 바꾸기만 받는다 (새로 찾는 조건은 아님)
    body = strip_lead(t)
    plain = re.sub(r"\s*(?:다시\s*)?(?:정렬|나열)\s*(?:해\s*)?(?=줘|주세요|줄래|봐|$)", " 보여 ", body)
    plain = re.sub(r"(?<=순으로)\s*바꿔\s*(?=줘|주세요|줄래|봐|$)", " 보여 ", plain)      # '가격순으로 바꿔줘'
    if plain == t:
        return None
    if body != t:
        plain = re.sub(r"^(?:가장|제일)\s*(?=싼|저렴한)", "더 ", plain)
    plain = re.sub(r"\s*(?:다시|좀)\s+(?=보여)|\s*알려\s*(?=줘|주)", " 보여 ", plain)
    plain = " ".join(re.sub(r"(?:보여\s*)+", "보여 ", plain).split())
    got = _parse(plain) or _parse(re.sub(r"\s*보여$", "", plain))
    return got if got and got["kind"] in VIEW_KINDS else None


def _parse(t: str) -> dict | None:
    if _DIRECT.match(t):
        return {"kind": "direct"}
    if _SORT_PER100G.match(t):
        return {"kind": "sort", "by": "per100g"}
    if m := _SORT_CACAO.match(t):
        return {"kind": "sort", "by": "cacao_low" if m["dir"] == "낮은" else "cacao_high"}
    if m := _FORM_SORT.match(t):              # 2026-12-22: '활랍스터만 가격순으로' — 그 상태의 것만 남겨 늘어놓는다
        w = re.sub(r"\s+", "", m["w"])
        words = [w] + ([w.replace("랍스터", "바닷가재"), w.replace("랍스터", "로브스터")] if "랍스터" in w else [])
        return {"kind": "include", "words": words, "also": {"kind": "sort", "by": "price"}}
    if _SORT_PRICE.match(t):
        return {"kind": "sort", "by": "price"}
    if _ROCKET.match(t):
        return {"kind": "filter", "field": "rocket"}
    if _FREE_SHIP.match(t):
        return {"kind": "filter", "field": "free_shipping"}
    if _GIFT.match(t):
        return {"kind": "gift"}
    if _MORE.match(t):
        return {"kind": "more"}
    if m := _MORE_ITEM.match(t):
        return {"kind": "more", "item": m["item"]} if m["item"] else {"kind": "more"}
    if _RESET.match(t):
        return {"kind": "reset"}
    if m := _SIZE.match(t):
        unit = _UNIT.get(m["unit"].lower(), _UNIT.get(m["unit"], m["unit"].lower()))
        return {"kind": "size", "value": f"{m['num']}{unit}"}
    if m := _COUNT.match(t):
        return {"kind": "count", "value": f"{m['num']}{m['unit']}"}
    if _ORIGIN.match(t):
        return {"kind": "include", "words": ["국산", "국내산"]}
    if m := _LABEL_ONLY.match(t + " "):
        if re.fullmatch(_LABEL_ONLY.pattern + _END, t):
            return {"kind": "include", "words": LABELS[labels_in(m["w"])[0]]}
    if (m := _CORRECT.match(t)) and _CORRECT_WHY.search(t[m.end():]):
        return {"kind": "exclude", "word": m["word"], "correction": True}
    if _NO_HOT.match(t):
        return {"kind": "exclude", "word": "매운 것"}
    if m := (_EXCLUDE.match(t) or _EXCLUDE_HAS.match(t)):
        word = m["word"]
        if word in ("그거", "그것", "이거", "이것", "저거", "전부", "다"):
            return None
        return {"kind": "exclude", "word": word}
    return None


def compared(cards: list[dict]) -> list[dict]:
    """같은 기준으로 견준 후보만 (업체 제공·냉동·더 찾은 상품 제외), 추천 순서대로."""
    keep = [c for c in cards if not c.get("partner") and not c.get("frozen") and not c.get("more_as")]
    return sorted(keep, key=lambda c: c.get("rank") or 0)


def with_ship(cards: list[dict]) -> bool:
    """가격순을 배송비까지 더한 값으로 견줄 수 있나 — 모두 배송비가 확인됐을 때만 (한 줄에 두 가지 값을 섞지 않는다)."""
    from app.services.chat.trend_snack import pay

    return bool(cards) and all(pay(c) is not None for c in cards)


def _shelf(c: dict) -> float | None:
    """상품에 표시된 값 (배송비 빼고)."""
    v = c.get("price")
    return float(v) if isinstance(v, (int, float)) and v > 0 else _price(c)


def _price(c: dict) -> float | None:
    from app.services.chat.trend_snack import pay

    for v in (pay(c), c.get("total"), c.get("price")):
        if isinstance(v, (int, float)) and v > 0:
            return float(v)
    return None


def sort_view(cards: list[dict], by: str) -> tuple[list[dict], int]:
    """(가격 낮은 순 후보, 값이 없어 뒤로 둔 수)."""
    if by in ("cacao_low", "cacao_high"):
        sign = 1 if by == "cacao_low" else -1
        key = lambda c: sign * p if (p := _cacao(c)) is not None else None  # noqa: E731
    else:
        key = (_price if with_ship(cards) else _shelf) if by == "price" else (lambda c: c.get("per100g") if isinstance(c.get("per100g"), (int, float)) else None)
    # 2026-12-26: 찾은 식품·쓰임과 다른 상품은 싸도 앞에 오지 않는다 (맞는 것끼리 늘어놓고 그 뒤에)
    known = sorted([c for c in cards if key(c) is not None], key=lambda c: (bool(c.get("off_ask")), key(c)))
    unknown = [c for c in cards if key(c) is None]
    return known + unknown, len(unknown)


def _cacao(c: dict) -> float | None:
    from app.services.commerce.cacao import title_percent

    v = c.get("cacao_pct")
    return float(v) if isinstance(v, (int, float)) else title_percent(c.get("title") or "")


def price_line(view: list[dict], before: list[dict]) -> str | None:
    """가격순 보기의 첫 줄 — 이미 그 순서면 그렇다고, 값을 한 줄로 (2026-12-17 GPT 검토). 값이 없는 상품이 있으면 빼고 말한다."""
    from app.services.chat.ref_intent import circled

    value = _price if with_ship(view) else _shelf
    known = [(circled(n), p) for n, c in enumerate(view, 1)     # 카드 번호는 보이는 순서대로 새로 매긴다
             if (p := value(c)) is not None and not (c.get("off_ask") and not all(x.get("off_ask") for x in view))]
    if len(known) < 2:
        return None
    shown = [c.get("key") for c in sorted(before, key=lambda c: c.get("rank") or 0)]
    same = [c.get("key") for c in view] == shown
    line = " → ".join(f"{m} {p:,.0f}원" for m, p in known[:8])
    return ("이미 가격이 낮은 순서예요. " if same else "") + line + " — 배송비와 구성은 상품마다 달라요."


def filter_view(cards: list[dict], field: str) -> list[dict]:
    return [c for c in cards if c.get(field)]


def include_view(cards: list[dict], words: list[str], trait: str | None = None) -> list[dict]:
    """상품명에 그 표기가 있는 것만 (2026-12-08 '국산으로만' — 원산지 확인이 아니라 상품명 표기).
    trait: 2026-12-17 '매운 것만'·'양념이 포함된 것만' — 낱말이 아니라 표기 뜻으로 ('안매운'은 매운맛이 아님)."""
    if trait:
        from app.services.chat import shown_ask

        return [c for c in cards if shown_ask.side(trait, c.get("title") or "") in words]
    return [c for c in cards if any(w in re.sub(r"\s+", "", c.get("title") or "") for w in words)]


def _spell(s: str) -> str:
    """같은 말의 다른 표기를 맞춤 (2026-12-10 '반쎄오'↔'반세오'·'Banh Xeo')."""
    t = re.sub(r"\s+", "", s or "").lower().replace("쎄", "세").replace("께", "케").replace("끼", "키")
    return t.replace("banhxeo", "반세오")


# 이름에 우유로 만든 것이 적힌 상품 (2026-12-24 유제품 · 12-30 사용자: '우유 빼고'에 생크림·버터 과자 세트가 남았다). 식물성은 남긴다
_DAIRY = re.compile(r"유제품|(?<!아몬드)(?<!귀리)(?<!아몬드 )(?<!귀리 )우유|(?:(?<!비건)(?<!비건 )(?<!식물성 )(?<!식물성))치즈"
                    r"|(?<!땅콩)(?<!땅콩 )(?<!카카오)(?<!카카오 )(?<!비건)(?<!비건 )(?<!식물성 )(?<!식물성)버터(?!넛)|요거트|요구르트|요플레"
                    r"|(?<!식물성 )생크림|휘핑\s*크림|연유|분유"
                    r"|(?<!코코넛)(?<!코코넛 )(?<!아몬드)(?<!아몬드 )(?<!오트)(?<!오트 )(?<!귀리)(?<!귀리 )밀크(?!\s*[시씨]슬)")
# 묶음 이름으로 빼 달라고 하면 그 안의 것도 뺀다 (2026-12-17 평가 N02: '견과 치워줘' 뒤에 아몬드가 남았다)
_FAMILY = (
    (re.compile(r"견과"), re.compile(r"견과|아몬드|땅콩|피넛|호두|피스타치오|캐슈|마카다미아|헤이즐넛|피칸")),
    # 2026-12-18 시험 PDF(즉석국): '너무 맵지 않은 걸로'에 수라김치·부대·육개장이 섞인 세트가 남았다 — 매운 메뉴 이름도 본다
    (re.compile(r"^(?:매운|매콤|얼큰|칼칼)"), re.compile(r"(?<!안)(?<!안 )(?<!덜 )(?:매운|매콤|얼큰|칼칼|청양|땡초|불닭|마라|똠얌"
                                                   r"|육개장|부대찌개|수라부대|짬뽕|김치\s*찌개|수라김치|돼지김치|김치찜|신라면|열라면|틈새라면|진라면\s*매운|신\s*컵|(?<![가-힣])(?:신|열|진매)\d|닭볶음탕|매운탕|낙곱새|쭈꾸미|주꾸미)")),
    # 2026-12-30: '컵라면은 빼고' 뒤에 '참깨라면 컵'·'용기' 라면이 남았다
    (re.compile(r"^컵\s*라면$"), re.compile(r"컵\s*라면|라면\s*(?:큰\s*|소\s*|작은\s*)?컵|컵(?=\s*\d)|(?<![가-힣])용기(?![가-힣])|사발면|큰\s*사발|왕뚜껑|(?:신|진|열)\s*컵")),
    (re.compile(r"^초콜릿$|^초코$"), re.compile(r"초콜릿|초콜렛|초코|쇼콜라|카카오|브라우니")),    # 2026-12-17: '초콜릿 빼고' 뒤에 초코칩 쿠키가 남았다
    (re.compile(r"^(?:글루텐|밀가루|밀)$"), wheat_free.RX),    # 2026-12-24: 글루텐을 빼 달라는데 약과를 권했다
    # 2026-12-30: '고기 안 들어간 만두'에 갈비만두·왕교자가 나왔다 — 이름에 고기 종류가 적힌 것도 뺀다 (콩고기는 남긴다)
    (re.compile(r"^(?:고기|육류|육고기)$"), re.compile(r"(?<!콩)(?<!콩 )(?<!식물성 )(?<!대체 )(?<!물)고기|육류|한돈|한우|돼지|돈육|우육|쇠고기|갈비|삼겹|목살|제육|불백|차돌|떡갈비|닭(?!발톱)|치킨|오리(?!엔탈|지널|온)|육즙|베이컨|소시지|(?<![가-힣])햄(?!프)|미트볼|족발|곱창|순대|육포")),
    (re.compile(r"^양념(?:된|한|육)?(?:\s*(?:거|것|고기))?$"), re.compile(r"(?<!무)(?<!무 )양념|불고기|주물럭|시즈닝")),     # '양념된 거 말고'에 양념 삼겹살이 남았다
    (re.compile(r"^(?:흰\s*)?우유$|^유제품$"), _DAIRY),
    (re.compile(r"해산물|해물"), re.compile(r"해산물|해물|새우|오징어|조개|홍합|문어|낙지|게살|꽃게|굴(?!비)|전복")),
)


def family(word: str) -> re.Pattern | None:
    return next((items for name, items in _FAMILY if name.search(word or "")), None)


# 식품 표시에서 알레르기 유발 물질로 적는 재료와 흔히 피하는 재료 — 상품명만으로는 들었는지 알 수 없다
_INGREDIENT = re.compile(
    r"^(?:땅콩|호두|잣|아몬드|캐슈넛?|견과류?|우유|유제품|유당|버터|치즈|계란|달걀|난류|알류|메밀|밀|밀가루|글루텐|대두|콩|새우|게|꽃게|갑각류|고등어|오징어|조개류?|굴|전복|홍합|"
    r"복숭아|토마토|돼지고기|소고기|쇠고기|닭고기|아황산류?|참깨|꿀|설탕|마늘|양파|파|고수|오이)$"
)


def unsure_note(word: str, titles: list[str]) -> str | None:
    """재료를 빼 달라고 했을 때 붙일 말 — 상품명에 없어도 들어 있을 수 있다. 재료가 아니면(브랜드·포장) None."""
    if not family(word) and not _INGREDIENT.match(_spell(word)):
        return None
    mix = _spell(word) in ("땅콩", "호두", "잣", "아몬드") and any(re.search(r"견과|믹스|모둠|모듬|넛", t or "") for t in titles)
    dairy = _spell(word) == "우유" and any(_DAIRY.search(re.sub(r"우유", "", t or "")) for t in titles)
    from app.services.commerce import made_with

    left = exclude_view([{"title": t} for t in titles], word, known=False)
    known = [k for c in left if (k := made_with.find(c["title"], word))]
    known = list({k["product"]: k for k in known}.values())
    mixed = list(dict.fromkeys(n for c in left if not made_with.find(c["title"], word) and (n := made_with.some(c["title"], word))))
    how = "상품명과 확인해 둔 원재료를 보고" if known else "상품명만 보고"
    return (f"**{word}** — {how} 뺐어요. 남은 상품의 원재료에 들어 있는지는 확인하지 못했어요. "
            + (f"**여러 견과를 섞은 상품에는 {word}{'이' if (ord(word[-1]) - 0xAC00) % 28 else '가'} 들어 있을 수 있어요.** " if mix else "")
            + ("이름에는 없지만 원재료에 적혀 있어 뺀 상품: " + ", ".join(f"{k['product']}({k['as']}, 출처 {k['from']})" for k in known[:3])
               + (f" 외 {len(known) - 3}개" if len(known) > 3 else "") + ". " if known else "")
            + (f"**{'·'.join(mixed[:3])}** 제품은 맛에 따라 {word}{'이' if (ord(word[-1]) - 0xAC00) % 28 else '가'} 들어 있기도 해요. " if mixed else "")
            + ("이름에 **치즈·버터·생크림**처럼 우유로 만든 재료가 적힌 상품도 함께 뺐어요. " if dairy else "")
            + "못 드시는 재료라면 포장의 원재료명과 알레르기 표시를 꼭 봐 주세요.")


def mentions(word: str, text: str) -> bool:
    """글에 그 말이나 같은 묶음('견과' → 아몬드)이 있는지."""
    rx = family(word)
    return bool(rx.search(text or "")) if rx else _spell(word) in _spell(text or "")


def exclude_view(cards: list[dict], word: str, *, known: bool = True) -> list[dict]:
    """그 말이 상품명에 있거나, 확인해 둔 원재료에 적힌 상품을 뺀다 (known=False 면 상품명만)."""
    from app.services.commerce import made_with

    if rx := family(word):
        left = [c for c in cards if not rx.search(c.get("title") or "")]
    else:
        flat = _spell(word)
        left = [c for c in cards if flat not in _spell(c.get("title") or "")]
    return [c for c in left if not made_with.find(c.get("title"), word)] if known else left


def research_text(kind: str, query: str, value: str | None = None) -> str:
    """양·수량·선물 — 새로 찾을 말."""
    q = " ".join((query or "").split())
    if kind == "size":
        return f"{_SIZE_IN_QUERY.sub('', q).strip()} {value}".strip()
    if kind == "count":
        return f"{_COUNT_IN_QUERY.sub('', q).strip()} {value}".strip()
    if kind == "gift":
        return q if "선물" in q else f"{q} 선물세트"
    return q


def describe(intent: dict) -> str:
    kind = intent["kind"]
    if kind == "sort":
        return {"per100g": "100g당 가격 낮은 순", "cacao_low": "카카오 함량 낮은 순",
                "cacao_high": "카카오 함량 높은 순"}.get(intent["by"], "가격 낮은 순")
    if kind == "filter":
        return f"{_DELIVERY_LABEL[intent['field']]} 표시 상품만"
    if kind == "exclude":
        return f"'{intent['word']}' 빼고"
    if kind == "include":
        words = intent["words"][:1] if "바닷가재" in "".join(intent["words"]) else intent["words"]
        return f"상품명에 '{'·'.join(words)}' 표기가 있는 상품만"
    if kind in ("size", "count"):
        return intent["value"]
    if kind == "gift":
        return "선물용"
    if kind == "more":
        return "더 찾아보기"
    return "처음 조건"


VIEW_KINDS = ("sort", "filter", "exclude", "include")


def merge_cond(conds: list[dict], intent: dict) -> list[dict]:
    """보기 조건 쌓기 — 정렬은 하나(새 것으로 바꿈), 배송 표시는 칸별 하나, 빼기 말은 모아 둔다."""
    out = [c for c in conds or [] if not (
        (intent["kind"] == "sort" and c["kind"] == "sort")
        or (intent["kind"] == "filter" and c["kind"] == "filter" and c["field"] == intent["field"])
        or (intent["kind"] == "exclude" and c["kind"] == "exclude" and c["word"] == intent["word"])
        or (intent["kind"] == "include" and c["kind"] == "include" and c["words"] == intent["words"])
        or (intent.get("trait") and c.get("trait") == intent.get("trait")))]
    return out + [intent]


def apply_conds(cards: list[dict], conds: list[dict]) -> tuple[list[dict], int, dict | None]:
    """(조건에 맞는 후보, 정렬 값이 없어 뒤로 둔 수, 정렬 조건) — 거르기·빼기 뒤 정렬. 정렬이 없으면 추천 순서 그대로."""
    view = list(cards)
    sort = None
    for c in conds or []:
        if c["kind"] == "filter":
            view = filter_view(view, c["field"])
        elif c["kind"] == "exclude":
            view = exclude_view(view, c["word"])
        elif c["kind"] == "include":
            view = include_view(view, c["words"], c.get("trait"))
        elif c["kind"] == "sort":
            sort = c
    unknown = 0
    if sort:
        view, unknown = sort_view(view, sort["by"])
    return view, unknown, sort


def describe_conds(conds: list[dict]) -> str:
    return " · ".join(describe(c) for c in conds or [])


def chips_after(cards: list[dict], *, more_left: bool, changed: bool, direct: bool = False, item: str | None = None) -> list[str]:
    """쇼핑 답 끝 칩 — 누르면 그 말을 보낸다 (parse 가 받는 말만)."""
    base = compared(cards)
    out = []
    if changed:
        out.append("처음 조건으로")
    if sum(1 for c in base if c.get("cacao_pct") is not None) >= 2:
        out.append("함량 낮은 순으로")      # 2026-11-24 사용자 결정: 기본은 함량 높은 순, 낮은 순으로 다시 볼 수 있게
    if len(base) >= 3:
        out.append("가격 낮은 순으로")
    if any(c.get("rocket") for c in base) and not all(c.get("rocket") for c in base):
        out.append("로켓배송만")
    if direct:                              # 2026-11-27 사용자: '로켓배송만' 옆에 '해외직구'
        out.append("해외직구")
    if more_left:
        out.append(more_label(item))
    return out


def more_label(item: str | None) -> str:
    """상품 목록 '더 보기' 버튼 이름 — 무엇을 더 찾는지 보이게 (2026-12-04). 길면 품목 없이."""
    item = " ".join((item or "").split())
    return f"{item} 상품 더 보기" if item and len(item) <= 12 else "상품 더 보기"


def is_more(chip: str) -> bool:
    return (parse(chip) or {}).get("kind") == "more"


__all__ = ["parse", "base_set", "compared", "sort_view", "filter_view", "exclude_view", "research_text", "describe",
           "chips_after", "more_label", "is_more", "search_max", "merge_cond", "apply_conds", "describe_conds", "VIEW_KINDS", "api_max", "FOLLOWUP_SEARCH_MAX", "RESEARCH_KINDS"]
