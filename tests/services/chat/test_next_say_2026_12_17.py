"""이어 묻기 3차 — 사용자 통합 설계 문서의 연속 대화 U02~U16·세트 1~6 (2026-12-17). 앞 말에 딸린 말을 상품으로 검색하지 않는다."""

from __future__ import annotations

import csv
import datetime as dt

import pytest

from app.services.chat import next_say
from app.services.commerce import nutrition
from app.services.trends import interest
from tests.services.chat.test_ask_judge_2026_12_17 import SHOP, datalab
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp, md, titles
from tests.services.chat.test_shop_ask_2026_12_16 import chips, svc

MORE = {
    "단백질바": [_cp("곰곰 단백질바", 9900, 101), _cp("심플잇 단백질바 저당 4p", 5900, 102)],
    "구운란": [_cp("훈제란 10구", 6900, 103)],
    "무가당 그릭요거트": [_cp("무가당 그릭요거트 450g", 7900, 104)],
    "무염 견과류": [_cp("무염 아몬드 500g", 9900, 105)],
    "갈비탕 1인분": [_cp("갈비탕 600g 1인분", 8900, 106)],
    "똠얌 밀키트": [_cp("똠얌 밀키트 400g", 11900, 107)],
    "마라탕 밀키트": [_cp("마라탕 밀키트 500g", 9900, 108)],
    "감바스 밀키트": [_cp("감바스 밀키트 300g", 12900, 109)],
    "초코 웨하스": [_cp("초코 웨하스 50g", 1200, 110), _cp("초코 웨하스 200g", 3900, 111)],
    "크런치 초코바": [_cp("크런치 초코바 30g", 1500, 112)],
}


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    interest._CACHE.clear()
    monkeypatch.setattr(interest, "today_kst", lambda: dt.date(2026, 12, 17))
    path = tmp_path / "snacks.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "code",
                "name",
                "maker",
                "kind",
                "base",
                "size",
                "kcal",
                "protein",
                "fat",
                "carb",
                "sugar",
                "sodium",
                "date",
            ]
        )
        w.writerow(
            ["P1", "곰곰 단백질바", "에스앤푸드", "견과류 가공품", "100g", "", 520, 28, 30, 36, 20, 100, "2025-11-24"]
        )
        w.writerow(
            [
                "P2",
                "심플잇 단백질바 저당",
                "에스앤푸드",
                "견과류 가공품",
                "100g",
                "",
                440,
                20,
                27,
                45,
                4,
                100,
                "2026-02-15",
            ]
        )
    monkeypatch.setattr(nutrition, "PATH", path)
    yield
    interest._CACHE.clear()


class Talk:
    def __init__(self, db):
        self.s, self.shop = svc(db, {**SHOP, **MORE})
        self.s.trend_interest = datalab
        self.s.trend_report = lambda: {"items": [], "data_until": "2026-12-16"}
        self.sid = None

    def __call__(self, say):
        n = len(self.shop.calls)
        self.r = self.s.handle(self.sid, message=say)
        self.sid = self.r["session_id"]
        self.calls = self.shop.calls[n:]
        self.all = str(self.r["blocks"])
        return md(self.r)

    @property
    def conds(self):
        return next((b["data"]["items"] for b in self.r["blocks"] if b["type"] == "conditions"), [])


def test_u02_nutrition_basis(sqlite_db):
    t = Talk(sqlite_db)
    m = t("단백질 높은 간식 추천해 줘")
    assert t.r["stage"] == "brief" and "단백질" not in t.calls
    assert "4개 중 2개는 식약처 자료" in m and "100g당 단백질 28g (식약처 자료, 2025-11)" in t.all
    m = t("100g 기준으로 높은 순으로 보여 줘")
    assert not t.calls and m.index("곰곰 단백질바") < m.index("심플잇") and "모름 2개" in m
    m = t("당 5g 이하만")
    assert not t.calls and "1개" in m and "조건을 벗어나는 상품" in m and m.index("심플잇") < m.index("곰곰 단백질바")
    m = t("그건 한 번 먹는 양 기준이야")
    assert not t.calls and "당 5g 이하(한 번 먹는 양)" in m and "가려내지 못해요" in m


