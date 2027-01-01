"""부족 재료 상품의 포장 용량 확인 (2026-11-01, 고객 사용 검증 후).

부족한 재료 상품에 업소용 대용량(카다이프 1kg·피스타치오 스프레드 3kg …)이 섞여 나오고, 용량을 모르는 상품도
같은 줄에 '추천'처럼 보였다. 상품 제목에서 포장 용량을 읽어 고객이 필요한 양과 비교한다.

* 용량을 제목에서 확인한 상품만 '필요량에 맞음'이라고 말한다. 확인하지 못한 상품은 '용량 미확인'으로 따로 표시하고
  적합하다고 하지 않는다.
* 순서: 필요량을 채우는 가정용 소포장(작은 것부터) → 필요량보다 작은 포장 → 용량 미확인 → 대용량·업소용.
* 재료 형태가 다르면 같은 재료가 아니다: '피스타치오 페이스트'에 '피스타치오 스프레드'·'피스타치오 크림'을,
  '카다이프'에 '카다이프 초콜릿'을 같은 재료로 보지 않는다(목록에서 빼고 몇 개 뺐는지 말한다).
* 값은 제목에 적힌 그대로만 쓴다. 가격·배송비는 판매처 정보이고 여기서 바꾸지 않는다.
"""
from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation

# 재료의 '형태' — 이름에 있는 형태와 상품 제목의 형태가 다르면 다른 상품이다
FORMS = {
    "페이스트": r"페이스트|paste", "스프레드": r"스프레드|spread", "크림": r"(?<!생)(?<!휘핑)크림(?!치즈)",
    "가루": r"가루|분말|파우더|powder", "분태": r"분태|다이스|슬라이스", "시럽": r"시럽|syrup", "소스": r"소스|sauce",
    "오일": r"오일|(?<![가-힣])유(?![가-힣])|oil", "잼": r"(?<![가-힣])잼|jam", "퓨레": r"퓨레|퓌레|puree",
    "음료": r"음료|라떼|드링크|주스|티백|(?<=[가-힣])차(?![가-힣])",   # '볶은 보리차' is not 보리 (2026-11-01) "완제품 과자": r"쿠키|과자|스낵|케이크|타르트|마카롱|초콜릿바|쫀득쿠키|아이스크림",
    # 2026-12-28 사용자 PDF: 요리에 쓸 고구마에 구워 얼린 군고구마가 나왔다 — 익히거나 말린 것은 생재료와 다른 상품이다
    "익힌 것": r"군고구마|군밤|(?:군|구운|찐|삶은|직화)\s*(?:고구마|감자|옥수수|밤|단호박|계란|달걀)", "말랭이": r"말랭이",
    "초콜릿": r"초콜릿|초코(?!칩)",
}
_FORM_RX = {k: re.compile(v, re.I) for k, v in FORMS.items()}
BULK_RE = re.compile(r"업소용|대용량|벌크|식자재|업장용|도매|대포장|박스\s*단위")


def forms_of(text: str) -> set[str]:
    return {k for k, rx in _FORM_RX.items() if rx.search(text or "")}


def _core(name: str) -> str:
    return re.sub(r"\s*\(.*?\)\s*", "", name or "").strip()


def package(title: str) -> dict | None:
    """{'each': Decimal, 'count': int, 'total': Decimal, 'unit': 'g'|'mL'} from the title, or None when the title
    does not say one clear size ('100g/200g/500g 중 택1' → None).

    2026-12-28 사용자: 추천 카드와 비교표가 같은 상품의 용량·100g당 가격을 다르게 말했다('100g 3팩 총300g' 미확인,
    '500g 10개입'을 5kg으로) — 상품명 읽는 규칙을 추천 카드(explain) 하나로 합쳤다."""
    from app.services.chat import explain

    parsed, unit = explain.parse_weight(title or ""), "g"
    if parsed["kind"] == "none":
        parsed, unit = explain.parse_volume(title or ""), "mL"
    amount = parsed.get("weight") or parsed.get("volume")
    if not amount or parsed["kind"] not in ("single", "multiplied"):
        return None
    total = Decimal(str(amount))
    m = re.search(r"×(\d+)$", parsed["formula"] or "")
    count = int(m.group(1)) if m else 1
    return {"each": total / count, "count": count, "total": total, "unit": unit}


