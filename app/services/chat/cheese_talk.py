"""치즈에 대해 묻는 말 — 차이 · 숙성 · 맛 · 쓰임 · 요리별 선택 · 대신 쓸 것 · 보관 (2026-12-24 사용자 요청).

무엇이 잘못됐나: '페코리노 로마노 숙성 단계별로 맛이 어떻게 달라?'·'모짜렐라랑 부라타 차이'·'피자에는 어떤 치즈가 좋아?'에
설명 없이 상품을 찾아 보여 주거나('피자'·'냄새'로 찾음), 어떤 식품인지 모르겠다고 되물었다.

나눈 일
- 사실은 cheese_facts.yaml 에만 적는다 (공식 규정·생산자 협회·공공기관에서 확인한 것과 출처). 여기는 말을 읽고 답을 엮는다.
- AI 호출과 상품 검색은 없다. 표에 없는 치즈나 읽지 못한 말은 받지 않는다 — 예전 길 그대로 간다.
- '체다치즈 추천해줘'·'파티에 쓸 치즈 찾아줘'처럼 사려는 말은 받지 않는다. 답 끝의 '… 찾아줘' 버튼이 그 길로 잇는다.
- 건강·임신·아기·알레르기 이야기는 받지 않는다 (원래 길이 전문가 상담을 권한다). 유당은 종류별 일반 사실만 말하고 먹어도 된다고 하지 않는다.
- 2026-12-25 사용자('자료를 분석해서 고객이 질문하면 대답 · 치즈 사진도 종류별로'): 나라별 치즈, 만드는 과정, 구멍·늘어남·냄새의 까닭, 레넷·생우유,
  AOP·DOP 를 답하고, 답 위에 그 치즈의 사진을 붙인다 (cheese_photos.yaml). 집에서 만드는 법은 예전대로 레시피가 맡는다.
- 곰팡이는 미국 농무부 안내(단단한 덩어리만 넉넉히 잘라 내기, 무르거나 썬 것은 버리기)를 따른다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import yaml

STAGE = "cheese"
MOST = 90


@lru_cache(maxsize=1)
def facts() -> dict:
    return yaml.safe_load(Path(__file__).with_name("cheese_facts.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def photo_table() -> dict:
    return yaml.safe_load(Path(__file__).with_name("cheese_photos.yaml").read_text(encoding="utf-8"))


def _about(name: str) -> dict:
    return facts()["cheeses"][name]


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
# '치즈케이크'·'치즈볼'·'치즈 돈가스'의 치즈는 치즈가 아니라 다른 음식이다
_OTHER_FOOD = r"(?!\s*(?:케이크|케익|볼|떡|빵|돈까스|돈가스|카츠|스틱|김밥|만두|핫도그|과자|칩|쿠키|타르트|스테이크|소시지|어묵|라면|버거|피자|닭갈비|크러스트|맛|향|나이프|강판|그라인더|번|롤|바게트|베이글|샐러드|샌드위치|토스트|파스타|볶음밥|떡볶이))"
_CHEESE = re.compile(r"치즈" + _OTHER_FOOD)
_SHOP = re.compile(
    r"찾아|구매|구입|주문|최저가|가격|얼마|파는|파나|상품|배송|장바구니|살까|살만|살\s*만|사고\s*싶|사\s*(?:줘|야|려)|싼|\d\s*원|만\s*원|할인|브랜드|리뷰|후기|직구|해외|선물|저렴|비싸|비싼|(?<![가-힣])싸"
)
_PICK = re.compile(r"추천|골라")
_RECIPE = re.compile(r"레시피|만드는\s*(?:법|방법)|만들(?:어|려|고)|순서|인분|밀키트|키트")
_HEALTH = re.compile(
    r"임산부|임신|수유|아기|아이|유아|이유식|개월\s*(?:아기|된)|혈압|당뇨|콜레스테롤|신장|통풍|복용|병원|다이어트|살\s*(?:이\s*)?(?:찌|쪄|찔|빠)|칼로리|열량|건강|효능|영양|단백질|칼슘|강아지|고양이|배\s*아[프파]|탈\s*났|설사|토했"
)
_REPORT = re.compile(r"받은|받았|배송|환불|교환|신고|산\s*지|샀는데")
_LACTOSE = re.compile(r"유당|락토|락토스")
_MOLD = re.compile(r"곰팡이")
_MOLD_ASK = re.compile(r"먹어도|먹을\s*수|잘라|도려|떼|괜찮|원래|버려|어떡|어떻게|폈|피었|생겼|생기면|피면")
_DIFF = re.compile(
    r"차이|다른\s*(?:점|거|건|가)|뭐가\s*(?:더\s*)?(?:다|달|나|좋|맛)|어떻게\s*(?:다|달)|달라|다르|\bvs\b|비교|같은\s*(?:거|건|것|치즈)|똑같|어느\s*(?:쪽|게)",
    re.I,
)
_MONTH = re.compile(r"\d+\s*(?:개월|달|일)")
_AGE = re.compile(r"숙성|오래\s*(?:된|둔|묵)|몇\s*(?:개월|달)")
_SUB = re.compile(r"대신|대체|없으면|없을\s*때|없는데|바꿔|바꾸")
_MAY = re.compile(r"(?:써도|쓰면|넣어도|넣으면|바꿔도|바꾸면|대신|대체)")
_KEEP = re.compile(r"보관|냉장\s*(?:해|실에|고에\s*(?:넣|둬|두))|얼마나\s*(?:가|둬|두)|며칠")
_FREEZE = re.compile(r"얼려|얼리|얼릴|냉동\s*(?:해|보관|실에|시켜|하면|할)")
_HAVE = re.compile(r"있는데|있어|있고|있음|남았|남은|남아")  # 집에 있는 치즈로 해 먹을 것은 끼니 짜는 대화가 맡는다
_RIND = re.compile(r"껍질|겉면|겉에|테두리|하얀\s*(?:거|것|부분|막)|왁스")
_CLUMP = re.compile(
    r"안\s*녹|뭉쳐|뭉치|뭉친|분리|덩어리(?:지|져|진)|기름이?\s*(?:뜨|떠|나와|둥둥)|녹(?:이는|일\s*때|여야|이려|일까)|잘\s*녹(?:게|이)"
)
_SALTY = re.compile(r"왜\s*(?:이렇게\s*)?짜|짠\s*(?:이유|까닭)")
_GRAIN = re.compile(r"(?:하얀|흰)\s*(?:점|알갱이|결정|가루)|알갱이|결정|크리스탈")
_LABEL = re.compile(r"D\.?O\.?P|P\.?D\.?O|A\.?O\.?P|디오피|에이오피|원산지\s*(?:보호|인증)", re.I)
_TWO_LABELS = re.compile(r"(?=.*(?:A\.?O\.?P|에이오피))(?=.*(?:D\.?O\.?P|P\.?D\.?O|디오피))", re.I)
# ── 만드는 과정과 까닭 (2026-12-25) ──
_MADE = r"어떻게\s*(?:만들|만드)\S*|만들어지\S*(?:\s*(?:과정|방식|방법))?|만드는\s*(?:과정|방식|원리)\S*|제조\s*(?:과정|공정|방식|방법|법)\S*|만든\s*(?:방식|방법)\S*"
_TAIL = r"(?:\s*(?:좀\s*)?(?:알려|설명해|궁금해|뭐|어때)\S*(?:\s*(?:줘|주세요|줄래))?)?"
_MAKE = re.compile(rf"^\W*(?:은|는|이|가|을|를|의|도)?\s*(?:원래|보통|대체|주로)?\s*(?:{_MADE}){_TAIL}\W*$")
_MAKE_HOME = re.compile(rf"^\W*(?:을|를)?\s*만드는\s*(?:법|방법)\S*{_TAIL}\W*$")
_AT_HOME = {"모차렐라", "부라타", "리코타", "코티지치즈", "마스카르포네", "크림치즈", "스트링치즈", "물소 모차렐라"}
_WHY = r"왜|어떻게|어쩌다|이유|까닭|원리|뭐|원래|어떤"
_HOLE = re.compile(r"구멍")
_STRETCH = re.compile(r"(?:왜|어떻게|이유|까닭|원리).{0,12}늘어|늘어(?:나|지)\S*\s*(?:이유|까닭|원리|건\s*왜|거\s*왜)")
_STINK = re.compile(
    r"(?:왜|이유|까닭).{0,14}냄새|냄새\S*.{0,8}(?:왜|이유|까닭)|(?:왜|이유|까닭).{0,10}(?:꼬릿|쿰쿰|꾸릿)"
)
_RENNET = re.compile(r"레[넷닛]|렌[넷닛]|응고제|응유\s*효소")
_RAW = re.compile(r"생유|생\s*우유|비살균|무살균|로우\s*밀크")
_COUNTRY = {
    "프랑스": "프랑스", "이탈리아": "이탈리아", "이태리": "이탈리아", "스위스": "스위스", "영국": "영국", "네덜란드": "네덜란드",
    "스페인": "스페인", "그리스": "그리스", "독일": "독일", "미국": "미국",
}  # fmt: skip
_LAND = re.compile(
    rf"(?P<land>{'|'.join(_COUNTRY)})(?:\s*(?:산|식|의|에서|에는|에|대표|유명한|전통|나는|먹는|만든|만드는))*\s*치즈(?:는|은|에는|가|들은|들)?\s*(?:종류|어떤|뭐|무엇|뭔|알려|대표|유명|특징|소개)"
    rf"|(?P<land2>{'|'.join(_COUNTRY)})\S{{0,3}}\s*(?:유명한|대표적인|대표|나는|먹는)\s*치즈"
)
_TYPES = re.compile(r"종류|어떤\s*(?:게|것|치즈들?이|거)\s*있|뭐\s*(?:가\s*)?있|뭐뭐|분류")
_CHOOSE = re.compile(r"고르는|고를\s*때|고르려|뭘\s*보고|볼\s*점")
_USE = re.compile(
    r"어디\S{0,2}\s*(?:써|쓰|넣|어울|좋)|어떻게\s*(?:먹|써|쓰)|뭐\S{0,2}\s*(?:해\s*먹|만들|먹어|먹으면|어울)|뭐랑|활용|용도|쓰임|먹는\s*(?:법|방법)|무슨\s*요리|어떤\s*요리|어울리는\s*(?:음식|요리|메뉴)"
)
_TASTE = re.compile(
    r"(?:무슨|어떤)\s*맛|맛\S{0,2}\s*(?:어때|어떤|어떻|뭐|나|알려|설명)|식감|(?<![가-힣])(?:많이\s*)?(?:짜|느끼해|셔)\s*\?"
)
_WHAT = re.compile(
    r"뭐(?:야|예요|에요|죠|지|니|냐|임|길래|가)|뭔(?:가|지|데)|무엇|어떤\s*(?:치즈|거|건|음식)|알려|설명|특징|궁금|소개|정체|에\s*대해"
)
_ASK_WHICH = re.compile(
    r"(?:무슨|어떤|뭔)\s*치즈|치즈\S{0,3}\s*(?:뭐|뭘|어떤|무엇|무슨)|어울리는\s*치즈|치즈\S{0,2}\s*(?:\S+\s*)?어울|맞는\s*치즈|치즈\S{0,3}\s*(?:써야|넣어야|쓰면|넣으면|좋을까)"
    # 2026-12-27 사용자 PDF: '카르보나라에 넣는 치즈' — 묻는 말끝이 없어 AI 설명으로 넘어갔고, '잘 녹는 치즈'라고 틀리게 답했다
    r"|(?:(?:넣|쓰|들어가|올리|얹|뿌리|곁들이|먹)는|넣을|쓸|들어갈|올릴|얹을|뿌릴|곁들일|먹을)\s*치즈(?:는|은|로는|요)?[\s?.!~]*$"
)
_NOT_ASK = re.compile(r"빼|싫|질려|말고|제외|먹었|먹고\s*싶|왔어|있어요?$|있는데|남았|남은")


def names_in(text: str | None) -> list[str]:
    """문장에 나온 치즈 — 앞에 나온 순서. 겹치면 긴 이름만 ('파마산 치즈 가루', '크림치즈')."""
    t = text or ""
    spans = [(m.start(), m.end(), n) for n, v in facts()["cheeses"].items() for m in re.finditer(v["say"], t)]
    kept: list[tuple[int, int, str]] = []
    for a, b, n in sorted(spans, key=lambda s: s[0] - s[1]):
        if not any(a < y and x < b for x, y, _n in kept) and not re.match(_not_after(t[a:b]), t[b:]):
            kept.append((a, b, n))
    return list(dict.fromkeys(n for _a, _b, n in sorted(kept)))


def _not_after(said: str) -> str:
    """'크림치즈 케이크'·'모짜렐라 핫도그'는 그 음식 이야기다."""
    return r"\s*(?:케이크|케익|볼|떡(?!볶이)|빵|돈까스|돈가스|카츠|스틱(?!\s*치즈)|핫도그|과자|칩|쿠키|타르트|소시지|어묵|크러스트|맛\s*(?:과자|빵)|피자(?!\s*치즈)|파스타|샐러드|샌드위치|토스트|버거|베이글|라면|볶음밥|떡볶이|닭갈비|김밥|만두|그라탕)"


def _dish(text: str) -> dict | None:
    return next((d for d in facts()["dishes"] if re.search(d["say"], text)), None)


def _want(text: str) -> dict | None:
    return next((w for w in facts()["wants"] if re.search(w["say"], text)), None)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def read(text: str | None, memo: dict | None = None, title: str | None = None) -> dict | None:
    """{'kind', 'names', ...} 또는 None(치즈 이야기가 아니거나 맡지 않는 말).

    memo: 바로 앞 차례에 답한 치즈 {'names', 'dish'} — '어디에 써?'처럼 이름을 뺀 말에 이어 붙인다. title: 지금 연 레시피 이름."""
    t = _t(text)
    if not 2 <= len(t) <= MOST:
        return None
    names = names_in(t)
    follow = not names and not _CHEESE.search(t) and bool(memo) and len(t) <= 30
    if not (names or _CHEESE.search(t) or follow):
        # '레넷이 뭐야?'·'AOP랑 DOP 차이' — 치즈라는 말이 없어도 치즈 이야기다
        if len(t) <= 40 and not _HEALTH.search(t) and not _SHOP.search(t) and not _RECIPE.search(t):
            if _RENNET.search(t) and re.search(r"뭐|무엇|왜|알려|채식|동물|\?", t):
                return {"kind": "rennet", "names": []}
            if _TWO_LABELS.search(t) and _DIFF.search(t):
                return {"kind": "label", "names": []}
        return None
    if follow:
        names = list(memo.get("names") or [])
    if _LACTOSE.search(t) and not follow and not _HEALTH.search(_LACTOSE.sub(" ", t)):
        return None if re.search(r"알레르기|알러지|추천|찾아", t) else {"kind": "lactose", "names": names}
    if _HEALTH.search(t):
        return None
    if (got := _why(t, names, follow)) is not None:
        return got
    if _RECIPE.search(t):
        return None
    if _MOLD.search(t) and not re.search(r"푸른\s*곰팡이\s*치즈", t):
        ok = _MOLD_ASK.search(t) and not _REPORT.search(t) and not follow
        return (
            {"kind": "mold", "names": names, "sliced": bool(re.search(r"슬라이스|슈레드|채\s*썬|썬\s|가루|다진", t))}
            if ok
            else None
        )
    from app.services.chat import eat_safe

    if eat_safe.read(t) or _REPORT.search(t):
        return None
    if _SHOP.search(t):
        return None
    dish, want = _dish(t), _want(t)
    if _PICK.search(t):  # 추천해 달라는 말은 어울리는 치즈나 바라는 맛을 물을 때만 — 이름을 댄 것은 상품을 찾는다
        if names or follow:
            return None
        if dish and re.search(r"어울리는|맞는|어떤|무슨", t):
            return {"kind": "dish", "names": [], "dish": dish}
        return {"kind": "want", "names": [], "want": want} if want and not dish else None
    if _NOT_ASK.search(t) and not re.search(r"\?|뭐|어떤|어떻게|차이|대신|대체|없으면", t):
        return None
    if follow and dish:  # '그럼 샐러드에는?' · '까르보나라에는 뭐가 더 어울려?'
        return {"kind": "dish", "names": names, "dish": dish} if re.search(r"는|은|\?|용|엔", t) else None
    if (got := _by_name(t, names, dish)) is not None:
        return got
    if follow:
        return None
    if names:
        return None
    if dish and _ASK_WHICH.search(t):
        return {"kind": "dish", "names": [], "dish": dish}
    if title and _ASK_WHICH.search(t) and (dish := _dish(title)):
        return {"kind": "dish", "names": [], "dish": dish}
    if want and re.search(r"뭐|어떤|무슨|있|알려|\?", t):
        return {"kind": "want", "names": [], "want": want}
    for rx, kind in ((_TYPES, "types"), (_CHOOSE, "choose"), (_WHAT, "types")):
        if rx.search(t):
            return {"kind": kind, "names": []}
    return None


def _why(t: str, names: list[str], follow: bool) -> dict | None:
    """만드는 과정 · 구멍 · 늘어남 · 냄새 · 레넷 · 생우유 · 나라별 — 사려는 말과 집에서 만드는 레시피는 받지 않는다."""
    if (
        _SHOP.search(t)
        or _REPORT.search(t)
        or _PICK.search(t)
        or re.search(r"레시피|순서|인분|키트|집에서|홈메이드", t)
    ):
        return None
    if m := _LAND.search(t):
        return {"kind": "country", "names": [], "land": _COUNTRY[m["land"] or m["land2"]]}
    if _RENNET.search(t):
        return {"kind": "rennet", "names": []}
    if _RAW.search(t) and re.search(r"뭐|무엇|차이|달라|다른|왜|알려|괜찮|안전|\?", t):
        return {"kind": "raw", "names": names}
    if _HOLE.search(t) and re.search(_WHY, t):
        return {"kind": "hole", "names": names}
    if _STRETCH.search(t):
        return {"kind": "stretch", "names": names}
    if _STINK.search(t) and not re.search(r"상한|상했|이상", t):
        return {"kind": "stink", "names": names}
    rest = t
    for n in names if not follow else []:
        rest = re.sub(_about(n)["say"], " ", rest)
    rest = _CHEESE.sub(" ", rest) if not follow else rest
    if _dish(rest):
        return None
    if len(names) == 1 and _about(names[0]).get("make"):
        if _MAKE.search(rest) or names[0] not in _AT_HOME and _MAKE_HOME.search(rest):
            return {"kind": "make", "names": names}
    if not names and _MAKE.search(rest):
        return {"kind": "make", "names": []}
    return None


def _by_name(t: str, names: list[str], dish: dict | None) -> dict | None:
    """이름(또는 '치즈')에 대해 무엇을 묻나 — 좁은 물음부터."""

    def got(kind: str, **kw) -> dict:
        return {"kind": kind, "names": names, **kw}

    if _GRAIN.search(t) and re.search(r"뭐|왜|상한|괜찮|먹어도|정체", t):
        return got("grain")
    if _RIND.search(t) and (names or re.search(r"먹|뭐|벗|왜", t)):
        return got("rind")
    if _FREEZE.search(t):
        return got("freeze")
    if _KEEP.search(t):
        return got("keep")
    if _CLUMP.search(t):
        return got("melt")
    if _SALTY.search(t):
        return got("salty")
    if _LABEL.search(t) and re.search(r"뭐|무엇|뜻|의미|차이|알려|\?", t):
        return got("label")
    if len(names) == 1 and _MONTH.search(t) and len(t) <= 14 and _about(names[0]).get("age"):  # 이어서 '12개월은?'
        return got("age")
    aged = [n for n in names if _about(n).get("age")]
    if (
        aged
        and (_AGE.search(t) or len(_MONTH.findall(t)) >= 2 or _MONTH.search(t) and _DIFF.search(t))
        and len(names) == 1
    ):
        return got("age")
    if not names and _AGE.search(t) and re.search(r"뭐|어떻게|차이|달라|왜|알려", t):
        return got("age")
    if len(names) >= 2 and _MAY.search(t):
        return got("may")
    if len(names) >= 2 and (_DIFF.search(t) or dish or re.search(r"뭐|어떤|\?$", t)):
        return got("compare", dish=dish)
    if len(names) != 1:
        return None
    if _SUB.search(t):
        return got("sub") if _about(names[0]).get("swap") else None
    if _USE.search(t):
        if _HAVE.search(t):
            return None
        return got("use") if _about(names[0]).get("use") else None
    if _DIFF.search(t):  # '그릭요거트랑 크림치즈 차이' — 한쪽만 아는 말은 지어내지 않는다
        return None
    if _TASTE.search(t) or _WHAT.search(t) or re.search(r"치즈\s*(?:야|예요|에요|인가|니)|어때\s*\??$", t):
        return got("what")
    return None


# ── 답 ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _jong(word: str) -> bool:
    c = ord((word or " ")[-1]) - 0xAC00
    return 0 <= c < 11172 and c % 28 > 0


def _neun(name: str) -> str:
    return f"**{name}**{'은' if _jong(name) else '는'}"


def _is(phrase: str) -> str:
    return phrase + ("이에요" if _jong(phrase) else "예요")


def _bullets(rows: list) -> str:
    return "\n".join(f"- **{n}**: {why}{'' if why.endswith('.') else '.'}" for n, why in rows)


# 상품명에 더 흔히 적히는 표기 — '브리'나 '고다'만으로 찾으면 다른 상품이 섞인다
_SEARCH = {
    "모차렐라": "모짜렐라 치즈", "카망베르": "까망베르 치즈", "마스카르포네": "마스카포네 치즈", "파마산": "파마산 치즈",
    "물소 모차렐라": "부팔라 모짜렐라 치즈", "퐁레베크": "퐁레베크 치즈", "로크포르": "로크포르 치즈",
    **{n: f"{n} 치즈" for n in ("콩테", "에담", "뮌스터", "림버거", "에푸아스", "스틸턴", "아펜젤러", "브리", "고다", "체다", "페타", "에멘탈", "그뤼에르", "라클렛", "만체고", "리코타", "부라타", "할루미", "고르곤졸라")},
}  # fmt: skip


def _find(names: list[str]) -> list[str]:
    return [f"{_SEARCH.get(n, n)} 찾아줘" for n in names[:2]]


def _what(n: str) -> str:
    v = _about(n)
    lines = [f"{_neun(n)} {_is(v['what'])}.", "", f"- **맛**: {v['taste']}."]
    if v.get("use"):
        lines.append(f"- **쓰는 곳**: {v['use']}.")
    if v.get("age"):
        lines.append(f"- **숙성**: {v['age']}")
    if v.get("melt") in ("no", "poor"):
        lines.append(
            "- **녹이기**: 데워도 흐르듯 녹지 않아요."
            if v["melt"] == "no"
            else "- **녹이기**: 쭉 늘어나지 않아요. 갈아서 마지막에 섞거나 뿌려 쓰세요."
        )
    if v.get("note"):
        lines.append(f"- **알아 두기**: {v['note']}")
    return "\n".join(lines)


def _pair(names: list[str]) -> dict | None:
    return next((p for p in facts()["pairs"] if set(p["of"]) == set(names)), None)


def _compare(names: list[str], dish: dict | None) -> str:
    names = names[:3]
    pair = _pair(names)
    lines = [pair["say"] if pair else f"**{' · '.join(names)}**의 차이를 정리했어요.", ""]
    for n in names:
        v = _about(n)
        lines += [f"**{n}**", f"- {_is(v['what'])}.", f"- 맛: {v['taste']}."]
        if v.get("use"):
            lines.append(f"- 쓰는 곳: {v['use']}.")
        if v.get("age"):  # 견줄 때는 첫 문장만 — 자세한 것은 '숙성별 차이'를 물을 때
            lines.append(f"- 숙성: {re.split(r'(?<=[.])\s+', v['age'])[0]}")
        lines.append("")
    here = [(n, why) for n, why in (dish or {}).get("picks") or [] if n in names]
    if here:
        lines += [f"**{dish['name']}에 쓰면**", _bullets(here), *([dish["tip"]] if dish.get("tip") else [])]
    elif pair:
        lines += ["**고를 때**", pair["pick"]]
    return "\n".join(lines).strip()


_TYPES_MD = (
    "치즈는 **단단한 정도와 만드는 방식**으로 나누면 고르기 쉬워요.\n\n"
    "- **숙성하지 않은 부드러운 치즈**: 모차렐라, 부라타, 리코타, 크림치즈, 마스카르포네. 순하고 우유 맛이 나요.\n"
    "- **소금물에 담가 두는 치즈**: 페타. 짭짤하고 잘 부서져요.\n"
    "- **흰 곰팡이 치즈**: 브리, 카망베르. 속이 크림처럼 부드러워요.\n"
    "- **겉을 씻어 숙성한 치즈**: 에푸아스, 뮌스터, 림버거. 껍질이 주황빛이고 냄새가 강해요.\n"
    "- **숙성한 단단한 치즈**: 체다, 고다, 에멘탈, 그뤼에르, 콩테. 샌드위치나 녹이는 요리에 두루 써요.\n"
    "- **갈아 쓰는 아주 단단한 치즈**: 파르미지아노 레지아노, 그라나 파다노, 페코리노 로마노. 감칠맛이 진해요.\n"
    "- **푸른곰팡이 치즈**: 고르곤졸라, 로크포르, 스틸턴. 짭짤하고 향이 강해요.\n"
    "- **가공치즈**: 자연치즈를 녹여 다시 굳힌 것. 슬라이스 치즈가 많고 매끈하게 녹아요.\n\n"
    "어디에 쓰실지 알려 주시면 그에 맞는 치즈를 골라 드릴게요."
)
_CHOOSE_MD = (
    "치즈는 **쓸 곳**부터 정하고, 포장에서 세 가지를 보세요.\n\n"
    "- **식품유형**: '치즈'인지 '가공치즈'인지 적혀 있어요.\n"
    "- **형태**: 덩어리는 쓰기 바로 전에 갈면 향이 좋고, 미리 채 썬 것은 편하지만 서로 붙지 않게 넣은 가루 때문에 덜 매끈하게 녹기도 해요.\n"
    "- **원산지 인증**: 이탈리아 치즈는 DOP 표시가 있으면 정해진 지역에서 규정대로 만든 것이에요.\n\n"
    "개봉하면 오래 두기 어려우니 처음에는 작은 포장이 편해요."
)
_LABEL_MD = (
    "**AOP와 DOP는 같은 표시**예요. 정해진 지역에서 정해진 방법으로 만든 식품에만 붙는 **유럽의 원산지 보호 표시**를 프랑스와 스위스에서는 AOP, 이탈리아와 스페인에서는 DOP, 영어로는 PDO라고 적어요.\n\n"
    "- **AOP**: 콩테, 로크포르, 카망베르 드 노르망디, 에푸아스\n"
    "- **DOP**: 파르미지아노 레지아노, 그라나 파다노, 페코리노 로마노, 고르곤졸라, 만체고\n"
    "- **규정은 치즈마다 달라요.** 콩테는 소의 품종과 풀밭 넓이까지, 파르미지아노 레지아노는 먹이와 첨가물, 12개월 숙성까지 정해 두었어요.\n"
    "- 스위스는 유럽연합이 아니라 자기 나라 제도로 AOP를 써요.\n\n"
    "표시가 없다고 품질이 나쁘다는 뜻은 아니에요. 그 이름의 규정대로 만들었는지 확인하는 표시예요."
)
_MAKE_MD = (
    "치즈는 **우유를 굳혀 물기를 빼고, 소금을 넣어 그대로 먹거나 숙성한 것**이에요.\n\n"
    "- **1. 발효**: 우유에 유산균을 넣으면 유당이 젖산으로 바뀌어 새콤해져요.\n"
    "- **2. 굳히기**: 레넷이라는 효소를 넣으면 우유가 푸딩처럼 엉겨요.\n"
    "- **3. 자르기**: 덩어리를 잘라 물(유청)을 빼요. **잘게 자를수록** 물기가 적은 단단한 치즈가 돼요.\n"
    "- **4. 모양 잡기와 소금**: 틀에 담고 소금을 뿌리거나 소금물에 담가요.\n"
    "- **5. 숙성**: 온도와 습도를 맞춘 곳에 두면 맛과 향이 깊어져요. 모차렐라와 리코타는 이 단계 없이 바로 먹어요.\n\n"
    "같은 우유라도 뜨거운 물에 늘이면 모차렐라, 쌓아 뒤집으면 체다, 푸른곰팡이를 넣으면 블루치즈가 돼요."
)
_HOLE_MD = (
    "에멘탈의 구멍은 **발효할 때 생긴 가스**가 만든 거예요.\n\n"
    "- 19~24도의 따뜻한 방에서 숙성하면 치즈 속 균이 이산화탄소를 만들어요.\n"
    "- 껍질이 이미 단단해 가스가 빠져나가지 못하고 속에 모여 둥근 구멍이 돼요.\n"
    "- 스위스 연구소는 우유에 들어간 아주 작은 **건초 가루**가 구멍이 생기는 자리라고 밝혔어요. 요즘 우유는 더 깨끗하게 걸러서 구멍이 줄었다고 해요.\n\n"
    "그래서 구멍은 상했다는 표시가 아니에요. 블루치즈의 가는 구멍은 조금 달라요. 푸른곰팡이가 숨 쉬도록 바늘로 뚫은 자국이에요."
)
_STRETCH_MD = (
    "모차렐라는 만들 때 **뜨거운 물에서 늘이고 치대기** 때문이에요.\n\n"
    "- 이때 우유 단백질이 한 방향으로 가지런해져서, 찢으면 결이 살고 다시 데우면 쭉 늘어나요.\n"
    "- 스트링치즈, 프로볼로네, 카치오카발로도 같은 방식으로 만들어요.\n"
    "- 리코타, 페타, 할루미는 데워도 늘어나지 않아요.\n\n"
    "늘어나는 맛을 원하면 모차렐라를 고르고, 너무 오래 굽지 말고 뜨거울 때 드세요."
)
_STINK_MD = (
    "냄새가 강한 치즈는 대개 **겉을 소금물이나 술로 씻어 가며 숙성한 치즈**예요.\n\n"
    "- 겉을 씻으면 주황빛 껍질을 만드는 균이 자라고, 이 균이 강한 냄새를 내요. 에푸아스, 뮌스터, 림버거가 그래요.\n"
    "- 냄새는 주로 **껍질**에서 나고 속은 훨씬 순한 편이에요. 부담스러우면 껍질을 떼고 드셔 보세요.\n"
    "- 냄새가 순한 것을 찾으시면 모차렐라, 리코타, 숙성이 짧은 고다가 좋아요.\n\n"
    "원래 순한 치즈에서 평소와 다른 냄새가 나거나 끈적해졌다면 상한 것일 수 있으니 드시지 마세요."
)
_RENNET_MD = (
    "**레넷**은 우유를 굳혀 치즈로 만드는 **효소**예요. 우유 단백질을 엉기게 해서 덩어리와 물로 나눠요.\n\n"
    "- **동물성**: 송아지처럼 어린 동물의 위에서 얻어요. 파르미지아노 레지아노는 송아지 레넷만 써요.\n"
    "- **식물성, 미생물**: 엉겅퀴 같은 식물이나 곰팡이에서 얻어요.\n"
    "- **발효로 만든 것**: 미생물이 같은 효소를 만들게 한 것이에요.\n\n"
    "채식을 하신다면 포장의 원재료에서 어떤 레넷인지 보시고, 적혀 있지 않으면 판매처에 물어보세요."
)
_RAW_MD = (
    "**생우유 치즈**는 살균하지 않은 우유로 만든 치즈예요. 우유에 원래 있던 균이 남아 향이 더 다양해져요.\n\n"
    "- **생우유를 쓰는 치즈**: 콩테, 보포르, 로크포르, 그뤼에르, 카망베르 드 노르망디, 브리 드 모\n"
    "- **살균 우유를 쓰는 치즈**: 스틸턴은 규정이 살균 우유예요. 마트에서 파는 브리와 카망베르도 살균 우유로 만든 것이 많으니 포장을 확인하세요.\n\n"
    "생우유 치즈, 특히 **부드러운 것**은 식중독균(리스테리아)이 있을 위험이 더 커요. 미국 질병통제예방센터는 모두에게 살균 우유로 만든 것을 권해요. 임신 중이거나 어르신, 면역이 약한 분은 피하고 의사와 상의하세요."
)


def _country_md(land: str) -> str:
    rows = [(n, v) for n, v in facts()["cheeses"].items() if v.get("from") == land]
    first = rows[:6]
    md = f"**{land}**의 대표 치즈예요.\n\n" + "\n".join(f"- **{n}**: {v['taste'].rstrip('.')}." for n, v in first)
    if rest := [n for n, _v in rows[6:]]:
        md += f"\n\n이 밖에 {', '.join(rest)}도 있어요."
    return md


def _make_md(n: str) -> str:
    return f"{_neun(n)} 이렇게 만들어요.\n\n{_about(n)['make']}"


_SALTY_MD = (
    "치즈는 만들 때 **소금을 넣기** 때문이에요. 소금은 간을 맞출 뿐 아니라 물기를 빼고 상하는 것을 늦춰요. 숙성하면 물기가 더 줄어 짠맛도 진해져요.\n\n"
    "- **짠 편**: 페타, 할루미, 블루치즈, 페코리노 로마노\n"
    "- **덜 짠 편**: 리코타, 코티지치즈, 모차렐라, 에멘탈\n\n"
    "짠 치즈로 요리할 때는 치즈를 다 넣고 맛을 본 뒤 소금을 넣으세요."
)
_AGE_MD = (
    "숙성할수록 **물기가 줄고 맛이 진해져요**.\n\n"
    "- **짧게 숙성**: 부드럽고 순하며 잘 녹아요. 샌드위치나 토스트에 좋아요.\n"
    "- **오래 숙성**: 단단하고 잘 부서지며 짠맛과 감칠맛이 진해요. 갈아 쓰거나 조금씩 먹기 좋아요.\n"
    "- 모차렐라, 리코타, 크림치즈처럼 숙성하지 않는 치즈는 오래 두어도 맛이 깊어지지 않아요. 빨리 드세요.\n\n"
    "치즈 이름을 알려 주시면 숙성 기간별 차이를 더 자세히 알려 드릴게요."
)
_GRAIN_MD = (
    "오래 숙성한 단단한 치즈에서 씹히는 하얀 알갱이는 숙성하며 저절로 생긴 **결정**이에요. 오래 숙성했다는 표시예요.\n\n"
    "- **파르미지아노 레지아노, 오래 숙성한 고다**: 단백질이 나뉘며 생긴 아미노산(타이로신)이에요.\n"
    "- **체다**: 젖산과 칼슘이 뭉친 젖산칼슘이에요.\n\n"
    "다만 저희는 실물을 볼 수 없어요. 겉에 **솜털처럼 피어 있거나 냄새가 이상하면** 결정이 아니라 곰팡이일 수 있으니 드시지 마세요."
)


def _keep_md(names: list[str]) -> str:
    kinds = {_about(n)["kind"] for n in names}
    lines = [
        "치즈는 **냉장고에 넣고, 공기와 덜 닿게 꼭 싸서** 보관하세요."
        if not names
        else f"{_neun(names[0])} **냉장고에 넣고, 공기와 덜 닿게 꼭 싸서** 보관하세요.",
        "",
    ]
    if not kinds or kinds & {"hard", "other"}:
        lines.append(
            "- **단단한 치즈**: 자른 면을 새 랩으로 꼭 싸고 밀폐 용기에 넣으세요. 덩어리로 두고 쓸 만큼만 갈면 더 오래가요."
        )
    if not kinds or kinds & {"fresh"}:
        lines.append(
            "- **모차렐라, 리코타, 크림치즈처럼 숙성하지 않은 치즈**: 개봉하면 빨리 드세요. 덜 때는 깨끗하고 마른 숟가락을 쓰세요."
        )
    if not kinds or kinds & {"soft", "blue"}:
        lines.append(
            "- **브리, 카망베르, 블루치즈**: 무르기 쉬우니 개봉하면 빨리 드세요. 향이 옮지 않게 따로 담으세요."
        )
    lines += [
        "- 기간은 제품마다 달라요. 포장의 **소비기한과 개봉 뒤 안내**를 따르세요.",
        "",
        "단단한 치즈는 얼릴 수도 있지만 식감이 부슬부슬해져요.",
    ]
    return "\n".join(lines)


def _freeze_md(names: list[str]) -> str:
    kinds = {_about(n)["kind"] for n in names}
    if names and not kinds & {"hard", "other"} and names != ["모차렐라"]:
        head = f"{_neun(names[0])} **얼리지 않는 편이 좋아요.** 녹이면 물이 나오고 부드러운 식감이 거칠어져요."
    elif "파르미지아노 레지아노" in names:
        head = "**얼리지 않는 편이 좋아요.** 생산자 협회도 얼리면 조직이 달라져 특유의 부서지는 식감이 사라진다고 안내해요. 냉장으로도 오래 두고 먹을 수 있는 치즈예요."
    else:
        head = "**얼릴 수는 있지만 식감이 부슬부슬해져요.** 녹인 뒤에는 그대로 먹기보다 피자, 그라탱처럼 익히는 요리에 쓰세요."
    return (
        f"{head}\n\n"
        "- 얼린다면 한 번 쓸 만큼 작게 나눠 공기를 빼고 꼭 싸세요.\n"
        "- 녹일 때는 냉장실에서 천천히 녹이고, 녹인 뒤에는 바로 쓰세요.\n"
        "- 리코타, 크림치즈, 브리처럼 부드러운 치즈는 식감이 많이 달라져 얼리지 않는 편이 좋아요."
    )


def _rind_md(names: list[str]) -> str:
    if names and (own := _about(names[0]).get("rind")):
        md = f"**{names[0]}**: {own}"
    else:
        md = (
            "치즈마다 달라요.\n\n"
            "- **먹는 껍질**: 브리와 카망베르의 흰 껍질은 일부러 키운 곰팡이라 함께 먹어요.\n"
            "- **국물에 쓰는 껍질**: 파르미지아노 레지아노의 딱딱한 껍질은 깨끗이 닦아 수프에 넣어 끓여요.\n"
            "- **벗기는 껍질**: 왁스, 천, 나무껍질은 먹는 부분이 아니에요. 고다의 빨갛거나 노란 겉면이 대개 왁스예요."
        )
    return md + "\n\n처음 샀을 때와 다른 색의 곰팡이가 새로 피었거나 냄새가 이상하면 드시지 마세요."


def _melt_md(names: list[str]) -> str:
    bad = next((n for n in names if _about(n).get("melt") in ("no", "poor")), None)
    lead = ""
    if bad:
        other = "모차렐라나 고다"
        lead = (
            f"{_neun(bad)} 데워도 흐르듯 녹지 않는 치즈예요. "
            if _about(bad)["melt"] == "no"
            else f"{_neun(bad)} 쭉 늘어나지 않고 알갱이가 지기 쉬운 치즈예요. "
        ) + f"늘어나는 맛을 원하면 {other}를 쓰세요.\n\n"
    elif names == ["체다"]:
        lead = "체다는 **오래 숙성한 것일수록** 매끈하게 녹지 않고 기름이 분리되기 쉬워요. 녹여 쓸 때는 숙성이 짧은 것을 고르거나 모차렐라와 섞으세요.\n\n"
    return (
        lead + "치즈를 매끈하게 녹이려면 이렇게 해 보세요.\n\n"
        "- **곱게 갈아서** 넣으세요. 덩어리째 갈아 쓰면 미리 채 썬 제품보다 잘 녹아요.\n"
        "- **약한 불**에서 천천히 녹이세요. 센 불에서는 뭉치고 기름이 나와요.\n"
        "- 소스에는 한 번에 넣지 말고 **조금씩** 넣으며 저으세요.\n"
        "- 전분이나 밀가루를 조금 풀거나 레몬즙을 살짝 넣으면 덜 뭉쳐요. 파스타라면 불을 끄고 면수와 섞으세요."
    )


def _mold_md(names: list[str], sliced: bool) -> str:
    cant = "저희는 실물을 볼 수 없어 먹어도 된다고 말씀드리지는 못해요."
    kinds = {_about(n)["kind"] for n in names}
    wet = kinds & {"fresh", "soft"} or set(names) & {"가공치즈", "할루미"}
    if sliced or wet:
        why = (
            "썰거나 간 치즈는 곰팡이가 여기저기 옮았을 수 있어요"
            if sliced
            else "무르고 물기가 많은 치즈는 겉에 보이는 곳보다 속까지 번졌을 수 있어요"
        )
        extra = (
            "\n- 브리와 카망베르의 **흰 껍질**은 원래 있는 것이에요. 초록색, 검은색, 분홍색처럼 다른 색이 새로 피었다면 버리세요."
            if "soft" in kinds
            else ""
        )
        return f"**통째로 버리시는 편이 좋아요.** {why}. 그 부분만 떼어 내는 것으로는 부족해요.\n{extra}\n- 냄새를 가까이 맡거나 조금 맛보는 것으로 확인하지 마세요."
    blue = "- **블루치즈, 고르곤졸라**: 속의 푸른 무늬는 원래 있는 것이에요. 솜털 같거나 다른 색의 곰팡이가 겉에 새로 피었다면 드시지 마세요.\n"
    hard = "- **단단한 덩어리 치즈**(파르미지아노 레지아노, 체다 등): 미국 농무부는 곰팡이가 핀 곳의 둘레와 아래를 **2.5cm 이상** 넉넉히 잘라 내라고 안내해요. 칼이 곰팡이에 닿지 않게 하고 새 랩으로 다시 싸세요.\n"
    soft = "- **부드러운 치즈, 썰거나 간 치즈**(모차렐라, 크림치즈, 리코타, 브리, 슬라이스, 가루): **통째로 버리세요.** 보이지 않는 곳까지 번졌을 수 있어요.\n"
    rows = blue if kinds == {"blue"} else hard + soft if kinds == {"hard"} else hard + soft + blue
    return f"**치즈 종류에 따라 달라요.** {cant}\n\n{rows}\n넓게 피었거나 냄새가 이상하거나 어느 쪽인지 헷갈리면 버리시는 편이 좋아요."


_LACTOSE_MD = (
    "드셔도 되는지는 사람마다 달라 저희가 정해 드릴 수 없어요. 증상이 있으시면 **의사나 약사와 먼저 상의**해 주세요.\n\n"
    "치즈 종류에 따른 일반적인 차이만 말씀드리면 이래요.\n\n"
    "- **유당이 적은 편**: 체다, 에멘탈, 파르미지아노 레지아노처럼 숙성한 단단한 치즈. 만들고 숙성하는 동안 유당이 줄어요.\n"
    "- **유당이 더 남는 편**: 코티지치즈, 크림치즈, 가공치즈\n\n"
    "제품마다 다르니 포장의 영양정보와 원재료 표시를 확인해 주세요. 우유 **알레르기**는 유당과 다른 문제라 유당이 적은 치즈도 피하셔야 해요."
)


def left(got: dict, outs: list[str]) -> dict | None:
    """빼 달라고 한 치즈를 권하지 않는다. 권할 것이 없으면 None. 치즈·유제품을 통째로 뺀 대화면 설명만 하고 상품은 권하지 않는다."""
    if all_out := next((o for o in outs if re.search(r"^(?:치즈|유제품|우유)$", o)), None):
        return dict(got, out=all_out)
    if got["kind"] not in ("dish", "want", "sub") or not outs:
        return got
    bad = {n for o in outs for n in names_in(o)}
    if got["kind"] == "sub":
        return got if [s for s in _about(got["names"][0])["swap"] if s[0] not in bad] else None
    d = got[got["kind"]]
    picks = [p for p in d["picks"] if p[0] not in bad]
    return dict(got, **{got["kind"]: dict(d, picks=picks)}) if picks else None


def answer(got: dict) -> tuple[str, list[str]]:
    """(답, 이어서 누를 말)"""
    md, chips = _answer(got)
    if out := got.get("out"):
        note = f"앞에서 **{out}**{'은' if _jong(out) else '는'} 빼 달라고 하셔서 상품은 권하지 않고 설명만 드릴게요. 드시면 안 되는 재료라면 아래 치즈도 모두 피하셔야 해요."
        return f"{note}\n\n{md}", [c for c in chips if not c.endswith("찾아줘")]
    return md, chips


def _answer(got: dict) -> tuple[str, list[str]]:
    kind, names = got["kind"], got["names"]
    one = names[0] if names else None
    if kind == "make":
        if one is None:
            return _MAKE_MD, ["모차렐라는 왜 늘어나?", "에멘탈 구멍은 왜 생겨?", "레넷이 뭐야?"]
        return _make_md(one), [f"{one} 무슨 맛이야?", *_find([one])]
    if kind == "country":
        rows = [n for n, v in facts()["cheeses"].items() if v.get("from") == got["land"]]
        return _country_md(got["land"]), [f"{n} 뭐야?" for n in rows[:3]]
    if kind == "what":
        chips = [f"{one} 대신 뭐 써?"] if _about(one).get("swap") else []
        if _about(one).get("make"):
            chips.append(f"{one} 어떻게 만들어져?")
        return _what(one), [*chips, *_find([one])]
    if kind == "compare":
        return _compare(names, got.get("dish")), (
            []
            if got.get("dish")
            else ["까르보나라에는 뭐가 더 어울려?"]
            if set(names) == {"페코리노 로마노", "파르미지아노 레지아노"}
            else []
        ) + _find(names)
    if kind == "age":
        if one is None:
            return _AGE_MD, ["페코리노 로마노 숙성별 차이", "고다 숙성별 차이"]
        return f"{_neun(one)} 숙성 기간에 따라 맛과 쓰임이 달라요.\n\n{_about(one)['age']}", [
            f"{one} 어디에 써?",
            *_find([one]),
        ]
    if kind == "use":
        v = _about(one)
        return f"{_neun(one)} 이렇게 쓰면 좋아요.\n\n- **쓰는 곳**: {v['use']}.\n- **맛**: {v['taste']}.", [
            f"{one} 어떻게 보관해?",
            *_find([one]),
        ]
    if kind == "sub":
        rows = _about(one)["swap"]
        return f"{one} 대신 이렇게 쓸 수 있어요.\n\n{_bullets(rows)}", _find([r[0] for r in rows])
    if kind == "may":
        a, b = names[:2]
        note = next((w for n, w in _about(a).get("swap") or [] if n == b), None) or next(
            (w for n, w in _about(b).get("swap") or [] if n == a), None
        )
        rows = [(n, _about(n)["taste"]) for n in (a, b)]
        head = "네, 서로 바꿔 쓸 수 있어요. 맛은 달라져요." if note else "쓸 수는 있지만 맛과 식감이 꽤 달라져요."
        return f"{head}\n\n{_bullets(rows)}\n\n양은 조금 적게 시작해 맛을 보면서 맞추세요.", _find([a, b])
    if kind in ("dish", "want"):
        from app.services.chat import cheese_shelf

        d = got[kind]
        name = d["name"]
        head = (
            f"**{name}**에는 **{d['picks'][0][0]}**{_ro(d['picks'][0][0])} 시작해 보세요."
            if kind == "dish"
            else f"**{name}**{'을' if _jong(name) else '를'} 찾으시면 이 종류를 보세요."
        )
        return f"{head}\n\n{_bullets(d['picks'])}" + (f"\n\n{d['tip']}" if d.get("tip") else ""), (
            [f"{name} 레시피 알려줘"] if name == "까르보나라" else []
        ) + [cheese_shelf.ask_of(name), *_find([p[0] for p in d["picks"]])]
    if kind == "keep":
        return _keep_md(names), ["치즈 얼려도 돼?", "치즈에 곰팡이가 피면 어떡해?"]
    if kind == "freeze":
        return _freeze_md(names), ["치즈 어떻게 보관해?"]
    if kind == "mold":
        return _mold_md(names, got.get("sliced", False)), ["치즈 어떻게 보관해?"]
    if kind == "rind":
        return _rind_md(names), ["치즈 어떻게 보관해?"]
    if kind == "melt":
        return _melt_md(names), ["잘 녹는 치즈는 뭐야?"]
    fixed = {
        "types": _TYPES_MD,
        "choose": _CHOOSE_MD,
        "label": _LABEL_MD,
        "salty": _SALTY_MD,
        "grain": _GRAIN_MD,
        "lactose": _LACTOSE_MD,
        "hole": _HOLE_MD,
        "stretch": _STRETCH_MD,
        "stink": _STINK_MD,
        "rennet": _RENNET_MD,
        "raw": _RAW_MD,
    }
    more = {
        "types": ["피자에 어울리는 치즈는 뭐야?", "처음 먹기 좋은 치즈는 뭐야?", "프랑스 치즈 종류"],
        "label": ["콩테 뭐야?", "파르미지아노 레지아노 뭐야?"],
        "hole": ["에멘탈 어떻게 만들어져?"],
        "stretch": ["모차렐라 대신 뭐 써?"],
        "stink": ["냄새 순한 치즈는 뭐야?", "에푸아스 뭐야?"],
        "rennet": ["치즈는 어떻게 만들어져?"],
        "raw": ["콩테 뭐야?"],
        "choose": ["치즈 종류 알려줘", "자연치즈와 가공치즈 차이"],
        "salty": ["덜 짠 치즈는 뭐야?"],
    }
    return fixed[kind], more.get(kind, [])


# ── 사진 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
_MOST_PHOTOS = 3
_LICENSE_URL = {
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
    **{
        f"CC {k.upper()} {v}": f"https://creativecommons.org/licenses/{k}/{v}/"
        for k, v in (("by", "2.0"), ("by", "4.0"), ("by-sa", "3.0"), ("by-sa", "4.0"))
    },
}
_SHOW = {
    "types": ["모차렐라", "브리", "에푸아스", "고다", "파르미지아노 레지아노", "로크포르"],
    "hole": ["에멘탈"], "stretch": ["모차렐라"], "stink": ["에푸아스", "뮌스터", "림버거"], "raw": ["콩테", "로크포르"],
}  # fmt: skip


def photos(got: dict) -> list[dict]:
    """답 위에 보여 줄 사진 — 그 치즈의 사진만. 없으면 비워 둔다(비슷한 치즈로 채우지 않는다).

    치즈를 피해야 하는 대화와 곰팡이·보관·유당처럼 사진이 도움이 안 되는 답에는 붙이지 않는다."""
    kind, most = got["kind"], _MOST_PHOTOS
    if got.get("out"):
        return []
    if kind in ("dish", "want"):
        names = [p[0] for p in got[kind]["picks"]]
    elif kind == "country":
        names, most = [n for n, v in facts()["cheeses"].items() if v.get("from") == got["land"]], 6
    elif kind == "sub":
        names = [s[0] for s in _about(got["names"][0])["swap"]]
    elif kind in ("what", "compare", "age", "use", "may", "make", "rind"):
        names = got["names"]
    else:
        names, most = _SHOW.get(kind, []), 6
    table = photo_table()
    out: dict[str, dict] = {}
    for n in names:
        for k in [n, f"{n} (오래 숙성)"] if kind == "age" else [n]:
            if (v := table.get(k)) and v["photo"] not in out:
                out[v["photo"]] = {
                    "photo": v["photo"], "name": v.get("name") or k, "by": v["by"], "license": v["license"],
                    "url": f"https://commons.wikimedia.org/wiki/File:{quote(v['file'].replace(' ', '_'))}",
                    "license_url": _LICENSE_URL.get(v["license"]),
                }  # fmt: skip
    return list(out.values())[:most]


def _ro(word: str) -> str:
    c = ord(word[-1]) - 0xAC00
    return "로" if not 0 <= c < 11172 or c % 28 in (0, 8) else "으로"


def memo(got: dict, before: dict | None) -> dict:
    """다음 차례의 '어디에 써?'·'그럼 피자에는?'이 이을 것."""
    names = (
        got["names"] or [p[0] for p in (got.get(got["kind"]) or {}).get("picks") or []][:1]
        if got["kind"] in ("dish", "want")
        else got["names"]
    )
    old = before or {}
    told = (got.get("dish") or got.get("want") or {}).get("name")
    if not told and (not names or names == old.get("names")):      # 보관이나 맛을 이어 물어도 앞에서 말한 요리는 남긴다
        told = old.get("for")
    return {"names": names or old.get("names") or [], **({"for": told} if told else {})}


_BUY_IT = re.compile(
    r"^(?:그럼\s*|좋아\s*)?(?:그거|그걸로|그\s*치즈|이거|이걸로|둘\s*다)?\s*(?P<cap>[\d,만천\s]+원\s*(?:이하|대|안|미만)\S{0,3})?\s*(?:상품\s*)?(?:좀\s*)?(?:찾아|추천해|보여)\s*(?:줘|주세요|줄래|봐)\S{0,2}$"
)


def buy(text: str | None, before: dict | None) -> list[str]:
    """'그걸로 찾아줘'·'2만원 이하로 찾아줘' — 방금 이야기한 치즈를 찾는 말. 둘 이상이면 고르게 한다."""
    names = (before or {}).get("names") or []
    if not names or not (m := _BUY_IT.search(_t(text))):
        return []
    cap = f"{m['cap'].strip()} " if m["cap"] else ""
    return [f"{_SEARCH.get(n, n)} {cap}찾아줘" for n in names[:3]]
