"""2026-12-26 사용자(참송이버섯 대화): '같이 먹으면 좋은 소고기'가 '차이' 제목·일반 소고기 검색으로 끝나던 것.

식품 이름을 바꿔도 같은 규칙으로 답하는지 본다. AI 는 정해 둔 답으로 대신한다."""

from __future__ import annotations

import json

import pytest

from app.services.chat import first_read as fr
from app.services.chat import with_food as wf
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat

MENUS = {
    "menus": [
        {"name": "버섯 버터구이", "how": "버터를 두른 팬에 노릇하게 구워요"},
        {"name": "버섯 솥밥", "how": "씻은 쌀 위에 얹어 밥을 지어요"},
        {"name": "버섯 3분 볶음", "how": "3분 볶아요"},
    ],
    "picks": [
        {"name": "사과", "why": "새콤해서 기름진 맛을 덜어 줘요"},
        {"name": "와인", "why": "잘 어울리는 술이에요"},
    ],
}
GOODS = {
    "소고기 등심": [
        ("호주산 청정우 등심 소고기 덩어리 헬스 다이어트 식단 1kg", 17900),
        ("투뿔 한우 등심 선물세트 구이용 1kg", 93300),
        ("호주산 소고기 등심 구이용 500g", 15900),
        ("한우 등심 스테이크 300g", 29900),
        ("한우 등심 국거리 500g", 9900),
    ],
    "소고기 불고기용": [("호주산 소고기 불고기용 600g", 11900)],
    "돼지고기 목살": [("한돈 목살 구이용 500g", 9900), ("한돈 목살 찌개용 500g", 7900)],
}


class Shop:
    def __init__(self):
        self.calls = []

    def __call__(self, query, priority=None, session_id=None, **_):
        self.calls.append(query)
        rows = next((v for k, v in GOODS.items() if k in query), [(f"{query} 500g", 9900)])
        return {
            "items": [
                {
                    "product_name": n,
                    "price": p,
                    "product_url": f"https://www.coupang.com/vp/products/{p}{i}",
                    "is_coupang": True,
                }
                for i, (n, p) in enumerate(rows)
            ]
        }


class Talk:
    def __init__(self, db, ai=MENUS, first=None):
        self.shop, self.sent = Shop(), []

        def reader(text):
            self.sent.append(json.loads(text))
            if ai is None:
                raise TimeoutError
            return ai

        self.s = ChatService(db, shopping=self.shop, recipe_chat=RecipeChat(statement_factory=str), with_reader=reader,
                             first_reader=first, food_tips=lambda t: {"food": "참송이버섯", "tips": [], "cook": COOK, "buy_with": ["버터"]})  # fmt: skip
        self.sid = None

    def __call__(self, say):
        n = len(self.shop.calls)
        r = self.s.handle(self.sid, message=say)
        self.sid = r["session_id"]
        self.new = self.shop.calls[n:]
        self.text = "\n".join(str(b["data"].get("md") or "") for b in r["blocks"])
        self.chips = [
            c
            for b in r["blocks"]
            if b["type"] == "chips"
            for c in (b["data"].get("items") or b["data"].get("chips") or [])
        ]
        self.lists = [b["data"] for b in r["blocks"] if b["type"] == "product_list"]
        self.stage = r["stage"]
        return r


COOK = {
    "prep": "젖은 천으로 겉만 닦아요",
    "heat": "중간 불로 달군 팬을 써요",
    "steps": ["겹치지 않게 올려요", "노릇해지면 뒤집어요", "소금을 뿌려요"],
    "done": "겉이 노릇해요",
}


@pytest.fixture
def talk(sqlite_db):
    return Talk(sqlite_db)


# ── 관계 읽기 ───────────────────────────────────────────────────────────────────────────────────────────────────────
PAIRS = [("참송이 버섯", "소고기"), ("연어", "채소"), ("두부", "버섯"), ("김치", "돼지고기"), ("파스타", "해산물"), ("된장찌개", "고기"), ("토마토", "과일")]  # fmt: skip


