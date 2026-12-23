"""검색 전 문 — '식품 이름이 없는 말'은 찾지 않는다 (2026-12-19, GPT 구조 제안 '해석하지 못한 문장을 검색어로 보내는 기본 경로를 없앤다').

시험 PDF 7~12에서 되풀이된 공통 원인: '사고'·'비슷한 것'·'방금'·'살지'·'처음'·'정한'·'총 .'·'다른'·'재료 목록'·
'마음에 드는 게 없네'가 검색어가 됐다. 낱말마다 막던 목록(service._TIME_WORDS·_TALK_WORDS, dish_ctx.FUNCTION_WORDS)을
한 곳에서 같이 보고, 거기에 '꾸밈·동사 꼴' 판단과 '문장부호뿐인 검색어'를 더한다.

- before(text): 검색(쿠팡 호출) **전에** — 문장의 낱말이 모두 기능어·꾸밈말이면 찾지 않는다.
- after(query): 검색어를 뽑은 뒤 — 검색어가 기능어·꾸밈말뿐이면 보여 주지 않는다.
식품 이름표(키워드 태그 표)에 있는 말은 끝 모양이 동사 같아도 식품으로 본다 ('가지'·'누룽지'). AI 호출 없음.
"""

from __future__ import annotations

import re

# 대화를 잇거나 상태·행동을 말하는 낱말 (시험 PDF 7~12에서 검색어가 된 말 포함)
META = {
    "혼자",
    "그래",
    "가정용",
    "정정할게",
    "실제",
    "편의점",
    "무게",
    "추가",
    "드실",
    "배송",
    "도수",
    "식감",
    "제철인",
    "오는",
    "주말에",
    "사고",
    "살지",
    "살까",
    "사도",
    "살게",
    "살래",
    "사려고",
    "정한",
    "정해진",
    "정한것",
    "말한",
    "얘기한",
    "고른",
    "총",
    "전체",
    "합쳐서",
    "모두",
    "비슷한",
    "비슷한것",
    "다른",
    "다른거",
    "나머지",
    "소량",
    "조금",
    "조금만",
    "대량",
    "재료",
    "목록",
    "리스트",
    "재료목록",
    "마음",
    "마음에",
    "드는",
    "게",
    "없네",
    "없어",
    "별로",
    "별로네",
    "별로야",
    "별로다",
    "다",
    "그만",
    "취소",
    "비교",
    "비교해",
    "정리",
    "정리해",
    "요약",
    "추천",
    "추천한",
    "추천해",
    "보여",
    "보여줘",
    "알려",
    "알려줘",
    "찾아",
    "찾아줘",
    "것",
    "거",
    "걸",
    "건",
    "하나",
    "하나만",
    "둘",
    "두",
    "개",
    "중",
    "중에",
    "둘중",
    "왜",
    "덜",
    "더",
    "제일",
    "가장",
    "처음",
    "먼저",
    "방금",
    "아까",
    "다시",
    "그냥",
    "일단",
    "참고",
    "후보",
    "참고후보",
    "맞는",
    "조건",
    "따로",
    "같은",
    "오늘은",
    "이제",
    "그런데",
    "근데",
    "대신",
    "그럼",
    "그러면",
    "아니",
    "네",
    "응",
    "좋아",
    "괜찮아",
    "돼",
    "할게",
    "할래",
    "맛볼",
    "맛보기",
    "맛만",
    "먹을",
    "먹는",
    "드실",
    "줄",
    "부담",
    "부담돼",
    "넉넉해도",
    "많아도",
    "줘",
    "주세요",
    "해",
    "해줘",
    "예산",
    "판단",
    "설명",
    "수",
    "있게",
    "내가",
    "제가",
    "먹는데",
    "양",
    "많으면",
    "적으면",
    "이",
    "그",
    "저",
    "안",
    "못",
    "검색",
    "말고",
    "빼고",
    "원",
    "만원",
    "천원",
    "돼요",
    "있어요",
    "필요해",
    "필요",
    "어때",
    "뭐야",
    "뭐지",
}
# 2026-12-20 Gemini 평가 문장(처음 보는 문장)에서 '남들'·'괜히'·'혹시'로 상품을 찾았다 — 찾는 말(추천·있나요)이 함께 있어
#   부드러운 관문을 건너뛰었다. 문장을 외우지 않고, 어떤 문장에서도 식품 이름이 될 수 없는 **닫힌 낱말 무리**를 막는다:
#   부사·이음말 / 사람 가리키는 말 / 대화·목록을 가리키는 말
CLOSED = {
    # 부사·이음말
    "혹시", "괜히", "그냥", "걍", "진짜", "정말", "완전", "아까", "방금", "지금까지", "이전", "예전", "처음", "다음", "이제", "일단", "근데", "그런데",
    "그래서", "그럼", "아무튼", "암튼", "혹은", "또", "좀", "막", "딱", "굳이", "차라리", "아예", "오히려", "원래",
    "보통", "대충", "제발", "아무거나", "솔직히", "확", "꼭", "절대", "되게", "엄청", "너무", "넘", "살짝", "약간",
    "여태", "아직", "벌써", "다시", "한번", "한꺼번에", "같이", "함께", "따로", "바로", "먼저", "나중에", "이따", "자꾸",
    # 가리키는 말 (곳·것)
    "여기", "여기서", "거기", "거기서", "저기", "이거", "그거", "저거", "이것", "그것", "저것", "이게", "그게", "요거",
    "이런", "그런", "저런", "어떤", "무슨", "뭐", "뭔가", "아무",
    # 사람 가리키는 말
    "남들", "남", "사람들", "다들", "우리", "저희", "나", "너", "니가", "네가", "제가", "내가", "친구들", "애들",
    # 대꾸·크기 말 (2026-12-21: 보던 후보가 없을 때 '알겠어'·'용량'·'있어'를 검색했다)
    "알겠어", "알겠습니다", "알았어", "그렇구나", "그렇군", "그렇네", "이해했어", "오케이", "오키", "있어", "있나", "있니",
    "용량", "가성비", "대비",
    # 대화·목록을 가리키는 말
    "후보", "후보들", "목록", "리스트", "기준", "조건", "조건들", "필터", "상품명", "결과", "방금거", "아까거",
}
# 2026-12-22 처음 보는 세 묶음 측정(113차례 중 38차례가 '관련 상품을 찾지 못했어요'): '자취방'·'유행'·'종류'·'장보기'·'전날'·'팬은'으로
#   상품을 찾았다. 문장이 아니라 **말의 종류**로 막는다 — 그 낱말만으로는 살 식품을 가리킬 수 없는 이름씨들이다.
NOT_FOOD = {
    # 때
    "아침", "점심", "저녁", "평일", "주말", "휴일", "요일", "월화", "월화수", "수목금", "월요일", "화요일", "수요일", "목요일", "금요일",
    "토요일", "일요일", "낮에", "밤에", "새벽", "전날", "다음날", "당일", "매일", "하루", "이틀", "사흘", "일주일", "잠깐", "요새", "최근", "장기", "단기",
    # 곳
    "자취방", "자취", "집", "집에", "회사", "사무실", "학교", "냉장고", "캠핑장", "야외",
    # 사람·몸
    "어르신", "어른", "손님", "친척", "친구", "아이", "애", "가족", "식구", "집들이", "집들", "치아", "이빨", "입맛", "취향",
    # 도구
    "팬", "프라이팬", "후라이팬", "냄비", "전자레인지", "토스터", "오븐", "에어프라이어", "인덕션", "가스레인지", "칼질", "설거지",
    # 끼니·차림을 가리키는 말
    "끼", "끼니", "한끼", "식단", "메뉴", "메인", "메인요리", "곁들임", "사이드", "토핑", "요리", "장보기", "조리", "손질", "보관", "포장",
    "구성", "인분", "식사", "대용", "냉동", "냉장", "실온", "상온",
    # 생각·말을 가리키는 말
    "종류", "유행", "화제", "트렌드", "인기", "자료", "근거", "이유", "까닭", "주제", "계획", "순서", "준비", "활용", "활용법", "느낌", "스타일",
    "방식", "방법", "쪽", "편", "전부", "일부", "각각", "세", "네", "표로", "짧게", "제한", "총량", "추가분", "미확인", "차이", "의미",
    "전통", "색다른", "간편", "간편한", "국물", "기름진", "느끼한", "담백한", "짭짤한", "달달", "달달한", "고소한", "매콤", "매콤한", "있고", "없고", "지금은", "이번엔",
    "꾸준히", "오래", "가끔", "반짝", "캠핑", "계속", "양이면", "부드러운", "예외", "기본", "추천이랑", "아침안", "예외안",
    # 2026-12-22 (140차례 측정): 부탁의 곁말로 상품을 찾았다
    "관련", "관련해", "관련해서", "현재", "화면", "무조건", "선물로", "선물용", "선물용으로", "선물용으로도", "선물받", "무난", "무난한", "그래도", "가격순",
    "공통", "확정", "초안", "폐기물", "쓰레기", "보장", "괜찮", "저온압착", "냉압착",
}
_JOSA = re.compile(r"(?:으로|로|은|는|이|가|을|를|도|만|부터|까지|에서|에|랑|이랑|하고|과|와|의|요)$")
# 꾸밈·동사 꼴 ('정한'·'마음에 드는'·'괜찮은'·'싶은') — 식품 이름표에 없을 때만
_VERBISH = re.compile(
    r"(?:한|던|된|할|싶은|드는|없는|있는|맞는|좋은|괜찮은|같은|싶어|없네|있네|했어|할게|할래|해줘|해\s*줘|워준|여준|라준|해준|나온|보인|띄운)$"
)
# '따뜻하게'·'꾸준하다고'·'전통적인' — 어떻게·~다고 꼴 (2026-12-22)
_HOW_SHAPE = re.compile(r"(?:하게|스럽게|하다고|적인|적으로|다는|라고|려고)$")
# 낱말 끝으로 보아 음식일 수 있는 말 — 이름표에 없는 음식('수육'·'겉절이'·'유과')을 막지 않는다
_FOOD_SHAPE = re.compile(
    r"(?:찌개|전골|탕|국|볶음|구이|찜|조림|무침|절이|김치|장아찌|튀김|전|회|육|떡|빵|면|죽|밥|과|과자|청|즙|젓|젓갈|장|유|오일|기름|잼|소스|가루|양념|"
    r"키트|고기|살|갈비|만두|묵|포|차|주|술|콩|쌀|버섯|나물|채|김|햄|치즈|우유|음료|주스|커피|케이크|쿠키|젤리|사탕|캔디|바|칩|스낵|간식|반찬|안주|야식|"
    r"도시락|간편식|디저트|샐러드|수프|스프|피자|버거|파스타|식품|먹거리|부각|강정|정과|엿|세트)$"
)


