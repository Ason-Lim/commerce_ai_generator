"""대화창의 급상승 '더 보여줘'와 계산·출처·추천 기준 질문 (2026-12-04 사용자 결정, 같은 날 첨부안으로 개정).

1. 급상승 목록을 보여 준 뒤 '더 보여줘'·'나머지도' — **남은 항목이 있으면 먼저 보여 주고**, 다 보여 줬으면
   '현재 제공하는 목록은 여기까지예요' + 네이버 데이터랩 안내 (데이터랩에 같은 목록이 있다고 약속하지 않는다).
   (처음 묻는 '요즘 뜨는 식품' 은 hot.py, 상품 추천 뒤의 '더 보여줘' 는 followup.py.)
2. 계산·출처·추천 기준·배수 뜻·기준일·광고 여부 질문 — 범위 밖으로 돌리지 않고 확인된 기준을 짧게 답한다.
   내부 코드·가중치는 말하지 않는다. 식품·레시피 질문('김치 어떻게 만들어', '사과 어떻게 골라')은 잡지 않는다.
"""

from __future__ import annotations

import re

from app.services.chat import hot as hot_mod

DATALAB_URL = "https://datalab.naver.com/"
MORE_RE = re.compile(r"더|나머지|전부|전체|추가로?|계속|또|다른\s*(?:거|것|식품)|다\s*(?:보여|알려)")
_MORE_WORDS = re.compile(r"보기|더|나머지|전부|전체|추가로?|계속|또|다른|다(?=\s*(?:보여|알려))|있어|없어|볼래|보고\s*싶어")

# 분석 방법 질문: 데이터·분석 말 + 방법을 묻는 말 (둘 다 있어야 한다)
_DATA_WORDS = re.compile(r"데이터|분석|알고리즘|로직|검색량|검색\s*지수|상대\s*지수|지수|배수|급상승\s*(?:기준|계산)|데이터랩|"
                         r"크롤링|수집|API|에이피아이|모델|학습|통계|계산(?:법|식|방식)?|산출|집계|점수|가중치|순위\s*(?:기준|계산)")
_HOW_WORDS = re.compile(r"뭐(?:야|예요|에요|임|니)|뭔가요|어떻게|방법|방식|원리|어디서|어디에서|출처|뭘로|무엇으로|무슨|어떤|기준|설명|구조|알려|궁금|원천|소스")
_STRONG_DATA = re.compile(r"데이터|분석|알고리즘|로직|크롤링|API|지수|배수|모델|학습|산출|집계|가중치|계산")
_FOOD_TALK = re.compile(r"만들|요리|레시피|조리|보관|손질|먹|고르|골라|사[야고]|살까|추천|맛")


def hot_shown(state: dict) -> bool:
    """이 대화에서 급상승 목록을 이미 보여 줬나."""
    return any(t.get("stage") == "shopping_hot" for t in (state or {}).get("turns") or [])


def asks_more_hot(text: str, state: dict) -> bool:
    """급상승 목록을 보여 준 뒤의 '더 보여줘'·'지금 뜨는 식품 나머지도'."""
    t = (text or "").strip()
    if not t or len(t) > 40 or not hot_shown(state) or not MORE_RE.search(t):
        return False
    last = ((state or {}).get("turns") or [{}])[-1].get("stage")
    if not hot_mod.HOT_RE.search(t) and last != "shopping_hot":
        return False                    # 상품 추천 뒤의 '더 보여줘' 는 상품 이어 묻기(followup)
    rest = hot_mod.HOT_RE.sub(" ", t)
    rest = _MORE_WORDS.sub(" ", rest)
    rest = hot_mod._GENERIC.sub("", rest)
    return not rest                     # 상품 이름이 남으면('귤 더 보여줘') 그 상품 검색


def asks_method(text: str) -> bool:
    """'급상승은 어떻게 계산해?'·'데이터 어디서 가져와?'·'추천 알고리즘이 뭐야?'"""
    t = (text or "").strip()
    if not t or len(t) > 80:
        return False
    if not (_DATA_WORDS.search(t) and _HOW_WORDS.search(t)):
        return False
    # '검색량 많은 사과 추천' 같은 식품 질문은 아니다 — 방법 말이 데이터 말 없이 식품 말에만 붙은 경우
    return not (_FOOD_TALK.search(t) and not _STRONG_DATA.search(t))


HOT_MORE_CHIP = "뜨는 식품 더 보기"
HOT_END_TEXT = ("현재 제공하는 목록은 여기까지예요. 다른 검색어의 추이가 궁금하시면 "
                f"**[네이버 데이터랩]({DATALAB_URL})**에서 직접 조회해 보실 수 있어요.\n\n"
                "목록의 식품 이름을 말씀해 주시면 상품과 레시피를 찾아 드릴게요.")

