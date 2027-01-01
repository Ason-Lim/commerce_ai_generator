"""말 순서·흔한 오타를 한 모양으로 (2026-12-11 사용자: '오렌지 셀러드 안주용'은 못 찾고 '안주용 오렌지 셀러드'는 답함).

같은 뜻이면 말 순서가 달라도 같은 길로 가게, 입구에서 한 번만 고친다:
  - 흔한 오타: 셀러드·샐러디·셀러디·샐럿 → 샐러드 (셀러리(채소)는 건드리지 않는다)
  - 쓰임 말(안주용·도시락용·캠핑용…)은 앞으로:   '오렌지 샐러드 안주용' → '안주용 오렌지 샐러드'
  - 요리 말(샐러드·무침·볶음…)은 재료 뒤로:      '샐러드 오렌지' → '오렌지 샐러드', '샐러드 안주용 해산물' → '안주용 해산물 샐러드'
  - 끝의 부탁 말(추천해 줘·만드는 법·레시피…)은 그대로 끝에 둔다.
짧은 말(부탁 말을 뺀 낱말 5개 이하)에만 쓴다. '샐러드 드레싱'처럼 요리 말 뒤가 상품 종류면 순서를 바꾸지 않는다.
"""

from __future__ import annotations

import re

_TYPO = re.compile(r"셀러드|샐러디|셀러디|샐럿(?!트)|쌜러드|샐로드")

# 쓰임 말 — 낱말 하나로 (띄어 쓴 '술 안주용'은 먼저 붙인다)
_OCCASION = re.compile(
    r"^(?:술안주용|안주용|안주로|술안주|안주|도시락용|캠핑용|파티용|홈파티용|손님상용|야식용|간식용|브런치용|피크닉용|"
    r"다이어트용|아이간식용|집들이용)$"
)
_JOIN = [
    (re.compile(r"술\s+안주"), "술안주"),
    (re.compile(r"홈\s+파티"), "홈파티"),
    (re.compile(r"손님\s*상\s*용"), "손님상용"),
    (re.compile(r"아이\s+간식용"), "아이간식용"),
    (re.compile(r"(안주|도시락|캠핑|파티|야식|간식|브런치|피크닉|다이어트|집들이)\s+용"), r"\1용"),
]

# 요리 말 — 이 낱말이 재료 앞에 오면 뒤로 보낸다
_DISH = re.compile(r"^(?:샐러드|무침|볶음|구이|찌개|전골|파스타|샌드위치|덮밥|카나페|꼬치|튀김|조림|수프|스프)$")
# 요리 말 뒤에 오면 '그 요리용 상품'이라 순서를 바꾸지 않는다 ('샐러드 드레싱'·'샐러드 소스'·'샐러드 키트')
_PRODUCT_HEAD = re.compile(r"드레싱|소스|키트|믹스|용기|채소|야채|토핑|그릇|세트|팩|가루|양념|볼")

# 끝의 부탁 말
_TAIL = re.compile(
    r"(?:\s*(?:만드는\s*(?:법|방법)|레시피|요리법|조리법|추천(?:해\s*(?:줘|주세요|줄래))?|알려\s*(?:줘|주세요)|보여\s*(?:줘|주세요)|"
    r"찾아\s*(?:줘|주세요)|어때|있어|사고\s*싶어))+\s*[?.!~]*$"
)
# 낱말이 말끝(서술)이면 순서를 바꾸지 않는다 ('샌드위치 속이에요')
_PRED = re.compile(r"(?:이에요|예요|에요|이야|이다|해요|해|줘|주세요|할래|했어|싶어|인가요|일까|는데|니까|어요|아요)$")


def normalize(text: str | None) -> str | None:
    """같은 뜻의 다른 순서·오타를 한 모양으로. 바꿀 게 없으면 받은 그대로."""
    if not text:
        return text
    t = _TYPO.sub("샐러드", text)
    m = _TAIL.search(t)
    head, tail = (t[: m.start()], t[m.start() :]) if m else (t, "")
    body = head.strip()
    for rx, rep in _JOIN:
        body = rx.sub(rep, body)
    words = body.split()
    if (
        not (1 < len(words) <= 5)
        or not all(re.fullmatch(r"[가-힣A-Za-z]+", w) for w in words)
        or any(_PRED.search(w) and not _OCCASION.match(w) for w in words)
        or any(re.fullmatch(r"말고|빼고|제외하고|대신", w) for w in words)  # '찌개 말고 다른 거'를 '말고 다른 거 찌개'로 뒤집었다 (2026-12-30)
    ):
        return t
    occ = [w for w in words if _OCCASION.match(w)]
    dish = [w for w in words if _DISH.match(w)]
    rest = [w for w in words if w not in occ and w not in dish]
    if len(dish) != 1 or not rest and not occ:
        return t if not occ else _rebuild(occ, rest + dish, tail, t)
    if any(_PRODUCT_HEAD.search(w) for w in rest) and words.index(dish[0]) < max(words.index(w) for w in rest):
        return t if not occ else _rebuild(occ, [w for w in words if w not in occ], tail, t)
    return _rebuild(occ, rest + dish, tail, t)


def _rebuild(occ: list[str], body: list[str], tail: str, fallback: str) -> str:
    out = " ".join(occ + body)
    return (out + tail) if out else fallback


def occasion(text: str | None) -> str | None:
    """정리된 말 앞의 쓰임 말 ('안주용 오렌지 샐러드' → '안주용')."""
    w = (normalize(text) or "").split()
    return w[0] if w and _OCCASION.match(w[0]) else None