def _food(word: str) -> bool:
    from app.services.trends import tags as tagmod

    try:
        return any(t.matches(word) for t in tagmod.load())
    except Exception:  # noqa: BLE001 — 표를 못 읽으면 식품일 수도 있다고 본다
        return True


def _meta_word(w: str) -> bool:
    from app.services.chat import dish_ctx
    from app.services.chat import service as svc  # 예전 목록(때·지시·상담 말)도 함께 본다

    # 붙여 쓴 요청 '사과추천해줘' → '사과'로 본다
    stem = re.sub(r"(?:추천|찾아|보여|알려|골라)(?:해)?(?:줘|주세요|줄래)?$", "", w)
    if stem and stem != w:
        return _meta_word(stem)
    base = _JOSA.sub("", w) or w
    if base != w and w not in META | CLOSED and _food(w):  # '한과'의 '과'는 조사가 아니다 (2026-12-22)
        return False
    if _HOW_SHAPE.search(w):
        return True
    known = META | CLOSED | NOT_FOOD | dish_ctx.FUNCTION_WORDS | svc._TIME_WORDS | svc._TALK_WORDS
    if w in known or base in known:
        return True
    if re.fullmatch(r"\d+(?:\.\d+)?\s*(?:%|명|개|원|만원|인분|가지|종류|끼|분)?", base):
        return True
    if (
        re.fullmatch(r"(?:[일이삼사오육칠팔구]?[십백천만])+원?", w)
        or re.sub(r"(?:해|해줘|해요|해서|하고)$", "", w) in known
    ):  # '사만'·'이만'·'삼천'
        return True
    return bool(_VERBISH.search(w)) and not _food(base)