# 질문 종류 → 알아보는 말 (위에서부터 먼저 맞는 것)
_TOPICS: list[tuple[str, re.Pattern]] = [
    ("sales", re.compile(r"(?:검색|뜨는|급상승).*(?:많이\s*팔|잘\s*팔|판매량|팔린다)|(?:많이\s*팔린다|판매량)\S*\s*(?:는\s*)?뜻")),
    ("times", re.compile(r"\d+\s*배.*\d+\s*배|배수가?\s*(?:크|높|많)\S*\s*(?:면|게|다고)?.*(?:인기|더|많)")),
    ("date", re.compile(r"기준일|(?:언제|며칠|몇\s*일)\s*(?:기준|자료|데이터)|오늘\s*(?:자료|데이터)(?:야|예요|인가요|이야|\?|$)")),
    ("rank_volume", re.compile(r"순위.*(?:검색량|검색).*(?:줄|떨어|내려)|순위.*올랐.*줄")),
    ("not_listed", re.compile(r"(?:목록|리스트)에\s*없으면|없으면\s*인기\s*없")),
    ("ad", re.compile(r"광고.*추천|추천.*광고|수수료.*(?:추천|순서|때문)|광고\s*상품")),
    ("order", re.compile(r"(?:추천\s*)?순서(?:가|는)?\s*(?:인기|판매)\s*순|인기\s*순(?:이야|인가요|이에요|이니|\?)|판매량\s*순(?:이야|인가요|이에요|\?)")),
    ("algorithm", re.compile(r"알고리즘|로직|추천\s*기준(?:이|은|이야|이\s*뭐)|어떻게\s*추천")),
    ("source", re.compile(r"(?:데이터|자료|정보|목록)\S*\s*(?:는\s*)?(?:어디서|어디에서|어디|출처)|출처(?:가|는)?\s*(?:어디|뭐)|데이터\s*원천")),
]


def method_topic(text: str) -> str | None:
    """계산·출처·기준 질문의 종류. 식품·레시피 질문이면 None."""
    t = (text or "").strip()
    if not t or len(t) > 80:
        return None
    for name, rx in _TOPICS:
        if rx.search(t):
            return name
    return "calc" if asks_method(t) else None


def topic_answer(topic: str, data_until: str | None = None) -> str:
    """확인된 기준만 짧게 (내부 코드·가중치는 말하지 않는다). data_until: 'YYYY-MM-DD' 또는 None."""
    day = _day(data_until)
    since = f" **{day}**까지의 자료예요." if day else ""
    return {
        "sales": "검색 관심이 늘었다는 뜻이에요. 판매량이 늘었거나 품질이 좋다는 의미는 아니에요.",
        "times": "배수는 각 식품의 **평소(약 한 달 전) 검색량과 비교한 값**이에요. "
                 "배수가 크다고 검색량 자체가 더 많다는 뜻은 아니에요.",
        "date": (f"이 목록의 데이터 기준일은 **{day}**이에요. 하루 한 번 갱신해요." if day
                 else "오늘의 급상승 리포트가 아직 없어요. 하루 한 번 갱신해요."),
        "rank_volume": "네. 순위는 다른 검색어와 견준 상대적인 위치이고, 검색량 변화는 그 검색어의 과거와 비교한 값이라 "
                       "서로 다르게 움직일 수 있어요.",
        "not_listed": "그렇지는 않아요. 이 목록은 정해진 수집 범위와 급상승 기준으로 고른 결과라, 목록에 없어도 "
                      "꾸준히 많이 찾는 식품일 수 있어요.",
        "ad": "추천 카드에는 쿠팡 파트너스 **제휴 링크**가 들어갈 수 있어요. 수수료는 상품 가격과 추천 순서에 영향을 주지 않고, "
              "상품은 말씀하신 조건에 맞는 후보를 같은 기준으로 견줘 골라요.",
        "order": "판매량 순서가 아니에요. 추천 상품은 말씀하신 조건에 맞는 후보를 같은 기준(100g당 가격·배송비 등)으로 견준 결과이고, "
                 "판매량 순위인지 확인되지 않은 목록은 인기순이라고 표시하지 않아요.",
        "algorithm": "검색 관심과 상품 추천은 별개예요. 상품은 말씀하신 조건(예산·용량·용도)에 맞는 후보를 "
                     "같은 기준(100g당 가격·배송비 등)으로 견줘 골라요. 이번에 적용한 기준은 추천 카드 위 **고른 기준**에 적어 드려요.",
        "source": "이 목록은 **네이버 데이터랩 검색어 트렌드(상대 지수)**를 바탕으로 trendguide가 다시 분석했어요." + since
                  + " 검색이 늘어난 원인은 확인된 사실이 아니라 블로그 제목에서 찾은 단서와 AI 추정이에요.",
        "calc": "그 식품의 **최근 검색 관심을 평소(약 한 달 전)와 비교해** 늘어난 폭을 봐요. "
                "네이버 데이터랩 검색어 트렌드(상대 지수)를 쓰고, 블로그 글·식품 검색어 순위·유튜브 영상이 함께 늘었는지도 표시해요."
                + since + " 자세한 목록은 **[지금 뜨는 식품](/#/hot)**에서 볼 수 있어요.",
    }[topic]


def _day(data_until: str | None) -> str | None:
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", data_until or "")
    return f"{int(m.group(2))}월 {int(m.group(3))}일" if m else None
