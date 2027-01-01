"""찾은 식품 그대로인 상품을 먼저 — 가공한 상품·다른 부위·다른 보관 상태는 뒤로 (2026-12-24 사용자).

실제 쿠팡 검색 44가지로 재 보니 이름 일부만 겹치거나 단가가 싸다는 이유로 1번이 된 상품이 있었다: '마늘'에 다진마늘, '한우 안심'에 안심이
없는 선물세트와 등심, '오징어'에 마른안주, '닭다리살'에 오븐구이, '냉장 삼겹살'에 냉동 삼겹살, '삼겹살'에 오겹살.
상품을 없애지 않는다. 까닭(off_ask)만 붙이고, explain.choose 가 맞는 상품을 먼저 고른 뒤 그 뒤에 둔다. 상품명만 본다.
과일은 asked_for.fresh_fruit 가 본다. 손님이 가공한 것이나 쓰임(다진 마늘, 오징어 안주)을 말했으면 보지 않는다.
"""

from __future__ import annotations

import re

from app.services.commerce import label_mark, made_out, main_food, ready_dish

_VEG = (
    "고구마|감자|토마토|마늘|양파|버섯|배추|브로콜리|무|단호박|호박|당근|오이|시금치|상추|깻잎|대파|쪽파|부추|고추|파프리카|"
    "피망|가지|콩나물|숙주|미나리|생강|연근|우엉|도라지|더덕|아스파라거스|셀러리|비트"
).split("|")
_FISH = (
    "오징어|고등어|갈치|삼치|꽁치|조기|연어|참치|대구|명태|가자미|광어|우럭|방어|새우|꽃게|대게|전복|굴|홍합|바지락|가리비|"
    "꼬막|낙지|주꾸미|문어|한치|장어"
).split("|")
_CHICKEN = "닭다리살|닭안심|닭날개|닭봉|닭다리|닭정육|닭볶음탕용".split("|")

_COMMON = (
    r"통조림|병조림|캔(?![가-힣])|밀키트|간편식|아침\s*대용|[가-힣]+조림(?!용)|볶음(?!용|탕용)|튀김(?!용)|분말|가루(?!\s*용)|스낵|과자|칩(?![가-힣])|안주"
)
_VEG_MADE = re.compile(
    _COMMON + r"|다진|간\s*마늘|빻은|분쇄|흑마늘|말랭이|건조|말린|건표고|건고추|무말랭이|시래기|우거지|절임|절인|장아찌|피클|"
    r"김치(?!\s*(?:용|거리))|깍두기|단무지|쌈무|무쌈|즙(?!\s*용)|진액|농축|(?:주스|쥬스)(?!\s*(?:청?용|과))|퓨레|퓌레|페이스트|"
    r"케첩|소스|스프|수프|구운|군고구마|군단호박|맛탕|빵|라떼|전분|환(?![가-힣])|[가-힣]{2,}(?<!의)맛(?![가-힣])"
)
_FISH_MADE = re.compile(
    _COMMON + r"|구운|직화|맥반석|철판\s*구이|버터\s*구이|마른|건조|말린|숏\s*바디|스틱|쫄쫄이|쫀드기|진미|훈제|젓갈|"
    r"땅콩|(?:바베큐|바비큐|[Bb][Bb][Qq])\s*(?:[가-힣]+\s*)?오징어|페스츄리|오다리|꽃\s*보다\s*오징어|"      # 2026-12-28 사이트: '오징어' 첫 답이 간식 셋이었다
    r"[가-힣]*젓(?![가-힣])|어묵|게장|새우장|장조림|돌려\s*먹는|소스|양념|까스|커틀릿|(?<!구룡)(?<![김목마])포(?![가-힣])"      # 구룡포·목포는 산지다
)
_CHICKEN_MADE = re.compile(
    _COMMON + r"|오븐|직화|그릴드|숯불|훈제|소스|양념|스테이크|바로\s*먹는|데우|완조리|식단|치킨|너겟|강정|소시지|"
    r"[가-힣]{2,}(?<!의)맛(?![가-힣])"
)
# 손님이 만든 것이나 다른 쓰임을 말한 문장 — 상품명 거르기를 하지 않는다
_OTHER_USE = re.compile(r"안주|간식|반찬|디저트|마실|마시는|요리된|조리된|영양제|건강식품|이유식|도시락|선물")