@pytest.mark.parametrize(("a", "b"), PAIRS)
@pytest.mark.parametrize("form", ["{a}{wa} 같이 먹으면 좋은 {b}", "{a}{wa} 잘 어울리는 {b} 추천해 줘", "{a}{wa} 함께 먹을 {b} 뭐가 좋아?"])  # fmt: skip
def test_together_is_read_for_any_food(a, b, form):
    got = wf.read(form.format(a=a, wa=wf.wa(a)[-1], b=b), {})
    assert got and (got["base"], got["target"], got["buy"]) == (a, b, False)


@pytest.mark.parametrize(("a", "b"), PAIRS)
def test_difference_is_not_together(a, b):
    assert wf.read(f"{wf.wa(a)} {b}의 차이가 뭐야?", {}) is None


@pytest.mark.parametrize(("a", "b"), PAIRS)
def test_two_asks_are_both_read(a, b):
    got = wf.read(f"{a} 요리 여러 개와 어울리는 {b}도 알려줘", {})
    assert got["base"] == a and got["menus"]


@pytest.mark.parametrize(
    "say",
    ["아이랑 같이 먹을 소고기 추천해 줘", "저녁에 먹을 소고기 추천해 줘", "친구와 함께 먹을 고기", "캠핑에 어울리는 고기 추천해줘", "가지랑 같이 먹으면 안 되는 채소",
     "와인이랑 어울리는 소고기", "참송이버섯이랑 구워 먹을 소고기 등심 찾아줘", "당뇨인데 두부랑 같이 먹을 채소", "소고기 추천해 줘"],
)  # fmt: skip
def test_not_food_with_food(say):
    assert wf.read(say, {}) is None


def test_every_row_of_the_table_is_complete():
    t = wf.table()
    for name, e in t["targets"].items():
        for use in [k for k in t["uses"] if k in e]:
            assert e[use]["form"] and 2 <= len(e[use]["picks"]) <= 3, (name, use)
            for pick, find, why in e[use]["picks"]:
                assert not wf._BAD.search(why), why
                assert wf.unfit(find, name, use) is None, (name, use, find)


def test_menus_are_about_the_base_food():
    """요리 소개가 함께 물은 소고기 요리로만 채워지던 것 — 종류를 AI 에게 물어야 하는 식품만 함께 적는다."""
    known = json.loads(wf.payload({"base": "참송이 버섯", "target": "소고기"}, True, []))
    assert known["함께 먹을 식품"] == "없음" and known["바라는 것"] == ["요리"]
    asked = json.loads(wf.payload({"base": "브리 치즈", "target": "과일"}, True, []))
    assert asked["함께 먹을 식품"] == "과일" and asked["바라는 것"] == ["요리", "종류"]


# ── 대화 ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_reported_talk(talk):
    talk("참송이버섯 구워 먹는 법이랑 어울리는 재료 알려줘")
    assert not talk.lists and not talk.new and "**순서**" in talk.text and "참송이버섯 상품 찾아줘" in talk.chips
    talk("다양한 참송이 버섯 요리를 소개해 주세요. 그리고 참송이 버섯과 같이 먹으면 좋은 소고기도 추천해 주세요")
    assert "버섯 솥밥" in talk.text and "3분" not in talk.text
    assert "등심" in talk.text and "불고기용" in talk.text and "샤브샤브용" in talk.text and "계획인가요?" in talk.text
    assert not talk.new and "굽는 법을 물으셔서" in talk.text
    assert talk.sent == [
        {
            "기준 재료": "참송이 버섯",
            "함께 먹을 식품": "없음",
            "먹는 방법": "모름",
            "빼는 식품": [],
            "바라는 것": ["요리"],
        }
    ]
    talk("참송이 버섯과 같이 먹으면 좋은 소고기 부위")
    assert "차이" not in talk.text and "참송이 버섯과 잘 어울리는 소고기" in talk.text and not talk.new
    talk("구워 먹을 거야")
    assert "채끝" in talk.text and "불고기용" not in talk.text.split("살 때")[0] and not talk.new
    talk("그럼 상품 보여줘")
    assert talk.new == ["소고기 등심"]
    first = talk.lists[0]["items"]
    assert "선물세트" not in str(first) and "헬스" not in str(first) and "국거리" not in str(first)
    talk("가격 낮은 순으로")
    assert "헬스" not in talk.lists[0]["items"][0]["title"] and "국거리" not in talk.lists[0]["items"][0]["title"]