def test_low_sugar_request_puts_known_sweet_one_last(sqlite_db):
    t = Talk(sqlite_db)
    t("당 적고 단백질 높은 간식 추천해 줘")
    bars = [x for x in titles(t.r) if "단백질바" in x]
    assert bars == ["심플잇 단백질바 저당 4p", "곰곰 단백질바"] and "당류가 낮은 편은 아니에요" in t.all


def test_u03_soup_stays_when_special(sqlite_db):
    t = Talk(sqlite_db)
    t("위로되는 음식 추천해 줘. 혼자 먹을 거야")
    t("따뜻한 국물 쪽으로")
    assert "국물" in t.conds and "갈비탕 600g 1인분" in titles(t.r) and "양송이 크림스프 180g" not in titles(t.r)
    t("더 특별하게 바꿔 줘")
    assert (
        {"국물", "혼자 먹을 양"} <= set(t.conds)
        and "감바스 밀키트" not in t.calls
        and "똠얌 밀키트 400g" in titles(t.r)
    )


def test_u04_texture_then_one(sqlite_db):
    t = Talk(sqlite_db)
    t("두바이 초콜릿 아직도 유행이야? 지금 줄 서서 먹을 만해?")
    m = t("줄 서긴 싫고, 바삭한 식감 비슷한 편의점 신상 디저트 있어?")
    assert "서긴" not in t.calls and "확인하지 못해요" in m and "초코 웨하스 50g" in titles(t.r)
    m = t("그중에 3천 원 이하로 제일 가성비 좋은 거 하나만 골라줘.")
    assert not t.calls and titles(t.r) == ["초코 웨하스 50g"] and "100g당 **2,400원**" in m


def test_u05_ordinal_is_fixed_after_sorting(sqlite_db):
    t = Talk(sqlite_db)
    t("단백질 높은 간식 1만 원 이하로 추천해 줘")
    second = titles(t.r)[1]
    assert second in t("두 번째 거 포장 어때?") and not t.calls and "모르겠어요" in md(t.r)
    t("싼 순으로")
    m = t("아까 두 번째 걸 말한 거야")
    assert second in m and "포장" in m and not t.calls


def test_u06_typo_and_not_that(sqlite_db):
    t = Talk(sqlite_db)
    m = t("참숑이버섯 추천해 줘")
    assert t.calls[0] == "참송이버섯" and "으로 읽었어요" in m
    m = t("아니 참송이 말고 다른 거야")
    assert not t.calls and "잘못 읽었군요" in m and "**참송이**는 빼고" in m


def test_u07_sold_out_to_homemade(sqlite_db):
    t = Talk(sqlite_db)
    m = t("요즘 핫한 그 말차 크림빵 편의점마다 없던데 어디서 구해?")
    assert not t.calls and "**말차 크림빵**" in m and "재고는 제가 볼 수 없어서" in m
    m = t("앱 봐도 다 품절이네. 그냥 집에서 비슷하게 만들어 먹을 수 있어?")
    assert not t.calls and "모닝빵" in m and "똑같은 맛은 아니에요" in m
    m = t("말차 파우더는 마트에서 파는 녹차 라떼 가루 써도 돼?")
    assert not t.calls and "설탕을 먼저 빼고" in m and "정확한 비율은 말씀드리지 못해요" in m
    m = t("새 재료는 안 살래")
    assert not t.calls and "새로 사지 않는 것" in m and "식빵" in m


def test_u10_sweetener(sqlite_db):
    t = Talk(sqlite_db)
    t("SNS에서 난리 난 저당 아이스크림, 다이어트 중인데 이거 사도 돼?")
    m = t("말티톨이 들어있던데, 하루에 한 통 다 먹어도 괜찮은 거야?")
    assert not t.calls and "권하기 어려워요" in m and "mfds.go.kr" in t.all
    m = t("그럼 배 안 아프고 혈당 덜 오르는 다른 저당 디저트 브랜드 추천해 줘.")
    assert "보장할 수 있는 제품은 없어요" in m and t.calls == ["무가당 그릭요거트", "무염 견과류"]