# 부위: 손님이 말한 이름 → 상품명에 있어야 할 표기
_CUTS = {
    "삼겹살": ("삼겹",), "오겹살": ("오겹",), "목살": ("목살", "목심"), "목심": ("목심", "목살"), "항정살": ("항정",),
    "가브리살": ("가브리",), "갈매기살": ("갈매기",), "앞다리살": ("앞다리", "전지"), "뒷다리살": ("뒷다리", "후지"),
    "등갈비": ("등갈비", "쪽갈비", "백립"), "꽃등심": ("꽃등심",), "등심": ("등심",), "안심": ("안심",), "채끝": ("채끝",),
    "양지": ("양지",), "사태": ("사태",), "차돌박이": ("차돌",), "우삼겹": ("우삼겹",), "부채살": ("부채",), "살치살": ("살치",),
    "치마살": ("치마",), "업진살": ("업진",), "토시살": ("토시",), "안창살": ("안창",), "제비추리": ("제비추리",), "우둔": ("우둔",),
}  # fmt: skip
_CUT_WORDS = "|".join(sorted({"오겹살", *(k for k in _CUTS)}, key=len, reverse=True))
_CUT_MADE = re.compile(r"소스|양념|밀\s*키트|찌개|국밥|탕(?![가-힣])|까스|카츠|커틀릿|스테이크|도시락|김밥|볶음|육포|장조림")
# '농협안심한우'의 안심은 부위가 아니라 상표다
_CUT_BRAND = re.compile(r"안심\s*한우|농협\s*안심|안심\s*(?:하고|먹거리|포장|배송)|미삼겹")
# 2026-12-25 사용자: '양갈비'에 배 쪽 '램 플랩' 2kg 이 단가가 싸서 1번이었다. 갈비처럼 구워 먹는 것은 랙(숄더랙·프렌치랙)·찹이다
_LAMB_RIB = re.compile(r"(?:양|램|양고기)갈비$")
_LAMB_RACK = re.compile(r"(?<![가-힣])(?:양|램)?\s*(?:숄더|프렌치|프랜치)?\s*(?:랙|렉)(?![가-힣])|숄더\s*[랙렉]|프[렌랜]치\s*[랙렉]|찹(?!쌀)|촙|\brack|\bchop", re.I)
_LAMB_OTHER = re.compile(r"플랩|\bflaps?\b|늑간살?|갈[비빗]\s*살(?!코기|이)", re.I)      # '갈비'라고 함께 적혀 있어도 다른 부위
# 2026-12-26 사용자: '참기름'에 '참고소한기름' 1.8L 가 100ml당 값이 싸서 1번이었다. 참기름·들기름이라고 적지 않은 기름은 다른 기름일 수 있다
_SESAME = {"참기름": re.compile(r"참기름|참깨\s*기름|참깨유"), "들기름": re.compile(r"들기름|들깨\s*기름|들깨유")}
_OIL_MADE = re.compile(r"향미유|맛\s*기름|(?:참|들)기름\s*(?:맛|향(?![가-힣]))|김밥|(?:조미|도시락|재래|구운|파래|돌|곱창|전장|식탁)\s*김|[가-힣]*김\s*\d+\s*(?:봉|매|개)|"
                       r"소스|드레싱|막국수|비빔(?:면|장)")