def _words(s: str) -> list[str]:
    return [w.strip(".") for w in re.findall(r"[가-힣A-Za-z0-9.%]+", s or "") if w.strip(".")]


def after(query: str | None) -> bool:
    """검색어가 식품 이름 없이 기능어·꾸밈말·문장부호뿐인가 ('총 .'·'정한'·'다른'·'재료 목록')."""
    q = (query or "").strip()
    if not q:
        return False
    words = _words(q)
    return not words or all(_meta_word(w) for w in words)


_QUESTION = re.compile(r"^(?:이유|까닭|원인|배경|계기|왜|어째서|뜨는|뜬|유행|인기|차이|의미|뜻|방법)")


def clean_query(query: str | None) -> bool:
    """버튼에 그대로 써도 되는 검색어인가 — 질문 말('이유')이 섞였거나, 여러 낱말의 앞쪽에 주격 조사가 남았으면 아니다."""
    words = _words(query or "")
    if not words or any(_QUESTION.match(w) for w in words):
        return False
    return not any(
        len(w) >= 3 and w[-1] in "은을이" and (ord(w[-2]) - 0xAC00) % 28 and not _food(w) for w in words[:-1] if len(w) >= 3 and "가" <= w[-2] <= "힣"
    )


def before(text: str | None) -> bool:
    """문장 전체가 기능어·꾸밈말뿐이라 찾을 식품이 없는가 — 쿠팡을 부르기 전에 본다.
    ('그럼 다른 하나로 할게'·'마음에 드는 게 없네' → True, '과자 추천해 줘'·'가지 볶음' → False)"""
    words = _words(text)
    return bool(words) and len(words) <= 12 and all(_meta_word(w) for w in words)