def _i_ga(word: str) -> str:
    """'2장' → '이', '3개' → '가'."""
    last = ord(word[-1]) - 0xAC00 if word else -1
    return "이" if 0 <= last < 11172 and last % 28 else "가"


def _fmt(value: Decimal, unit: str) -> str:
    if unit == "g" and value >= 1000:
        v, u = value / 1000, "kg"
    elif unit == "mL" and value >= 1000:
        v, u = value / 1000, "L"
    else:
        v, u = value, unit
    text = format(v.normalize(), "f") if v != v.to_integral() else format(v.to_integral(), "f")
    return text + u


def size_text(pack: dict) -> str:
    each = _fmt(pack["each"], pack["unit"])
    return each if pack["count"] == 1 else f"{each}×{pack['count']} (총 {_fmt(pack['total'], pack['unit'])})"


# the same thing spelled the way sellers spell it ('모차렐라 치즈' recipe vs '모짜렐라 피자치즈' — 2026-11-01 real run)
SPELLINGS = {"모짜렐라": "모차렐라", "모짜렐라치즈": "모차렐라치즈", "카타이피": "카다이프", "카다이피": "카다이프",
             "파마산": "파르메산", "파마산치즈": "파르메산치즈", "리코타": "리코타", "마스카포네": "마스카르포네",
             "마시멜로우": "마시멜로", "머랭": "머랭", "꾸스꾸스": "쿠스쿠스", "퀴노와": "퀴노아", "올리브오일": "올리브유"}


# 포장을 부르는 말이 판매처마다 다르다 — 레시피 '장어 통조림'에 '장어캔'·'장어 캔' 상품이 모두 빠졌다 (2026-12-04)
_SAME_WORDS = {"통조림": ("통조림", "캔", "can", "CAN", "Can"), "캔": ("캔", "통조림", "can", "CAN", "Can")}


def _spell(text: str) -> str:
    out = text or ""
    for a, b in SPELLINGS.items():
        out = out.replace(a, b)
    return out


def same_ingredient(ingredient: str, title: str) -> tuple[bool, str | None]:
    """(same?, the other form when not).  Every word of the ingredient name must be in the title (spelling variants
    allowed) and the title must not be another form of it ('피스타치오 페이스트' ≠ '피스타치오 스프레드')."""
    from app.services.commerce import kitchen_names

    if (known := kitchen_names.same(_core(ingredient), title)) is not None:      # 박력분 = 박력 밀가루, 달걀 = 대란 (2026-12-24)
        return known, None
    core = _spell(_core(ingredient))
    flat_t = re.sub(r"\s+", "", _spell(title or ""))
    forms = set(FORMS) | {"페이스트", "스프레드"}
    words = [w for w in re.split(r"\s+", core) if len(w) >= 2 and w not in forms] or [re.sub(r"\s+", "", core)]
    if not all(any(alt in flat_t for alt in _SAME_WORDS.get(w, (w,))) for w in words):
        return False, None
    if len(re.sub(r"\s+", "", core)) == 1:
        # one-letter names ('굴'): '생굴·깐굴·대굴·굴(…' yes, '굴비·굴소스' no (2026-11-06)
        ch = re.escape(re.sub(r"\s+", "", core))
        if not re.search(rf"(?:(?<![가-힣])|(?<=[생깐햇알중대소석봉])){ch}(?![가-힣])", _spell(title or "")):
            return False, None
    mine, theirs = forms_of(core), forms_of(title)
    extra = theirs - mine
    if mine and not (mine & theirs):
        return False, sorted(theirs)[0] if theirs else "형태 미표기"
    if extra:
        return False, sorted(extra)[0]
    return True, None


# 2026-12-23 사용자 PDF: 재료 '청주'에 '(청주오스코) 오후권 1인권'이 나왔다 — 지명이 같은 시설 이용권은 재료가 아니다
_TICKET = re.compile(r"입장권|이용권|관람권|탑승권|숙박권|(?:오전|오후|종일|주간|야간|\d\s*인)\s*권")