# 2026-12-28 사이트: '쫄면'에 '쫄면장 소스 2kg'이 100g당 값이 싸서 1번이었다. '소스 포함'·'2인분'은 면이 든 상품이다
_NOODLE = re.compile(r"(?:쫄면|냉면|막국수|비빔면|칼국수|우동|메밀국수|잔치국수|비빔국수|쌀국수|파스타|스파게티)$")
_NOODLE_IN = re.compile(r"포함|동봉|\d\s*인|면\s*\d|사리|생면|건면|밀키트|세트|\+")
# 2027-01-02 사용자: '튀김용 새우'에 새우머리 1kg 이 100g당 값이 싸서 1번이었다 — 먹는 몸통이 아니라 떼어 낸 부위만 파는 상품은 뒤로.
# 식품마다 따로 적지 않는다: 찾은 식품 이름 바로 뒤에 부위 이름이 붙은 것만 본다 ('새우머리'·'연어 껍질'·'고구마줄기'·'표고버섯 기둥')
_PART = (
    "머리|대가리|내장|껍질|껍데기|꼬리|지느러미|아가미|잡?뼈|등뼈|서더리|곤이|알집|알|눈알|수염|"
    "줄기|잎|순|씨|쫑|종|뿌리|꼭지|기둥|밑동|심지|자투리|꽁지"
)
_SEA_PART = "다리|발|집게발"      # 수산물만 — 닭다리는 살코기다
_MEAT_PART = "머릿?고기|사골|우족|족|발|목뼈|간|허파|염통|똥집|근위|껍데기살"      # 고기만
# '껍질째'·'머리 제거'·'내장 포함'·'씨 없는' — 부위가 붙어 있거나 떼어 냈다는 말이지 부위만 파는 것이 아니다
_PART_KEPT = (
    r"(?:을|를|이|은|도|까지|가|는)?\s*(?:제거|없|뺀|빼|벗|깐|손질|째|채로|포함|있|붙|절단|자른|잘라|따낸|딴|분리|발라|발린|무첨가|가능|활용|\+|&|/|,?\s*몸통|와\s|과\s|및\s|(?:곰탕|설렁탕|국물|육수|탕)(?!\s*용))"      # 끝은 끓여 낸 국물 상품이다
)
# 부위가 곧 그 식품인 것 — 잎채소의 잎, 줄기채소의 줄기, 뿌리채소의 뿌리
_IS_PART = {
    "잎": re.compile(r"(?:상추|배추|양배추|시금치|케일|부추|바질|민트|루꼴라|로메인|치커리|쌈채소|깻잎|허브|청경채|미나리|고수|파슬리|차|녹차)$"),
    "줄기": re.compile(r"(?:셀러리|샐러리|아스파라거스|미나리|공심채|쪽파|대파|송이|콩나물)$"),
    "뿌리": re.compile(r"(?:도라지|더덕|인삼|수삼|홍삼|산삼|연근|우엉|당근|마|칡|생강|비트|콜라비)$"),
    "순": re.compile(r"(?:두릅|엄나무|오가피|음나무|가죽|옻|참죽|아스파라거스)$"),
    "종": re.compile(r"(?:과일|채소|야채|버섯|나물|김치|치즈|빵|떡|과자|차|반찬)$"),
}
_TAILS = re.compile(r"(?:추천|찾아|보여|골라)\S*$")


def _item(word: str, items: list[str]) -> str | None:
    """'밤고구마' → '고구마'. 한 글자 식품(무·굴)은 그 낱말일 때만."""
    hits = [x for x in items if word == x or (len(x) > 1 and word.endswith(x))]
    return max(hits, key=len) if hits else None


def reader(query: str | None, text: str | None):
    """상품명 → 뒤에 둘 까닭(없으면 None)을 돌려주는 함수. 이 검색에 볼 것이 없으면 None."""
    query, text = made_out.strip(query), made_out.strip(text)       # '마른안주 말고 오징어' (2026-12-24)
    words = [w for w in re.split(r"[^가-힣A-Za-z0-9+]+", _TAILS.sub("", query or "")) if w]
    said = f"{query or ''} {text or ''}"
    if not words:
        return None
    last = words[-1]
    checks = []
    if against := label_mark.reader(query, text):       # '무염버터'에 가염버터가 섞였다 (2026-12-30)
        checks.append(against)
    stored = next((s for w in words for s in ("냉장", "냉동") if re.match(rf"{s}(?!고|실)", w)), None)  # '냉장삼겹살'
    if stored == "냉장":
        checks.append(lambda t: "냉장을 찾으셨는데 상품명에 냉동 표기가 있어요" if "냉동" in t and "냉장" not in t else None)
    elif stored == "냉동":
        checks.append(lambda t: "냉동을 찾으셨는데 상품명에 냉장 표기가 있어요" if "냉장" in t and "냉동" not in t else None)
    cut = next((c for c in sorted(_CUTS, key=len, reverse=True) if last.endswith(c)), None)
    if cut and not _CUT_MADE.search(said):
        if "한우" in said and not re.search(r"한우\s*(?:말고|아니|빼)", said):
            checks.append(lambda t: "상품명에 '한우' 표기가 없어요" if "한우" not in t else None)
        checks.append(lambda t: _other_cut(t, cut))
    if oil := next((o for o in _SESAME if last.endswith(o)), None):
        checks.append(lambda t: _other_oil(t, oil, said))
    if (noodle := _NOODLE.search(last)) and not re.search(r"소스|양념|육수|장(?![가-힣])", said):
        checks.append(lambda t: _noodle_sauce(t, noodle.group(0)))
    if _LAMB_RIB.search("".join(words)) and not _CUT_MADE.search(said):
        checks.append(_other_lamb)
    for items, made in ((_VEG, _VEG_MADE), (_FISH, _FISH_MADE), (_CHICKEN, _CHICKEN_MADE)):
        if (item := _item(last, items)) and not made.search(said) and not _OTHER_USE.search(said):
            checks.append(lambda t, item=item, made=made: _made(t, item, made))
            break
    if not _OTHER_USE.search(said) and (part := _part_reader(last, said)):
        checks.append(part)
    if dish := ready_dish.reader(last, said):       # 목록에 없는 식품도 — '매생이'에 매생이굴국이 1번이었다 (2026-12-29)
        checks.append(dish)
    if last in ("떡", "김", "면") and len(words) > 1 and main_food.dish_item(last, " ".join(words[-2:])):
        # '떡국 떡'에 이름만으로는 쓰임을 알 수 없는 '순쌀떡 2kg'이 1번이었다 — '떡국'이 적힌 것 먼저 (2026-12-29)
        checks.append(lambda t, dish=words[-2]: None if dish in re.sub(r"\s", "", t) else f"상품명에 '{dish}' 표기가 없어요")
    if other_tteok(query, "", said) is not None:
        checks.append(lambda t: other_tteok(query, t, said) or None)
    if not checks:
        return None
    return lambda title: next((why for f in checks if (why := f(title or ""))), None)