def test_u11_stomach(sqlite_db):
    t = Talk(sqlite_db)
    t("요즘 유행하는 올리브오일+레몬즙 아침 공복에 먹는 거 진짜 효과 있어?")
    assert "공복에 드시는 것은 권하지 않아요" in t("내가 평소 위염기가 좀 있는데 공복에 먹어도 괜찮을까?")
    m = t("그럼 위 부담 덜하게 챙겨 먹으려면 언제, 어떻게 먹는 게 좋아?")
    assert "빈속 말고" in m and "보장하는 방법은 아니에요" in m and not t.calls
    assert "이유는 찾지 못했어요" in t("그래도 매일 먹을까")


def test_stomach_question_alone_still_goes_to_the_health_notice(sqlite_db):
    t = Talk(sqlite_db)
    t("위염기가 좀 있는데 공복에 먹어도 괜찮을까?")
    assert t.r["stage"] == "domain_health"


def test_emergency_is_never_taken_over(sqlite_db):
    t = Talk(sqlite_db)
    t("올리브오일+레몬즙 공복에 먹으면 진짜 효과 있어?")
    t("위염이 있는데 먹고 피를 토했어")
    assert t.r["stage"] != next_say.STAGE


def test_other_food_does_not_join_the_old_talk(sqlite_db):
    t = Talk(sqlite_db)
    t("올리브오일+레몬즙 공복에 먹으면 진짜 효과 있어?")
    m = t("제로 슈거 탄산이랑 디저트 매일 먹어도 살 안 찌고 괜찮아?")
    assert "살이 안 찐다고는" in m


def test_u12_gift_conditions(sqlite_db):
    t = Talk(sqlite_db)
    t("집들이 선물로 요즘 트렌디한 디저트 사 가려는데 뭐가 좋아?")
    m = t("두 번째로 말해준 거 패키지도 예뻐? 호불호 안 갈릴까?")
    assert "휘낭시에 10개 선물세트" in m and "모르겠어요" in m and not t.calls
    t("예산은 3만 원대고, 차로 1시간 가야 해서 녹지 않는 걸로 찾고 있어.")
    assert t.conds == ["3만원대", "녹지 않는 것", "이동 1시간"] and titles(t.r) == ["슈톨렌 490g"]
    assert "머랭롤" not in t.calls and "차로" not in t.calls
    m = t("두 번째로 말해준 거 패키지도 예뻐?")
    assert "**휘낭시에** 말씀이시죠" in m and not t.calls


def test_u14_switch_topic(sqlite_db):
    t = Talk(sqlite_db)
    t("다 구운 파전이 축축해")
    m = t("무국 얘기로 바꿀게")
    assert "**무국** 이야기로" in m and "무국 레시피 알려 줘" in chips(t.r) and not t.calls


def test_u16_keep_conditions(sqlite_db):
    t = Talk(sqlite_db)
    t("단백질 높은 간식 1천 원 이하로 추천해 줘")
    m = t("조건 바꾸지 말고 보여줘")
    assert "조건은 그대로 두었어요" in m and "추천은 아니에요" in m and "1,000원 이하" in t.conds
    assert "조건에 맞지 않아요 — 참고용" in t.all


def test_set6_typos(sqlite_db):
    t = Talk(sqlite_db)
    t("스투레스 받아서 위로되는 음시으로 요즘 뭐가 뜨고 있어?")
    assert t.r["stage"] == "brief" and "스투레스" not in t.calls
    t("그중에서 아직도 유행인 것만 알려줘.")
    assert not t.calls
    assert "혼자 드시기" in t("이거 사도 돼? 혼자 먹으려고.")


@pytest.mark.parametrize(
    ("say", "query"),
    [("아니 사과 말고 참송이버섯 추천해 줘", "참송이버섯"), ("참송이버섯 추천해 줘", "참송이버섯")],
)
def test_plain_requests_still_search(sqlite_db, say, query):
    t = Talk(sqlite_db)
    t(say)
    assert t.calls[0] == query


@pytest.mark.parametrize(
    "say", ["그중에 하나만 골라 줘", "그럼 뭐가 좋아?", "차로 한 시간 걸려", "두 번째 거 포장 어때?"]
)
def test_pointing_words_are_never_shown_as_products(sqlite_db, say):
    t = Talk(sqlite_db)
    t(say)
    assert not titles(t.r)