# 2027-01-01 사이트 확인: '우유'로 찾으면 묶음(200ml 24개, 1L 12개)과 용량을 모르는 상품만 왔다 — 흔한 한 팩 크기를 붙여 더 찾는다
HOME_PACKS = ("500ml", "1L")
_SMALL_USE = Decimal(200)        # 이만큼(mL)까지를 '조금 쓰는' 양으로 본다
_SPARE_MAX = 2000                # 용량을 아는 상품이 모두 클 때 그래도 보여 줄 한도 (2L·2kg)


def home_pack(title: str, need: dict) -> bool:
    """필요량을 채우는 1L 이하 낱개 한 팩인가 (같은 재료일 때만)."""
    pack = package(title or "")
    return bool(pack and pack["unit"] == "mL" and pack["count"] == 1 and Decimal(str(need["amount"])) <= pack["total"] <= 1000
                and not BULK_RE.search(title) and same_ingredient(need["name"], title)[0])


def more_words(word: str, need: dict | None, titles: list[str]) -> list[str]:
    """조금 쓰는 액체 재료인데 한 팩짜리가 하나도 없을 때 더 찾아볼 말 ('우유' → '우유 500ml', '우유 1L')."""
    need = need or {}
    if need.get("skip") or need.get("unit") != "mL" or not need.get("amount") or re.search(r"\d\s*(?:ml|l|리터)", word, re.I):
        return []
    try:
        small = Decimal(str(need["amount"])) <= _SMALL_USE
    except InvalidOperation:
        return []
    return [f"{word} {size}" for size in HOME_PACKS] if small and not any(home_pack(t, need) for t in titles) else []


_COUNT_UNITS = ("개", "알", "구", "과", "마리", "장", "쪽", "톨")