_RECIPE_WORD = re.compile(r"레시피|만드는\s*(?:법|방법)|요리법|조리법|어떻게\s*만들")


def split_occasion(text: str | None) -> tuple[str | None, str | None, bool]:
    """(검색에 쓸 말, 쓰임 말, 요리 말이 있나). 레시피를 묻는 말이면 쓰임 말을 그대로 둔다(AI 레시피가 쓰임을 반영).
    상품을 찾는 말이면 쓰임 말은 검색어에서 빼고 따로 알린다 — '안주용'은 상품명에 잘 붙지 않는 말이다."""
    t = normalize(text)
    occ = occasion(t)
    if not occ or _RECIPE_WORD.search(t or ""):
        return t, None, False
    core = t[len(occ) :].strip()
    if not core or not re.search(r"[가-힣A-Za-z]{2,}", _TAIL.sub("", core)):
        return t, None, False
    has_dish = any(_DISH.match(w) for w in _TAIL.sub("", core).split())
    return core, occ, has_dish


# 2026-12-31 야식 카드: '야식으로 먹을 만두 추천해줘'를 '야식'으로 찾고, '오늘 밤 야식으로 잔치국수 레시피'를 '밤 야식 잔치국수'라는
#   새 요리로 만들었다. '오늘 한국-예멘 경기 보면서 먹을 치킨'은 '경기'를 산지로 읽었다 — 언제 먹는지는 떼고 식품 이름으로 읽는다.
_WHEN_LEAD = re.compile(
    r"^(?:(?:오늘|지금|이따|내일|주말에?)\s*)?(?:(?:밤|저녁)에?\s*)?"
    r"(?:(?:야식|밤참)(?:으로|용으로|용)|(?:\S+\s+)?(?:경기|축구|야구|영화|드라마)[를을]?\s*(?:보면서|볼\s*때))\s*"
    r"(?:(?:간단히|간단하게|가볍게|혼자|같이)\s*)?(?:(?:해\s*)?먹을|먹기\s*좋은|좋은|쟁여\s*둘)?\s*(?=[가-힣A-Za-z])"
)


def drop_when(text: str | None) -> str | None:
    """앞의 '야식으로 (먹을)'·'경기 보면서 (먹을)'를 뗀다. 바로 뒤가 아는 식품 이름일 때만 — '야식으로 뭐 먹지'는 그대로."""
    m = _WHEN_LEAD.match(text or "")
    if not m:
        return text
    from app.services.chat import search_gate

    rest = text[m.end() :].strip()
    first = re.split(r"[\s,.!?~]", rest, maxsplit=1)[0]
    generic = re.fullmatch(r"간식|음식|메뉴|요리|거|것|반찬|안주|야식|밀키트|간편식|재료", first)
    return rest if first and not generic and search_gate.known_food(first) else text


# 2026-12-15 사용자 PDF('파스키에 팬케이ㅡ'): 덜 친 낱자(ㅡ·ㅋ…)가 검색어에 그대로 들어가 엉뚱한 상품이 나왔다.
# 낱말 끝의 낱자는 떼고, 남은 말로 시작하는 식품 낱말이 하나뿐이면 그 말로 채운다 ('팬케이ㅡ' → '팬케이크').
_JAMO_TAIL = re.compile(r"([가-힣A-Za-z]{2,})([ㄱ-ㅎㅏ-ㅣ]+)(?=$|[\s,.!?~])")
_STRAY_JAMO = re.compile(r"(?<![ㄱ-ㅎㅏ-ㅣ])[ㄱ-ㅎㅏ-ㅣ](?![ㄱ-ㅎㅏ-ㅣ])")    # 따로 떨어진 낱자 하나 ('ㅋㅋ'·'ㅠㅠ'는 둠)
_COMMON_FOODS = ("팬케이크", "핫케이크", "케이크", "치즈케이크", "샐러드", "소시지", "베이글", "크루아상", "마카롱", "브리오슈",
                 "스테이크", "파스타", "스파게티", "크로플", "와플", "도넛", "머핀", "쿠키", "티라미수", "에끌레어", "타르트",
                 "카스테라", "바게트", "식빵", "요거트", "그래놀라", "아보카도", "블루베리", "딸기", "바나나", "토마토")


def _food_words() -> set[str]:
    try:
        from app.services.commerce import coupang_gaps

        words = set(coupang_gaps.vocab())
    except Exception:  # noqa: BLE001
        words = set()
    return words | set(_COMMON_FOODS)


def fix_jamo(text: str | None) -> tuple[str | None, tuple[str, str] | None]:
    """(고친 말, (원래 낱말, 고친 낱말) 또는 None). 낱자가 없으면 받은 그대로."""
    if not text or not re.search(r"[ㄱ-ㅎㅏ-ㅣ]", text):
        return text, None
    m = _JAMO_TAIL.search(text)
    if m:
        stem = m.group(1)
        cands = sorted(w for w in _food_words() if w.startswith(stem) and len(stem) < len(w) <= len(stem) + 2)
        word = cands[0] if len(cands) == 1 else stem
        return text[: m.start()] + word + text[m.end() :], (m.group(0), word)
    if _STRAY_JAMO.search(text):
        fixed = re.sub(r"\s{2,}", " ", _STRAY_JAMO.sub("", text)).strip()
        return fixed, None
    return text, None


def ro(word: str) -> str:
    """'로'·'으로' — 받침 없음·ㄹ받침이면 '로'."""
    c = (word or " ")[-1]
    if not ("가" <= c <= "힣"):
        return "로"
    j = (ord(c) - 0xAC00) % 28
    return "로" if j in (0, 8) else "으로"
