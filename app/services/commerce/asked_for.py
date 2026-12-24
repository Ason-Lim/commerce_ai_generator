"""찾은 것과 다른 상품 거르기 — 과일을 찾는데 주스 · 국내산을 찾는데 수입산 (2026-12-16 사용자).

실제 서버: '선키스트 오렌지 추천'에 오렌지 소다·에너지 음료·카프리썬이, '자몽 추천'에 자몽칩이, '국내산 고등어'에 노르웨이 고등어가,
'국내산 식재료로 가족 반찬'에 남방대구가 추천됐다. 점수·정렬은 바꾸지 않고 **견주기 전에 후보에서만** 뺀다.
과일은 맞는 상품이 하나도 없으면 빼지 않고 그렇다고 알린다. 상품명만 본다 (쿠팡 검색은 분류·원산지를 주지 않음).
"""

from __future__ import annotations

import contextvars
import re

from app.services.commerce import made_out

# ── 과일을 찾을 때 ──────────────────────────────────────────────────────────
FRUITS = (
    "사과|배|귤|감귤|포도|청포도|샤인머스캣|샤인머스켓|딸기|참외|수박|복숭아|단감|홍시|키위|바나나|망고|자두|체리|블루베리|"
    "한라봉|천혜향|레드향|황금향|멜론|오렌지|레몬|라임|자몽|파인애플|무화과|석류|살구"
).split("|")
_SAME = ({"귤", "감귤", "한라봉", "천혜향", "레드향", "황금향"}, {"포도", "청포도", "샤인머스캣", "샤인머스켓"})
_NOT_FOR = r"(?!\s*(?:청?용|과(?![가-힣])|만들))"  # '주스용 사과'·'완숙토마토 주스과'·'잼 만들기 딸기'는 생과일
_F = "|".join(sorted(FRUITS, key=len, reverse=True))
_MADE = re.compile(
    rf"(?:주스|쥬스|잼|쨈|퓨레|시럽|식초|케이크|라떼|스무디|빙수|샐러드|모찌|타르트){_NOT_FOR}|(?<!과)즙(?!\s*용)|"
    r"음료|에이드|소다(?![가-힣])|탄산|스파클링|에너지\s*드링크|농축액|원액|카프리썬|"
    r"젤리(?!\s*(?:같|처럼|식감))|캔디|사탕|초콜릿|과자|쿠키|아이스\s*(?:크림|바(?![가-힣]))|셔벗|샤베트|요거트|요구르트|우유|"
    r"병조림|절임|조림|콩포트|넥타|퓌레|후[룻르]츠?\s*컵|컵\s*과일|"      # 2026-12-24: '복숭아'에 병조림·복숭아컵이 1번·3번
    r"(?:칩|말랭이|건과일?|동결\s*건조)(?![가-힣])|건조|말린|분말|가루|통조림|후르츠\s*칵테일|수제청|과일청|"
    rf"(?:{_F})(?:청|차|칩|맛|즙|컵)(?![가-힣])|(?:오렌지|레몬|딸기|포도|사과|자몽|망고|복숭아)향(?![가-힣])|"
    r"\d\s*ml(?![A-Za-z])|\d\.\d+\s*L(?![A-Za-z])|\d\s*리터",
    re.IGNORECASE,
)
# 손님이 과일 자체가 아니라 만든 것·쓰임을 말했으면 거르지 않는다 (과일 말이 들어간 다른 상품)
_ASK_OTHER = re.compile(
    r"냉동|얼린|소스|드레싱|안주|디저트|간식|빵|떡|인절미|크림|와인|세트\s*메뉴|마실|마시는|보충제|영양제|건강식품|오일|향수|"
    r"티백|(?<![가-힣])차(?![가-힣])|(?<![가-힣])청(?![가-힣])"
)


def fruit(query: str | None, text: str | None) -> str | None:
    """생과일을 찾는 말이면 그 과일 ('선키스트 오렌지' → '오렌지'). 주스·잼·칩처럼 만든 것을 찾으면 None."""
    query, text = made_out.strip(query), made_out.strip(text)       # '통조림 말고'의 통조림은 찾는 것이 아니다
    said = f"{query or ''} {text or ''}"
    if _MADE.search(said) or _ASK_OTHER.search(said):
        return None
    words = [w for w in re.split(r"[^가-힣A-Za-z0-9]+", query or "") if w]
    hit = [w for w in dict.fromkeys(w[1:] if w[0] == "생" and w[1:] in FRUITS else w for w in words) if w in FRUITS]
    return hit[0] if len(hit) == 1 else None


def _is_fruit(title: str, want: str) -> bool:
    if _MADE.search(title):
        return False
    if want in title:
        return True
    same = next((s for s in _SAME if want in s), {want})
    # 이름이 없고 다른 과일만 적혀 있으면 다른 상품 ('오렌지'에 '썬키스트 감귤')
    return any(w in title for w in same) or not any(len(w) > 1 and w in title for w in FRUITS)