def arrange(cards: list[dict], need: dict) -> tuple[list[dict], str]:
    """Cards re-ordered and labelled for one ingredient; and one line saying what was checked.

    need = {'name', 'amount': '260'|None, 'unit': 'g'|'mL'|None, 'display': '260g', 'basis': '20개 분량'}"""
    name = need["name"]
    want = None
    if need.get("amount") and need.get("unit") in ("g", "mL"):
        try:
            want = Decimal(str(need["amount"]))
        except InvalidOperation:
            want = None
    kept, other_forms, other_items, tickets = [], {}, 0, 0
    # 2026-12-07: '생딸기' 재료의 상품명은 보통 '딸기' — 과일 앞 '생'은 떼고 견준다 ('생크림'·'생강'은 그대로)
    match_name = re.sub(r"^생\s*(?=(?:딸기|블루베리|체리|망고|키위|복숭아|귤|포도|샤인머스캣|청포도|라즈베리)$)", "", name)
    for card in cards:
        if _TICKET.search(card.get("title") or ""):
            tickets += 1
            continue
        same, form = same_ingredient(match_name, card.get("title") or "")
        if not same:
            if form:
                other_forms[form] = other_forms.get(form, 0) + 1
            else:
                other_items += 1
            continue
        title = card.get("title") or ""
        pack = package(title)
        bulk_word = bool(BULK_RE.search(title))
        if pack is None or (want is not None and pack["unit"] != need["unit"]):
            group, label = 2, "용량 미확인 — 판매처에서 용량을 확인해 주세요"
            if bulk_word:
                group, label = 3, "대용량·업소용 표기(용량 미확인)"
        else:
            total, unit = pack["total"], pack["unit"]
            big = Decimal(2000) if want is None else max(Decimal(1000), want * 5)
            # 2027-01-01: 우유 2큰술에 1L 한 팩을 '큰 포장'으로 뺐다 — 마시거나 붓는 것은 1L 한 팩까지 가정에서 흔한 포장이다
            one_bottle = unit == "mL" and pack["count"] == 1 and total <= 1000
            if bulk_word or total >= big and not one_bottle:
                group = 3
                # 2026-12-10 GPT 검토(해물파전 오징어 1kg): '업소용'으로 단정하지 않는다 — 이번 제안 필요량과의 차이만
                label = (f"포장 {size_text(pack)} — 이번 제안 필요량({need['display']})의 약 {(total / want).quantize(Decimal(1))}배인 큰 포장이에요"
                         if want else (f"대용량 {size_text(pack)} — 업소·대가족용 포장 표기" if bulk_word
                                       else f"포장 {size_text(pack)} — 큰 포장이에요"))
            elif want is None:
                group, label = 2, f"포장 {size_text(pack)} · 필요량이 정해지지 않아 비교하지 않았어요"
            elif want <= total <= max(want * 3, Decimal(500)):
                group, label = 0, f"필요 {need['display']} · 포장 {size_text(pack)} — 필요량을 채우는 가정용 소포장"
            elif total > want:
                times = (total / want).quantize(Decimal(1))
                group, label = 1, f"필요 {need['display']} · 포장 {size_text(pack)} — 필요량의 약 {times}배로 넉넉해요"
            else:
                k = math.ceil(want / total)
                group, label = 1, f"필요 {need['display']} · 포장 {size_text(pack)} — 이 포장 {k}개가 필요해요"
            card["_size"] = float(total)
        card["fit"] = {0: "fits", 1: "partial", 2: "unknown", 3: "bulk"}[group]
        card["fit_label"] = label
        card["fit_size_known"] = pack is not None
        card["_group"] = group
        kept.append(card)
    # 2026-11-12 사용자 결정: 레시피 재료는 오늘·내일 요리하려고 찾는 것 — 같은 양 적합 단계 안에서는 빠른 배송
    # (판매처의 로켓배송 표시) 상품을 먼저. 양 적합 단계(필요량 → 작은 포장 → 미확인 → 대용량)는 그대로 우선한다.
    # 2026-12-19 시험 PDF 10: 대파 100g에 2·4·10kg 포장까지 13개 — 작은 상품이 있으면 필요량의 10배 넘는 포장은 뺀다 (줄에 개수만)
    # 2027-01-01: 나머지가 모두 용량을 모르는 상품이면 용량을 아는 것 중 2L·2kg 이하인 것 세 개까지는 남긴다 (조금 쓰는 재료는 포장이 늘 10배를 넘는다)
    huge = 0
    if want is not None and any(c["_group"] < 3 for c in kept):
        big_ones = [c for c in kept if c["_group"] == 3 and c.get("_size") and Decimal(str(c["_size"])) >= want * 10]
        spare = [] if any(c["_group"] < 2 for c in kept) else sorted((c for c in big_ones if c["_size"] <= _SPARE_MAX and not BULK_RE.search(c.get("title") or "")), key=lambda c: c["_size"])[:3]
        keep2 = [c for c in kept if not any(c is b for b in big_ones) or any(c is s for s in spare)]
        huge, kept = len(kept) - len(keep2), keep2
    kept.sort(key=lambda c: (c["_group"], c["_group"] != 3 and c.get("rocket") is not True,
                             c.get("_size", 0) if c["_group"] in (0, 3) else -c.get("_size", 0)))
    for c in kept:
        c.pop("_group", None)
        c.pop("_size", None)
    basis = f"{need['basis']} 기준 " if need.get("basis") else ""
    head = (f"**{name}** — {basis}필요량 **{need['display']}**. 포장 용량을 확인해 필요량을 채우는 가정용 소포장부터 보여 드려요."
            if want is not None else
            # 2026-12-07 GPT 검토: '생딸기 8개' 처럼 개수로 적힌 필요량은 '없다'가 아니다 — 무게로 바꾸지 않고 개수 확인을 안내
            f"**{name}** — 레시피에는 **{need['display']}**{_i_ga(need['display'])} 필요해요. 상품은 중량으로 표시돼 {need['display']}{_i_ga(need['display'])} 들어 있는지는 "
            "알기 어려워요 — 상품 상세에서 과수·개수를 확인해 주세요."
            if need.get("amount") and need.get("unit") in _COUNT_UNITS and need.get("display") else
            f"**{name}** — 레시피에 비교할 수 있는 필요량이 없어(예: 약간·컵), 포장 용량만 표시했어요.")
    if not kept:                             # 2026-12-24: '소포장부터 보여 드려요'라고 하고 아래에 '찾지 못했어요'라고 했다
        head = f"**{name}** — 이번 검색에서 같은 재료로 볼 수 있는 상품을 찾지 못했어요."
    fits = sum(1 for c in kept if c["fit"] == "fits")
    unknown = sum(1 for c in kept if c["fit"] == "unknown")
    notes = []
    if kept and want is not None and not fits:
        notes.append("필요량에 맞는 가정용 포장은 찾지 못했어요")
    if unknown and not (want is None and need.get("unit") in _COUNT_UNITS):   # 개수 필요량은 위 머리말이 이미 안내
        notes.append(f"용량이 제목에 없는 {unknown}개는 적합 여부를 판단하지 않았어요")
    if other_forms:
        forms = ", ".join(f"{f} {n}개" for f, n in other_forms.items())
        notes.append(f"다른 형태 상품({forms})은 같은 재료로 보지 않아 뺐어요")
    if other_items:
        notes.append(f"재료 이름이 제목에 없는 상품 {other_items}개는 뺐어요")
    if tickets:
        notes.append(f"식품이 아닌 이용권 {tickets}개는 뺐어요")
    if huge:
        notes.append(f"필요량의 10배가 넘는 큰 포장 {huge}개는 뺐어요 — 필요하면 '대용량 {name}'{_quote(name)} 말씀해 주세요")
    return kept, head + (" " + ". ".join(notes) + "." if notes else "")