# ── 2026-12-20 부드러운 관문 (시험 PDF '1번 새로운 발견': '입맛'·'없다고 해'·'다른 느낌으로도'로 검색) ─────────────
# 막는 낱말 목록만으로는 새 말이 계속 샌다. 그렇다고 '아는 식품만 찾기'로 바꾸면 사전에 없는 식품(사과·약과·슈톨렌…)까지 막힌다.
# 그래서 **보던 후보·흐름이 있는 중**이고, 찾는 말(추천·찾아·검색…)이 없고, 검색어에 아는 식품 이름이 하나도 없을 때만
# 바로 찾지 않고 '이 말을 상품으로 찾을까요?'를 한 번 묻는다. 버튼을 누르면(찾는 말이 들어가) 예전처럼 찾는다.
_FIND_SAY = re.compile(
    r"추천|찾아|찾고|검색|보여\s*줘|보여\s*주세요|사고\s*싶|살래|살게|주문|어디서\s*사|팔아|있어\s*[?？]|있나요|있니|구해|골라"
)
_LISTS = (
    ("guess_foods.csv", ("name", "query")),
    ("broad_picks.csv", ("name", "query")),
    ("brief_picks.csv", ("name", "query")),
    ("season_picks.csv", ("name", "query")),
    ("trend_foods.csv", ("name", "aliases")),
)
_KNOWN: set[str] | None = None