def _siot(word: str) -> str:
    """'고추' → '고춧' ('고춧잎'). 받침이 있으면 그대로."""
    return word if _closed(word) else word[:-1] + chr(ord(word[-1]) + 19)


def _part_reader(last: str, said: str):
    """상품명 → '떼어 낸 부위만 파는 상품'인 까닭. 손님이 부위를 말했으면 None."""
    if not re.fullmatch(r"[가-힣]+", last):
        return None
    sea = _item(last, _FISH)
    name = sea or _item(last, _VEG) or last
    meat = re.search(r"(?:소|쇠|돼지|닭|오리|양)고기$|(?:한우|한돈|육우|닭|오리)$", last)
    if meat:
        name = re.sub(r"고기$", "", meat.group(0))
    parts = _PART + (f"|{_SEA_PART}" if sea else f"|{_MEAT_PART}" if meat else "")
    parts = "|".join(sorted(parts.split("|"), key=len, reverse=True))
    kept = rf"(?:[\s,/·&+]*(?:{parts}))*{_PART_KEPT}"       # '머리 내장 제거'
    told = re.sub(rf"(?:{parts}){kept}", " ", said)
    names = "|".join(dict.fromkeys(re.escape(n) for n in (name, _siot(name))))
    edge = r"(?<![가-힣])" if len(name) == 1 else ""
    glued = re.compile(rf"{edge}(?:{names})\s?(?P<part>{parts})(?![가-힣])(?!{kept})")
    if glued.search(told) or re.search(rf"(?<![가-힣])(?:{parts})(?:만|로|을|를|도|이|가|은|는)?(?![가-힣])", told):
        return None
    if re.fullmatch(rf".+(?:{parts})", last) and name == last:      # '고구마줄기'·'닭발' — 찾는 것이 부위다
        return None

    def look(title: str) -> str | None:
        for m in glued.finditer(title):
            if not ((own := _IS_PART.get(m["part"])) and own.search(name)):
                return f"상품명에 '{m.group(0).strip()}' 표기가 있어요. {last}의 일부 부위만 파는 상품으로 보여요"
        return None

    return look


# 2026-12-29 사이트: '조랭이떡'의 추가 후보에 꿀떡이 섞였다 — 국이나 떡볶이에 넣는 떡과 그대로 먹는 떡은 다른 떡이다
_COOK_TTEOK = re.compile(r"떡국\s*떡|조랭이|가래떡|떡볶이\s*떡|(?<!찹)쌀떡볶이|밀떡")
_EAT_TTEOK = re.compile(r"꿀떡|송편|인절미|찹쌀떡|모찌|경단|시루떡|백설기|절편|술떡|증편|바람떡|망개떡|오메기떡|두텁떡|찰떡|약밥")


def other_tteok(query: str | None, title: str, said: str = "") -> str | None:
    """국·떡볶이용 떡을 찾았는데 상품명이 간식 떡이면 까닭, 아니면 ''. 국·떡볶이용 떡을 찾은 것이 아니면 None."""
    if not _COOK_TTEOK.search(query or "") or _EAT_TTEOK.search(f"{query} {said}"):
        return None
    if (m := _EAT_TTEOK.search(title)) and not _COOK_TTEOK.search(title):
        return f"상품명에 '{m.group(0)}' 표기가 있어요. 찾으신 떡과 다른 떡으로 보여요"
    return ""