def _quote(name: str) -> str:
    """'고구마'라고 · '귤'이라고."""
    from app.services.chat.talk_gate import josa

    return josa(name, "이라고", "라고")


def _search_word(need_key: str) -> str:
    return re.sub(r"\s+", "", need_key or "")


def apply(blocks: list[dict], needs: dict | None) -> list[dict]:
    """Recipe shortage products (chat service hook): each product list is matched to the ingredient it was searched
    for, re-ordered and labelled by package size, and preceded by one line saying what was checked.
    Without needs (an ordinary shopping turn) the blocks are returned unchanged."""
    if not needs:
        return blocks
    out = []
    keys = list(needs)
    # the chat service adds exactly one block per search word, in order (a list, a 'not found' line or a warning)
    by_order = len(blocks) == len(keys)
    heading = None
    for n, block in enumerate(blocks):
        if block.get("type") != "product_list" or not isinstance(block.get("data"), dict):
            # 2026-12-09: 상품명 조건(must)이 있는 여러 재료는 칸 앞에 '**검색어**' 머리말이 붙는다 — 그 칸의 재료로 쓴다
            m = re.fullmatch(r"\*\*(.+?)\*\*", str((block.get("data") or {}).get("md") or "").strip()) \
                if block.get("type") == "text" else None
            heading = m.group(1) if m and m.group(1) in needs else heading
            out.append(block)
            continue
        items = block["data"].get("items") or []
        if by_order or heading:
            key = keys[n] if by_order else heading
            heading = None
            if needs[key].get("skip"):     # 2026-11-12: 필요량이 없는 검색어(손님이 말한 상품)는 그대로 — 다른 재료 머리말이 붙지 않게
                out.append(block)
                continue
        else:
            flat_titles = [re.sub(r"\s+", "", it.get("title") or "") for it in items]
            key = max(keys, key=lambda k: sum(_search_word(k) in t for t in flat_titles))
        kept, line = arrange([dict(it) for it in items], needs[key])
        for it in kept:
            # 2026-11-01 (after the p22 card work): the screen shows `why` first ('왜 추천했나요'), else `reason`.
            # A size read from the title is a calculation ('비교 계산'); an unknown size is a plain line, never a why.
            label = it.pop("fit_label")
            known = it.pop("fit_size_known")
            it["reason"] = label
            it.pop("reasoning", None)
            # 2026-11-12: 대용량은 추천 이유가 아니라 주의 — '왜 추천했나요'에 넣지 않고 한 줄로만
            it["why"] = [{"text": label, "basis": "calc"}] if known and it.get("fit") != "bulk" else []
            if it.get("rocket") is True and it.get("fit") != "bulk":   # 2026-11-12: 빠른 배송 표시 (도착일 약속은 아님)
                it["why"].append({"text": "쿠팡 로켓배송 표시 상품 · 도착일은 판매처에서 확인",
                                  "basis": "mall"})
            it["role"] = it["role_label"] = None
        from app.services.chat import blocks as B

        out.append(B.text(line))
        if kept:
            out.append(dict(block, data=dict(block["data"], items=kept)))
    return out