def test_only_the_food_changes(talk):
    talk("참송이 버섯과 같이 먹으면 좋은 소고기 부위")
    talk("소고기 말고 돼지고기로, 둘이 팬에 구울 거야")
    assert "참송이 버섯과 구워 먹을 돼지고기" in talk.text and "목살" in talk.text and "2명 · 팬" in talk.text
    assert "등심" not in talk.text and not talk.new
    talk("목살 찾아줘")
    assert talk.new == ["돼지고기 목살"] and "구이용" in talk.lists[0]["items"][0]["title"]
    talk("굽는 대신 전골로")
    assert talk.new == ["앞다리살"] and "전골" not in talk.new[0]


def test_buy_words_go_to_search_with_budget(talk):
    talk("참송이버섯이랑 구워 먹을 소고기 3만원 이하로 찾아줘")
    assert talk.new == ["소고기 등심"] and all(x["price"] <= 30000 for x in talk.lists[0]["items"])


def test_no_shopping_when_told(talk):
    talk("참송이버섯 사는 건 말고 활용법만 알려줘")
    assert not talk.new and "버섯 솥밥" in talk.text and not talk.lists


def test_ai_down_still_answers_what_the_table_knows(sqlite_db):
    t = Talk(sqlite_db, ai=None)
    t("참송이버섯 요리 여러 개와 어울리는 소고기도 알려줘")
    assert "참송이버섯 볶음" in t.text and "채끝" in t.text and "AI가" not in t.text


def test_food_outside_the_table_uses_checked_ai(talk):
    talk("토마토랑 잘 어울리는 과일은?")
    assert "사과" in talk.text and "와인" not in talk.text and "AI가 정리한" in talk.text
    talk("사과 찾아줘")
    assert talk.new and "사과" in talk.new[0]


def test_other_food_leaves_the_talk(talk):
    talk("참송이 버섯과 같이 먹으면 좋은 소고기 부위")
    talk("귤 추천해 줘")
    assert talk.new == ["귤"]


def test_refused_food_is_not_offered(talk):
    talk("삼겹살은 빼줘")
    talk("김치랑 같이 구워 먹을 돼지고기 추천해 줘")
    assert "목살" in talk.text and "삼겹살" not in talk.text


# ── 제목과 표기 ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _compare(say, a, b):
    got, _ = fr.validate(
        {"act": "compare", "confidence": "high", "pair": [a, b], "say": "함께 구우면 향이 살고 식감이 좋아요."}, say
    )
    return got


def test_compare_title_follows_the_relation():
    assert _compare("바게트와 같이 먹으면 좋은 스프", "바게트", "스프")["act"] == "explain"
    assert "차이" in fr.compare_md(_compare("보리차랑 옥수수차 차이가 뭐야", "보리차", "옥수수차"))
    assert "**버터 대신 마가린**" in fr.compare_md(_compare("버터 대신 마가린 써도 돼?", "버터", "마가린"))
    assert "**버터 대신 마가린**" in fr.compare_md(_compare("마가린을 버터 대신 써도 돼?", "마가린", "버터"))


def test_same_name_and_price_is_counted_once(sqlite_db, monkeypatch):
    monkeypatch.setitem(GOODS, "표고버섯", [("국산 표고버섯 500g", 9900), ("국산 표고버섯 500g", 9900), ("국산 표고버섯 500g", 8900), ("생 표고버섯 1kg", 15900)])  # fmt: skip
    t = Talk(sqlite_db)
    t("표고버섯 추천해 줘")
    rows = [(x["title"], x["price"]) for b in t.lists for x in b["items"]]
    assert len(rows) == len(set(rows)) == 3 and "후보 3개" in t.text