def fresh_fruit(cards: list[dict], query: str | None, text: str | None) -> tuple[list[dict], str | None]:
    """(생과일 후보, 안내). 생과일이 하나도 없으면 그대로 두고 안내한다."""
    want = fruit(query, text)
    if not want or not cards:
        return cards, None
    kept = [c for c in cards if _is_fruit(c.get("title") or "", want)]
    if kept:
        return kept, None
    return cards, f"생{want} 상품을 찾지 못했어요 · 아래는 음료·간식처럼 {want}로 만들었거나 다른 과일인 상품이에요"


def only_fruit(cards: list[dict], query: str | None, text: str | None) -> list[dict]:
    """더 찾은 추가 후보에도 같은 기준 — 여기서는 남는 것이 없어도 채우지 않는다 ('복숭아'에 복숭아향 방울토마토, 2026-12-24)."""
    want = fruit(query, text)
    return [c for c in cards if _is_fruit(c.get("title") or "", want)] if want else cards


# ── 국내산을 찾을 때 ─────────────────────────────────────────────────────────
# 2026-12-16 저녁 사용자 결정: 고객이 말한 '국내산'은 안내가 아니라 **추천 자격**이다.
#   국내산 표기가 있는 상품만 추천·가격 비교·비교표·최저가 배지·추가 후보에 넣고, 나머지는
#   수입산(뺌) · 원산지 확인 필요(따로 접어 둠, 견주지 않음)로 나눈다. 채울 상품이 없다고 확인 필요 상품으로 채우지 않는다.
#   근거는 상품명의 판매자 표기(업체 상품은 산지 칸·확인 기록)뿐이다 — 브랜드·판매자 소재지·지역 이름으로 짐작하지 않는다.
DOMESTIC = re.compile(r"국내산|국산(?!화)")
_EXCEPT = re.compile(r"(?:수입산?|외국산)(?:은|는)?\s*(?:말고|빼고|빼\s*줘|제외|아닌|싫)")
_NOT_ONLY = re.compile(
    r"(?:국내산|국산)(?:이|은|을)?\s*(?:말고|아니|아닌|빼고|이든|든|상관)|"
    r"수입|외국산|원양산"
)
RELAX = re.compile(
    r"(?:수입산?|외국산)\s*(?:도|이어도|여도|이라도|라도)\s*(?:다\s*)?(?:괜찮|좋|돼|되|보|상관|포함|찾|추천|같이|함께)|"
    r"원산지(?:는|가|은)?\s*(?:상관\s*없|안\s*따|무관|아무)|국내산\s*(?:아니어도|아니라도|이?\s*아니여도)"
)
SHOW_UNSURE = re.compile(r"(?:미확인|확인\s*(?:안\s*된|못\s*한|필요)).{0,8}(?:상품|것|거|제품)?.{0,4}(?:보|볼)")
SHOW_CHIP, RELAX_CHIP = "원산지 미확인 상품 보기", "수입산도 보기"

_STATED = re.compile(r"국내산|(?<![가-힣])국산(?!화)|한우|한돈|우리\s*농산물")
# '국내산 천일염으로 절인 고등어' — 찾는 품목이 아니라 곁들인 재료의 산지 표기
_SIDE = re.compile(
    r"(?:국내산|국산)\s*(?:100\s*%\s*)?(천일염|소금|참기름|들기름|콩기름|고춧가루|양념|간장|된장|고추장|마늘|생강|밀가루|쌀가루|녹차|채소|야채)"
)
_MADE_HERE = re.compile(r"국내\s*(?:제조|가공|생산|손질|포장|작업|제작)")
# 이름만으로 수입·원양임을 아는 어종 + 나라 이름. 중국·일본은 '중국집'·'일본식'이 있어 '산'까지 본다
FOREIGN = re.compile(
    r"수입|원양산|중국산|일본산|남방\s*대구|은대구|메로(?![가-힣])|파타고니아|"
    r"노르웨이|러시아|칠레|호주(?!머니)|미국|베트남|태국|페루|캐나다|뉴질랜드|스페인|이탈리아|아르헨티나|세네갈|모리타니|"
    r"에콰도르|알래스카|대서양|필리핀|인도네시아|말레이시아|덴마크|네덜란드|우루과이|이스라엘|남아공|멕시코"
)
# 이번 차례에 국내산만 추천해야 하나 — 대화가 정한다 (앞에서 말한 조건을 잇거나 손님이 풀었을 때). None 이면 문장으로 본다
REQUIRED: contextvars.ContextVar = contextvars.ContextVar("origin_required", default=None)


def wants_domestic(text: str | None) -> bool:
    t = text or ""
    if RELAX.search(t):
        return False
    if _EXCEPT.search(t):  # '수입산 말고' — 국내산을 찾는 말
        return True
    return bool(DOMESTIC.search(t)) and not _NOT_ONLY.search(t)