def _known_words() -> set[str]:
    """data/ 의 식품 표(맞히기·넓은 요청·요청서·제철·유행 식품)에 있는 식품 이름."""
    global _KNOWN
    if _KNOWN is None:
        import csv
        from pathlib import Path

        root = Path(__file__).resolve().parents[3] / "data"
        out: set[str] = set()
        for name, cols in _LISTS:
            try:
                with (root / name).open(encoding="utf-8") as f:
                    for row in csv.DictReader(line for line in f if not line.startswith("#")):
                        for c in cols:
                            for v in re.split(r"[|,]", row.get(c) or ""):
                                v = re.sub(r"\s+", "", v)
                                if len(v) >= 2:
                                    out.add(v)
            except OSError:
                continue
        _KNOWN = out
    return _KNOWN


def known_food(word: str) -> bool:
    """아는 식품 이름인가 — 키워드 태그 표 · 식품 분류 · 요리 이름 · data/ 식품 표."""
    from app.services.chat import dish_ctx, hot

    w = _JOSA.sub("", word or "") or word or ""
    if len(w) < 2:
        w = word or ""  # '약과'의 '과'는 조사가 아니다 (2026-12-20)
    if len(w) < 2:
        return False
    flat = re.sub(r"\s+", "", w)
    from app.services.chat import food_compare

    if flat in food_compare.CONCEPTS:  # '스프레드'·'마가린' — 우리가 설명하는 식품 이름
        return True
    if flat in _known_words() or any(k in flat for k in _known_words() if len(k) >= 2):
        return True
    try:
        return bool(_food(w) or hot.food_category(w) or dish_ctx.known(w))
    except Exception:  # noqa: BLE001 — 판단할 수 없으면 식품일 수 있다고 본다 (막지 않는다)
        return True


_DENIED = re.compile(r"[^,.!?]*(?:건|것은|거는|게)\s*아니(?:고|야|에요|라)[^,.!?]*")


def stray(query: str | None, text: str | None) -> bool:
    """긴 말에서 뽑힌 낱말이 찾아 달라는 식품인지 모르겠는가 — 찾는 말이 없고, 아는 식품도 음식 꼴도 아닐 때 (쿠팡을 부르기 전).
    짧게 이름만 말한 것('슈톨렌')과 찾는 말이 있는 것은 사전에 없어도 그대로 찾는다."""
    words = _words(query or "")
    rest = _DENIED.sub(" ", text or "")
    if words and rest != (text or "") and not any(w[:2] in rest for w in words):  # '반찬이나 소스만 파는 건 아니고'의 반찬
        return True
    if not words or len(_words(text)) <= 4 or _FIND_SAY.search(text or ""):
        return False
    words = [w for w in words if not re.search(r"(?:으면|다면|하면|되면|이면)$", w)]  # '없으면'의 '면'은 국수가 아니다
    return not any(known_food(w) or (len(w) == 1 and _food(w)) or _FOOD_SHAPE.search(_JOSA.sub("", w) or w) or _FOOD_SHAPE.search(w) for w in words)


_WIDE = ("간식", "반찬", "안주", "디저트", "과자", "도시락", "간편식", "밀키트", "선물세트")
_NEED = re.compile(r"추천|찾아|찾고|골라|보여|구해|살래|사려|사야|사고\s*싶|필요|(?:밀)?키트|준비하(?:려|고)|보려|주문하(?:려|고)")
_OUT_CLAUSE = re.compile(r"[^,.!?]*?(?:말고|빼고|제외|싫|빼\s*줘)\S*")