def is_raw_food(word: str) -> bool:
    """이름 하나로 된 과일·채소·수산물인가 — '블루베리'를 '베리'로 잘라 다른 열매를 찾지 않게."""
    from app.services.commerce.asked_for import FRUITS

    return word in FRUITS or word in _VEG or word in _FISH


def _made(title: str, item: str, made: re.Pattern) -> str | None:
    if m := made.search(title):
        return f"상품명에 '{m.group(0).strip()}' 표기가 있어요. 손질하지 않은 {item}{'이' if _closed(item) else '가'} 아니라 가공한 상품으로 보여요"
    if made is _FISH_MADE and re.search(re.escape(item) + r"\s*구이(?!\s*용)", title):
        return f"상품명에 '{item}구이' 표기가 있어요. 이미 구운 상품으로 보여요"
    return None


def _noodle_sauce(title: str, noodle: str) -> str | None:
    if _NOODLE_IN.search(title) or not (m := re.search(rf"{noodle}\s*(?:용\s*)?(?:장|소스|양념장|비빔장|양념|육수)(?![가-힣])", title)):
        return None
    return f"상품명에 '{m.group(0)}' 표기가 있어요. 면이 아니라 소스나 육수로 보여요"


def _other_cut(title: str, cut: str) -> str | None:
    flat = _CUT_BRAND.sub(" ", title)
    if any(w in flat for w in _CUTS[cut]):
        return None
    if m := re.search(_CUT_WORDS, flat):
        return f"상품명이 '{m.group(0)}'이에요. 찾으신 {cut}{'과' if _closed(cut) else '와'} 다른 부위예요"
    return f"상품명에 '{cut}' 표기가 없어요. 어느 부위인지 판매처에서 확인해 주세요"


def _other_oil(title: str, oil: str, said: str) -> str | None:
    if not _SESAME[oil].search(re.sub(r"(참|들)\s+기름", r"\1기름", title)):
        return f"상품명에 '{oil}' 표기가 없어요. {oil}이 아닌 다른 기름일 수 있으니 판매처에서 원재료를 확인해 주세요"
    if (m := _OIL_MADE.search(title)) and not _OIL_MADE.search(said):
        return f"상품명에 '{m.group(0).strip()}' 표기가 있어요. {oil}과 다른 상품으로 보여요"
    return None


def _other_lamb(title: str) -> str | None:
    if _LAMB_RACK.search(title):
        return None
    if m := _LAMB_OTHER.search(title):
        return f"상품명에 '{m.group(0).strip()}' 표기가 있어요. 구이용 양갈비(숄더랙·프렌치랙)와 다른 부위로 보여요"
    return None if "갈비" in title else "상품명에 '갈비' 표기가 없어요. 어느 부위인지 판매처에서 확인해 주세요"


def _closed(word: str) -> bool:
    return (ord(word[-1]) - 0xAC00) % 28 > 0


def _variety(query: str | None) -> str | None:
    """찾는 말에 적힌 품종 이름 — '감홍 사과' → '감홍'."""
    from app.services.chat import first_read

    name = first_read.variety(made_out.strip(query) or "")
    return name.split()[0] if name else None


def _bare(card: dict) -> str:
    return "".join((card.get("title") or "").split())


# 2026-12-26 실제 사이트: '곰곰 밀푀유나베 밀키트'에 감바스 밀키트가 1번이었다 — '밀키트'만 겹쳐도 같은 상품으로 견줬다
_KIT_END = re.compile(r"^(.+?)\s*밀\s*키트$")
_KIT_ANY = re.compile(
    r"\d|인분|^(?:추천|인기|간편|간단|간편한|간단한|캠핑|집들이|홈파티|파티|가성비|저렴한|싼|맛있는|좋은|냉동|냉장|신선|프리미엄|"
    r"대용량|소용량|가족|혼밥|1인|요리|음식|식사|저녁|점심|아침|야식|안주|국물|한식|중식|일식|양식|매운|매콤한|안|유명|신상|선물)$"
)


def _kit_words(query: str | None, text: str | None) -> list[str]:
    """밀키트 앞에 적은 말. 검색어에서 '밀키트'가 빠졌으면('된장찌개') 손님 문장에 '된장찌개 밀키트'가 있을 때만."""
    q = " ".join(_TAILS.sub("", query or "").split())
    if m := _KIT_END.match(q):
        return m[1].split()
    return q.split() if q and re.search(re.escape(q) + r"\s*밀\s*키트", " ".join((text or "").split())) else []