def required(text: str | None) -> bool:
    said = REQUIRED.get()
    return wants_domestic(text) if said is None else said


def without_origin(text: str | None) -> str:
    """조건을 풀고 다시 찾을 문장 — '국내산 고등어 추천해 줘' → '고등어 추천해 줘'."""
    t = re.sub(r"(?:수입산?|외국산)(?:은|는)?\s*(?:말고|빼고|제외하고|제외|아닌)", " ", text or "")
    return " ".join(re.sub(r"(?:국내산|국산(?!화))(?:으로만|으로|만|인)?", " ", t).split())


def origin_of(card: dict, item: str | None = None) -> tuple[str, str]:
    """('domestic'|'foreign'|'unknown'|'conflict', 근거 한 줄).  item: 찾는 품목 ('국내산 마늘'을 찾으면 마늘은 곁들인 재료가 아니다)."""
    title = card.get("title") or ""
    facts = [str(v) for k in ("trace_region", "origin_declared") if (v := card.get(k))]
    sides = [m for m in _SIDE.finditer(title) if m.group(1) not in (item or "")]
    body = title
    for m in reversed(sides):
        body = body[: m.start()] + body[m.end() :]
    home = bool(_STATED.search(body)) or any(_home(f) for f in facts)
    away = bool(FOREIGN.search(title)) or any(FOREIGN.search(f) or re.search(r"중국|일본", f) for f in facts)
    if home and away:
        return "conflict", "국내산과 수입산 표시가 함께 있어 어느 쪽인지 확인이 필요해요"
    if home:
        return "domestic", "상품명에 국내산 표기가 있어요 (판매자 표기)"
    if away:
        return "foreign", "상품명에 수입산으로 보이는 표시가 있어요"
    if sides:
        return "unknown", f"'국내산'이 {sides[0].group(1)}에 붙은 표기라 주재료 원산지는 알 수 없어요"
    if _MADE_HERE.search(title):
        return "unknown", "국내에서 만들었다는 표기만 있어요 — 원재료 원산지와는 달라요"
    return "unknown", "상품명에 원산지 표기가 없어요"


def _home(fact: str) -> bool:
    return bool(re.search(r"국내|국산|한국|대한민국", fact)) or not (
        FOREIGN.search(fact) or re.search(r"중국|일본", fact)
    )


def split(cards: list[dict], item: str | None = None) -> dict:
    """{'keep': 국내산 표기, 'unsure': 확인 필요(까닭 붙임), 'foreign': 수입산}. 순서는 그대로."""
    out: dict[str, list[dict]] = {"keep": [], "unsure": [], "foreign": []}
    for c in cards:
        state, why = origin_of(c, item)
        if state == "domestic":
            out["keep"].append(c)
            title = c.get("title") or ""
            if not DOMESTIC.search(title):
                out.setdefault("by_word", []).extend(w for w in ("한우", "한돈") if w in title)
        elif state == "foreign":
            out["foreign"].append(c)
        else:
            out["unsure"].append(unranked(c, why))
    return out


def note_words(info: dict, *parts: dict) -> dict:
    """고른 상품에서 실제로 읽은 표기(한우·한돈)를 안내에 쓰도록 모은다 (2026-12-17 — 안내만 예전 문구로 남았다)."""
    for p in parts:
        info.setdefault("by_word", []).extend(p.get("by_word") or ())
    return info


def unranked(card: dict, why: str) -> dict:
    """견주지 않은 상품 — 다른 상품과 견준 역할·사유(최저가 배지 등)를 비우고 까닭만."""
    return dict(card, role=None, role_label=None, reason=None, reasoning=None, why=[{"text": why, "basis": "note"}])


def note(info: dict) -> str | None:
    """추천 목록 앞 한 줄 — 무엇을 기준으로 골랐고 무엇을 뺐는지."""
    if not info:
        return None
    bits = []
    if n := len(info["unsure"]):
        bits.append(f"원산지를 확인하지 못한 {n}개")
    if n := info["foreign"]:
        bits.append(f"수입산으로 보이는 {n}개")
    # 2026-12-17 GPT 검토: 상품명에 '한우'만 있는데 '국내산 표기'라고 했다 — 실제로 읽은 표기를 말한다
    said = [w for w in ("한우", "한돈", "우리 농산물") if w in (info.get("by_word") or ())]
    what = f"상품명에 국내산({'·'.join(said)} 포함) 표기가" if said else "상품명에 국내산 표기가"
    return f"{what} 있는 상품만 골랐어요" + (f" · {'와 '.join(bits)}는 추천에서 뺐어요" if bits else "")


def none_note(info: dict, item: str) -> str:
    """국내산 표기 상품이 하나도 없을 때."""
    return f"이번 검색 결과에서는 상품명으로 국내산을 확인할 수 있는 {item} 상품을 찾지 못했어요"
