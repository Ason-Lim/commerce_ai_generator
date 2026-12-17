"""2026-12-17 사용자 시나리오 — '이거 사도 돼?'·'어디서 구해?'·'진짜 효과 있어?'는 물은 것에 먼저 답한다.

운영에서는 11개 모두 문장 일부를 상품으로 검색했다('그 과자'·'빵집'·'디저트'·'초록색 음료').
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import ask_judge
from app.services.trends import interest
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp, md, titles
from tests.services.chat.test_shop_ask_2026_12_16 import chips, svc

SHOP = {
    "참송이버섯": [
        _cp("참송이버섯 1kg 가정용", 15900, 1),
        _cp("참송이버섯 선물세트 2kg", 39000, 2),
        _cp("참송이버섯 500g", 9900, 3),
    ],
    "LA갈비": [
        _cp("양념 LA갈비 800g", 29900, 4),
        _cp("LA갈비 초이스 1.2kg", 45900, 5),
        _cp("LA갈비 선물세트 3kg", 119000, 6),
    ],
    "휘낭시에 선물세트": [_cp("휘낭시에 10개 선물세트", 22000, 7), _cp("선물 포장 상자", 3000, 8)],
    "슈톨렌": [_cp("슈톨렌 490g", 30150, 9)],
    "머랭롤": [_cp("딸기 머랭롤 (냉동)", 18900, 10)],
    "밀푀유나베 밀키트": [_cp("밀푀유나베 밀키트 900g", 15900, 11)],
    "어묵탕": [_cp("부산 어묵탕 400g", 6900, 12)],
    "호빵": [_cp("단팥 호빵 8개", 7900, 13)],
    "핫초코": [_cp("핫초코 20개입", 8900, 14)],
    "양송이 크림스프": [_cp("양송이 크림스프 180g", 3500, 15)],
    "티라미수": [_cp("티라미수 100g", 4900, 16)],
    "크림빵": [_cp("우유 크림빵 500g", 10000, 17), _cp("생크림빵 400g", 12000, 18)],
}
BAD = {
    "그 과자",
    "빵집",
    "디저트",
    "초록색 음료",
    "있어",
    "유행",
    "살 만한 거",
    "제로 슈거 탄산",
    "올리브오일",
    "저당 아이스크림",
}


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    interest._CACHE.clear()
    monkeypatch.setattr(interest, "today_kst", lambda: dt.date(2026, 12, 17))
    yield
    interest._CACHE.clear()


def value(name: str, day: dt.date) -> float:
    """식품마다 흉내 낸 모양: 명절 · 겨울 · 지나간 유행 · 꾸준."""
    if name in ("참송이버섯", "LA갈비"):
        near = any(0 <= (h - day).days <= 21 for h in interest.HOLIDAYS)
        grow = 1 + 0.4 * max(0, day.year - 2023) if name == "참송이버섯" else 1
        return (100 if near else 15) * grow
    if name in ("어묵탕", "호빵", "핫초코", "붕어빵", "군고구마", "슈톨렌"):
        return 80.0 if day.month in (11, 12, 1) else 12.0
    if name in ("탕후루", "말차"):
        return 100.0 if dt.date(2025, 7, 1) <= day <= dt.date(2025, 9, 30) else 5.0 if day.year >= 2025 else 4.0
    if name == "머랭롤":
        return 60.0 if day >= dt.date(2026, 11, 20) else 1.0
    return {"말차라떼": 40.0, "케일주스": 35.0}.get(name, 20.0 + day.isocalendar()[1] % 3)


def datalab(body):
    start, end = (dt.date.fromisoformat(body[k]) for k in ("startDate", "endDate"))
    days = [start + dt.timedelta(weeks=i) for i in range((end - start).days // 7 + 1)]
    return {
        "results": [
            {
                "title": g["groupName"],
                "data": [{"period": d.isoformat(), "ratio": value(g["keywords"][0], d)} for d in days],
            }
            for g in body["keywordGroups"]
        ]
    }


class Talk:
    def __init__(self, db, post=datalab):
        self.s, self.shop = svc(db, SHOP)
        self.s.trend_interest, self.sid = post, None
        self.s.trend_report = lambda: {"items": [], "data_until": "2026-12-16"}

    def __call__(self, say):
        n = len(self.shop.calls)
        self.r = self.s.handle(self.sid, message=say)
        self.sid, self.calls = self.r["session_id"], self.shop.calls[n:]
        assert not BAD & set(self.calls), self.calls
        return md(self.r)

    @property
    def all(self):
        return str(self.r["blocks"])


# ── 시나리오 1~3 ────────────────────────────────────────────────────────────────────────
def test_case1_trend_then_buy_then_budget_then_frank(sqlite_db):
    t = Talk(sqlite_db)
    m = t("요즘 참송이버섯 아직도 유행이야?")
    assert "설·추석 앞에" in m and "작년 같은 때" in m and "유행은 지나갔어요" not in m
    m = t("그럼 이거 사도 돼? 너무 비싸면 안 사고 싶은데.")
    assert "9,900원~39,000원" in m and "사셔도 괜찮아요" in m and "무조건" not in m
    t("1만 원대에서 살 만한 거 있어?")
    assert t.calls == ["참송이버섯"] and titles(t.r)[0] == "참송이버섯 1kg 가정용"
    m = t("유행이 지난 거면 솔직히 말해줘.")
    assert "유행이 지난 식품은 아니에요" in m and not t.calls


def test_frank_admits_a_faded_fad_and_offers_alternatives(sqlite_db):
    t = Talk(sqlite_db)
    t("탕후루 아직도 유행이야?")
    m = t("솔직히 말해 줘")
    assert "솔직히 말씀드리면 유행은 지났어요" in m and "대신 무엇을 찾나" in m


def test_case2_la_galbi(sqlite_db):
    t = Talk(sqlite_db)
    m = t("LA갈비 아직도 연말에 많이 해먹는 편이야?")
    assert "연말에 많이 찾는 편은 아니에요" in m and "설·추석 앞에 훨씬" in m and "12월" in m
    t("5만 원 안에서 살 만한 거 추천해 줘.")
    assert t.calls == ["LA갈비"]
    m = t("이거 사도 돼? 사람이 네 명인데.")
    assert "4명이 드시기에는" in m and "한 명에 약 300g" in m and "5만원 이하**를 넘어요" in m and not t.calls
    m = t("유행 따라가는 느낌 말고, 그냥 맛있는 걸로 바꿔줘.")
    assert "유행은 빼고" in m and "정해 드리지 못해요" in m and not t.calls
    t("이 중에서 양념된 것만 보여 줘")
    assert titles(t.r) == ["양념 LA갈비 800g"] and not t.calls


def test_case3_comfort_and_trend(sqlite_db):
    t = Talk(sqlite_db)
    m = t("요즘 위로가 되는 음식으로 뭐가 뜨고 있어?")
    assert "호빵" in m and "어묵탕" in m and "스트레스" not in t.calls and "위로" not in t.calls
    m = t("그중에서 아직도 유행인 것만 알려줘.")
    assert "반짝 유행은 아니에요" in m and not t.calls
    m = t("이거 사도 돼? 혼자 먹으려고.")
    assert "혼자 드시기에는" in m and not t.calls
    m = t("유행이랑 상관없이 그냥 맛있고 편한 걸로 다시 추천해 줘.")
    assert (
        set(t.calls) == {"양송이 크림스프", "티라미수"} and "혼자 먹을 양" in t.all and "요즘 많이 찾는 것" not in t.all
    )


# ── P · A · H · E ───────────────────────────────────────────────────────────────────────
def test_p01_price_and_amount(sqlite_db):
    t = Talk(sqlite_db)
    m = t("편의점 신상 말차 크림빵 4,500원인데 이거 사도 돼?")
    assert "말차 크림빵" in m and "100g당 4,500원" in m and "자료에 없어서" in m and "g 안팎" in m
    assert not any(b["type"] == "product_list" for b in t.r["blocks"])


def test_p02_low_sugar_is_not_low_calorie(sqlite_db):
    t = Talk(sqlite_db)
    m = t("SNS에서 난리 난 저당 아이스크림, 다이어트 중인데 이거 사도 돼?")
    assert "살이 안 찌는 아이스크림은 아니에요" in m and "57~201kcal" in m and "설사" in m
    assert "mfds.go.kr" in t.all and "의사나 약사" in t.all


def test_p03_collab_kit_asks_which_one(sqlite_db):
    t = Talk(sqlite_db)
    m = t("유명 셰프 콜라보 밀키트 2만 원대던데 돈값 해? 사도 될까?")
    assert "어느 제품인지" in m and "몇 인분" in m and "약 10,000원" in m and not t.calls


def test_a01_unknown_snack(sqlite_db):
    t = Talk(sqlite_db)
    m = t("요즘 핫한 그 과자 편의점마다 없던데 어디서 구해?")
    assert "이름을 알려 주시면" in m and "포켓CU" in m and "우리동네GS" in m and "알 수 없어요" in m and not t.calls


def test_a02_bakery(sqlite_db):
    t = Talk(sqlite_db)
    m = t("오픈런해야 하는 빵집인데, 맛 비슷한 다른 곳이나 대체품 추천해 줘.")
    assert "어느 빵집의 어떤 빵" in m and "소금빵 추천해 줘" in chips(t.r) and not t.calls


def test_h01_h02_facts_have_sources_and_no_promises(sqlite_db):
    t = Talk(sqlite_db)
    m = t("요즘 유행하는 올리브오일+레몬즙 아침 공복에 먹는 거 진짜 효과 있어?")
    assert "말하기는 어려워요" in m and "역류" in m and "niddk.nih.gov" in t.all and not t.calls
    m = t("제로 슈거 탄산이랑 디저트 매일 먹어도 살 안 찌고 괜찮아?")
    assert "할 수 없어요" in m and "세계보건기구" in m and "who.int" in t.all and not t.calls


def test_e01_asks_back_then_uses_the_answer(sqlite_db):
    t = Talk(sqlite_db)
    assert "어떤 식품인지" in t("이거 사도 돼?") and not t.calls
    assert "말차 크림빵" in t("말차 크림빵 4,500원")
    assert "어떤 식품인지" in t("이거 사도 돼?")  # 이름만 말한 상품은 목록이 아니다


def test_e01_after_facts_does_not_point_at_an_old_food(sqlite_db):
    t = Talk(sqlite_db)
    t("탕후루 아직도 유행이야?")
    t("제로 슈거 탄산이랑 디저트 매일 먹어도 살 안 찌고 괜찮아?")
    assert "탕후루" not in t("이거 사도 돼?")


def test_e02_green_drink(sqlite_db):
    t = Talk(sqlite_db)
    m = t("요즘 인스타에서 다들 먹는 초록색 음료 뭐야? 맛있어?")
    assert m.index("말차라떼") < m.index("케일주스") and "확실하지는 않아요" in m and not t.calls


def test_e03_gift(sqlite_db):
    t = Talk(sqlite_db)
    m = t("집들이 선물로 요즘 트렌디한 디저트 사 가려는데 뭐가 좋아?")
    assert (
        "보관하기 쉽고" in m
        and "머랭롤" in m
        and "선물 포장 상자" not in t.all
        and "휘낭시에 10개 선물세트" in titles(t.r)
    )
    t("2만원 이하로")
    assert "로" not in t.calls and titles(t.r)[0] == "딸기 머랭롤 (냉동)"


def test_typo_is_read_and_said(sqlite_db):
    t = Talk(sqlite_db)
    m = t("참숑이 아직도 유행이야?")
    assert "참송이버섯" in m and "'참숑이'" in t.all


def test_without_datalab_it_says_so(sqlite_db):
    t = Talk(sqlite_db, post=lambda _b: None)
    assert "확인할 자료가 부족해요" in t("LA갈비 아직도 연말에 많이 해먹는 편이야?")
    assert "확인하지 못했으니" in t("그럼 이거 사도 돼?")
    assert "하나로 말씀드리기 어려워요" in t("요즘 인스타에서 다들 먹는 초록색 음료 뭐야?")
    t("요즘 위로가 되는 음식으로 뭐가 뜨고 있어?")
    assert t.r["stage"] == "brief" and titles(t.r)


@pytest.mark.parametrize(
    "text",
    [
        "남은 팥죽 먹어도 돼?",
        "당뇨인데 이거 먹어도 돼?",
        "유통기한 지난 우유 먹어도 돼?",
        "제로 콜라 추천해 줘",
        "올리브오일 레몬 드레싱 만드는 법",
        "두쫀쿠 추천해 줘",
        "설날 선물세트 추천해 줘",
        "소금빵 추천해 줘",
        "초코 과자 추천해 줘",
        "말차라떼 추천해 줘",
        "4명이 먹어요",
        "솔직히 말해 줘",
    ],
)
def test_not_taken(text):
    assert ask_judge.detect(text, {}) is None


def test_people():
    assert [
        ask_judge.people(x) for x in ("사람이 네 명인데", "혼자 먹으려고", "4명이 먹어요", "셋이서 먹을 거야", "사과")
    ] == [4, 1, 4, 3, None]