def kit_dish(query: str | None, text: str | None = None) -> str | None:
    """'곰곰 밀푀유나베 밀키트' → '밀푀유나베'. 요리 이름이 없으면('캠핑 밀키트') None."""
    word = next(reversed(_kit_words(query, text)), "")
    return word if re.fullmatch(r"[가-힣A-Za-z]{2,}", word) and not _KIT_ANY.search(word) else None


def _kit_none(cards: list[dict], query: str, text: str | None) -> str | None:
    """찾은 요리나 직접 적은 상품 이름이 상품명에 하나도 없을 때의 안내."""
    from app.services.chat import explain

    if not cards or not (dish := kit_dish(query, text)):
        return None
    if not any(dish in _bare(c) for c in cards):
        return f"상품명에 **'{dish}'** 표기가 있는 밀키트는 이번 검색에 없었어요. 아래는 다른 요리예요"
    names = [w for w in _kit_words(query, text)[:-1] if len(w) > 1 and not _KIT_ANY.search(w)]
    if names and not explain._ASKING.search(text or "") and (gone := [w for w in names if not any(w in _bare(c) for c in cards)]):
        return f"상품명에 **'{' '.join(gone)}'** 표기가 있는 {dish} 밀키트는 이번 검색에 없었어요. 아래는 다른 상품이에요"
    return None


def _no_against(cards: list[dict], query: str | None, text: str | None) -> list[dict]:
    """반대 표기 상품('무염버터'에 가염버터)은 남는 상품이 셋 이상이면 목록에서도 뺀다. 셋이 안 되면 까닭을 적어 뒤에 둔다."""
    look = label_mark.reader(query, text)
    left = [c for c in cards if not look(c.get("title") or "")] if look else cards
    return left if len(left) >= 3 else cards


def mark(cards: list[dict], query: str | None, text: str | None) -> list[dict]:
    """맞지 않는 상품에 off_ask(까닭)를 붙인다. 상품과 순서는 그대로."""
    from app.services.chat import first_traits, with_food

    cards = with_food.mark(cards)       # '참송이버섯과 구워 먹을 소고기'의 선물세트·국거리 (2026-12-26)
    look = reader(query, text)
    if (kind := _variety(query)) and any(kind in _bare(c) for c in cards):      # '감홍 사과'에 부사가 1번이었다 (2026-12-24)
        cards = [c if kind in _bare(c) else dict(c, off_ask=f"상품명에 '{kind}' 표기가 없어요") for c in cards]
    if (dish := kit_dish(query, text)) and any(dish in _bare(c) for c in cards):
        cards = [c if dish in _bare(c) else dict(c, off_ask=f"상품명에 '{dish}' 표기가 없어요") for c in cards]
    if look is None:
        return first_traits.mark(cards)
    cards = _no_against(cards, query, text)
    cards = [dict(c, off_ask=why) if (why := look(c.get("title") or "")) else c for c in cards]
    return first_traits.mark(cards)  # 앞에서 말한 '양념 안 된'·'개별 포장'도 (2026-12-24, 첫 문장 읽기 시험판이 적었을 때만)


def none_note(cards: list[dict], query: str, text: str | None = None) -> str | None:
    """받은 상품이 모두 맞지 않으면 추천처럼 보이지 않게 먼저 밝힌다."""
    from app.services.chat import first_traits

    if cards and (kind := _variety(query)) and not any(kind in _bare(c) for c in cards):
        return f"상품명에 **'{kind}'** 표기가 있는 상품은 이번 검색에 없었어요. 아래는 다른 품종일 수 있으니 상세 페이지에서 확인해 주세요"
    if kit := _kit_none(cards, query, text):
        return kit
    if not cards or not all(c.get("off_ask") for c in cards):
        return first_traits.unseen(cards)
    if first_traits.WANT.get():
        return "말씀하신 조건에 모두 맞는다고 상품명으로 확인되는 상품이 없었어요. 어긋난 점을 상품마다 적어 두었어요"
    if (look := label_mark.reader(query, text)) and all(look(c.get("title") or "") for c in cards):
        return f"찾으신 **{query}** 상품이 이번 검색에 없었어요. 아래는 상품명에 반대되는 표기가 있는 상품이에요"
    return f"상품명으로 찾으신 **{query}**{'이라고' if _closed(query) else '라고'} 확인되는 상품이 없었어요. 아래는 가공했거나 부위·보관이 다른 상품이에요"