def rescue(text: str | None) -> str | None:
    """앞 낱말('평일'·'자취방')로 찾지 않기로 했을 때 — 찾아 달라는 말이면 같은 문장의 식품 이름으로. 빼 달라는 절의 이름은 보지 않는다."""
    t = re.sub(r"간편\s+식품", "간편식", _OUT_CLAUSE.sub(" ", text or ""))
    if not _NEED.search(text or "") or re.search(r"차이|뭐가\s*달라", text or ""):
        return None
    if (m := re.search(r"(?<![가-힣])([가-힣]{2,6})\s*(밀키트|키트)", t)) and m[1] != "인분" and not _meta_word(m[1]) and not _VERBISH.search(m[1]):
        return f"{m[1]} {m[2]}"      # '어른 넷 저녁용 전골 키트'

    def bare(w: str) -> str:
        s = _JOSA.sub("", w)
        return s if len(s) >= 2 and (_food(s) or s in _WIDE or not _food(w)) else w

    found = [tidy(bare(w)) for w in _words(t)]
    sure = [w for w in found if len(w) >= 2 and not _meta_word(w) and (_food(w) or w in _known_words()) and w not in _WIDE and "선물" not in w]
    return (sure or [w for w in found if w in _WIDE] or [None])[0]


_TO_FOOD = re.compile(r"^(?:그럼\s*|아니\s*)?(?P<w>[가-힣]{2,8}?)(?:이나|나|이랑|랑)?\s+(?:\S+\s+){0,2}(?:쪽으로|쪽이\s*좋|걸로\s*바꿔)")


def new_food(text: str | None, seen: str | None) -> str | None:
    """보던 것과 다른 식품을 새로 부탁했나 — '부드러운 떡이나 양갱 찾아줘' · '한과나 전통 간식 쪽으로'. 재료·맛 조건('아몬드 든 걸로')은 아니다."""
    t = " ".join((text or "").split())
    if re.search(r"들어간|들어\s*있|든\s|넣은|맛으로|\S맛", t):
        return None
    got = rescue(t) if re.search(r"찾아|추천|골라|보여", t) else None
    if got is None and (m := _TO_FOOD.match(t)) and _food(m["w"]) and not _meta_word(m["w"]):
        got = m["w"]
    return got if got and got not in _WIDE and got not in (seen or "") else None


def tidy(query: str) -> str:
    """검색어 끝에 남은 말끝을 뗀다 — '간식이나' → '간식', '한과나' → '한과', '빵과' → '빵'. 떼고 남은 말이 음식일 때만."""

    def one(w: str) -> str:
        if len(w) >= 3 and w[-1] in "나랑든" and (stem := re.sub(r"(?:이나|이랑|이든|나|랑|든)$", "", w)) and len(stem) >= 2 and _food(stem):
            return stem
        if len(w) < 2 or _food(w) or w in _known_words():
            return w
        for tail in ("이나", "이랑", "이든", "든", "나", "랑", "과", "와"):
            stem = w.removesuffix(tail)
            if stem != w and stem and (_food(stem) or stem in _known_words() or stem in ("간식", "반찬", "안주", "디저트", "고기", "채소", "국수")):
                return stem
        return w

    return " ".join(one(w) for w in (query or "").split())


def unsure(query: str | None, text: str | None, context: bool, titles: list[str] | None = None) -> bool:
    """바로 보여 주지 말고 한 번 물을까 — 흐름 중(context) · 찾는 말 없음 · 검색어에 아는 식품 이름 없음 ·
    찾은 상품 이름에 그 검색어 낱말이 없음(titles: 고른 상품명. 사전에 없는 식품도 상품이 나오면 그대로 보여 준다)."""
    q = (query or "").strip()
    if not context or not q or _FIND_SAY.search(text or ""):
        return False
    words = _words(q)
    if any(known_food(w) for w in words):
        return False
    flat_titles = [re.sub(r"\s+", "", t or "") for t in titles or []]
    return not any(_JOSA.sub("", w) and _JOSA.sub("", w) in t for w in words for t in flat_titles)
