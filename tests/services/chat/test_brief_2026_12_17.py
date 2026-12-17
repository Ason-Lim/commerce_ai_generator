"""2026-12-17 대화 업그레이드 1단계 — 긴 부탁을 요청서로 읽고, 다음 말은 요청서를 고치는 말로 읽는다.

운영에서 9번 중 8번 틀린 대화(저당·고단백 간식 / 위로가 되는 음식 / 아이 간식·컬리 비교)를 그대로 이어 묻는다.
볼 것: 검색어 · 남은 조건 · 예산 넘는 상품 · 못 지킨 조건을 말했는지.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.chat import brief
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp, md, titles
from tests.services.chat.test_shop_ask_2026_12_16 import chips, svc

SHOP = {
    "단백질바": [
        _cp("닥터유 단백질바 50g 12개", 9900, 1),
        _cp("고단백 프로틴바 단백질 20g 저당 60g 5개", 8900, 2),
        _cp("단백질바 24개", 25900, 3),
    ],
    "구운란": [_cp("맥반석 구운란 30구", 12900, 1), _cp("훈제란 10구", 6900, 2)],
    "무가당 그릭요거트": [_cp("무가당 그릭요거트 450g", 7900, 1), _cp("요거트 메이커 틀", 9000, 2)],
    "양송이 크림스프": [_cp("양송이 크림스프 180g", 3500, 1), _cp("크림스프 대용량 1.5kg", 9900, 2)],
    "티라미수": [_cp("티라미수 컵 100g 4개", 15900, 1), _cp("티라미수 홀케이크", 39000, 2)],
    "감바스 밀키트": [_cp("감바스 밀키트 1인분 300g", 12900, 1)],
    "까눌레": [_cp("까눌레 8개", 18900, 1), _cp("까눌레 4개", 9900, 2)],
    "유기농 쌀과자": [_cp("유기농 쌀과자 30g 아기", 2500, 1), _cp("쌀과자 순한맛 60g", 1500, 2)],
    "유기농 사과칩": [_cp("유기농 사과칩 무첨가 20g", 3900, 1)],
    "유기농 고구마말랭이": [_cp("고구마말랭이 100% 80g", 2900, 1)],
    "약과": [_cp("궁중약과 300g", 5900, 1)],
    "견과류": [_cp("하루견과 20봉", 9900, 1)],
    "고구마말랭이": [_cp("고구마말랭이 80g", 2900, 1)],
}
NUT = "건강을 위해 당이 적고 단백질이 높은 간식을 추천해 주세요. 가격 1만 원 이하, 쿠팡 구매 가능, 리뷰 200개 이상, 칼로리도 낮았으면 좋겠어요."
MOOD = "요즘 스트레스가 많아서 위로가 되는 음식이 먹고 싶어요. 맛있고 특별한 느낌이면 좋겠어요. 너무 비싸지 않고 혼자 먹기 좋은 양이면 더 좋아요."
CHILD = (
    "아이 간식으로 줄 건데 첨가물이 적고 유기농이면 좋겠어요. 가격은 저렴했으면 하고, 아이가 잘 안 먹는 편이라 맛이 강하지 않았으면 좋겠어요. "
    "쿠팡이랑 마켓컬리 중에서 어디가 더 나은지도 비교해 주세요."
)
OLD_WORDS = {"단백질", "스트레스", "조금", "가격", "유기농 쿠팡", "첨가물 최소화", "마켓컬리", "조건", "리뷰", "배송비"}


class Talk:
    def __init__(self, db):
        self.s, self.shop = svc(db, SHOP)
        self.sid = None

    def __call__(self, say):
        n = len(self.shop.calls)
        self.r = self.s.handle(self.sid, message=say)
        self.sid, self.calls = self.r["session_id"], self.shop.calls[n:]
        assert not OLD_WORDS & set(self.calls), self.calls  # 조건·마음·부탁을 검색어로 보내지 않는다
        return md(self.r)

    @property
    def conds(self):
        return next((b["data"]["items"] for b in self.r["blocks"] if b["type"] == "conditions"), [])

    def listed(self, collapsed=False):
        return [
            i
            for b in self.r["blocks"]
            if b["type"] == "product_list" and (collapsed or not b["data"].get("title"))
            for i in b["data"]["items"]
        ]


def test_nutrition_talk(sqlite_db):
    t = Talk(sqlite_db)
    m = t(NUT)
    assert t.r["stage"] == "brief" and {"쿠팡", "1만원 이하", "리뷰 200개 이상 (확인 필요)"} <= set(t.conds)
    assert t.listed() and all(i["price"] <= 10000 for i in t.listed())
    assert "참고 후보" in m and "영양 수치는 아직 확인하지 못해요" in m and "건강에 좋" not in m
    before = titles(t.r)
    m = t("위 조건에서 단백질이 가장 높은 순으로 정렬해 주세요.")
    assert "정렬할 수 없어요" in m and not t.calls and not titles(t.r)  # 같은 목록을 내놓고 정렬한 척하지 않는다
    m = t("이 중에서 당이 5g 이하인 제품만 다시 보여주세요.")
    assert "모름" in m and not t.calls
    t("방금 당 조건만 취소해 줘.")
    assert {"1만원 이하", "당 적게", "리뷰 200개 이상 (확인 필요)"} <= set(t.conds) and not any(
        "5g" in c for c in t.conds
    )
    assert titles(t.r) == before
    t("리뷰는 내가 볼게. 나머지 조건으로 보여줘.")
    assert not any("리뷰" in c for c in t.conds) and "1만원 이하" in t.conds and "참고 후보" not in md(t.r)


def test_cut_stays_until_cancelled(sqlite_db):
    t = Talk(sqlite_db)
    t(NUT)
    t("당 5g 이하만 남겨 줘")
    t("예산은 8천원 이하로")
    assert "당 5g 이하 (확인 필요)" in t.conds and "8,000원 이하" in t.conds


def test_shipping_included_is_not_assumed(sqlite_db):
    t = Talk(sqlite_db)
    t(NUT)
    t("배송비 포함해서 1만 원이야.")
    assert "1만원 이하 (배송비 포함)" in t.conds
    assert not t.listed() and "배송비를 확인하지 못해" in str(t.listed(True))  # 배송비를 모르면 맞는다고 하지 않는다


def test_undo_one_step(sqlite_db):
    t = Talk(sqlite_db)
    t(NUT)
    first = t.conds
    t("리뷰는 상관없어")
    assert t.conds != first
    t("아까 조건으로 되돌려 줘")
    assert t.conds == first


def test_comfort_talk(sqlite_db):
    t = Talk(sqlite_db)
    m = t(MOOD)
    assert set(t.calls) == {"양송이 크림스프", "티라미수"} and "어느 쪽이 더 당기세요" in m
    assert "스트레스가 풀" not in m and "스트레스 해소" not in m
    assert [i["title"] for i in t.listed()] == [
        "양송이 크림스프 180g",
        "티라미수 컵 100g 4개",
    ]  # 대용량·홀케이크·보충제 없음
    assert "2만 원 이하로 봤어요" in m and "따뜻하고 든든한 쪽으로" in chips(t.r)
    t("조금 더 특별하고 새로운 느낌의 제품으로 바꿔볼 수 있을까요?")
    assert set(t.calls) == {"감바스 밀키트", "까눌레"} and {"혼자 먹을 양", "2만원 이하(가정)", "새로운 느낌"} <= set(
        t.conds
    )
    was = min(i["price"] for i in t.listed())
    t("가격이 조금 더 저렴한 대안도 보여주세요.")
    assert {"혼자 먹을 양", "새로운 느낌"} <= set(t.conds) and max(i["price"] for i in t.listed()) <= max(was, 12899)
    t("달콤한 쪽으로")
    assert set(t.calls) <= {"까눌레", "크림브륄레", "바스크 치즈케이크"} and "혼자 먹을 양" in t.conds


def test_child_and_kurly_talk(sqlite_db):
    t = Talk(sqlite_db)
    m = t(CHILD)
    assert all("유기농" in i["title"] for i in t.listed())
    assert "가격 자료가 없어 비교하지 못해요" in m and "더 비쌌어요" in m and "몇 살인가요" in m
    urls = [x["url"] for b in t.r["blocks"] if b["type"] == "search_links" for x in b["data"]["links"]]
    assert any(u.startswith("https://www.kurly.com/search?sword=") for u in urls) and any("naver" in u for u in urls)
    m = t("첨가물 최소화와 아이 취향을 더 우선으로 해서 다시 추천해 주세요.")
    assert "앞세워" in m and "유기농" in t.conds and "가격 낮게" not in t.conds and "비교하지 못해요" not in m
    m = t("마켓컬리 제품만으로 다시 비교해 주세요.")
    assert "비교하지 못해요" in m and not t.calls and "장점" not in m
    assert "4살" in t("4살이에요") and not t.calls


def test_clash_is_said_only_when_seen(sqlite_db):
    """유기농이 더 비싸다고 미리 가정하지 않는다."""
    s, _ = svc(
        sqlite_db, dict(SHOP, **{"유기농 쌀과자": [_cp("유기농 쌀과자 30g", 1200, 1), _cp("쌀과자 60g", 1500, 2)]})
    )
    assert "더 비쌌어요" not in md(s.handle(None, message=CHILD))


def test_new_topic_closes_the_request(sqlite_db):
    t = Talk(sqlite_db)
    t(NUT)
    t("약과 추천해 줘")
    assert t.r["stage"] == "shopping" and not t.conds
    t("리뷰는 내가 볼게")
    assert t.r["stage"] != "brief"


def test_kurly_question_after_plain_shopping(sqlite_db):
    t = Talk(sqlite_db)
    t("약과 추천해 줘")
    m = t("마켓컬리가 더 싸?")
    assert "비교하지 못해요" in m and "약과" in m and not t.calls


@pytest.mark.parametrize(
    "say,want",
    [
        (NUT, "영양간식"),
        (MOOD, "위로"),
        (CHILD, "아이간식"),
        ("간식 1만 원 이하, 쿠팡, 리뷰 200개 이상으로 찾아줘.", "간식"),
        ("오늘 너무 지쳤어요. 기분 전환할 만한 음식 없을까요?", "위로"),
        ("단백질 많고 칼로리 낮은 간식 있을까요?", "영양간식"),
        ("5살 아이 간식인데 무농약이고 저렴한 거요", "아이간식"),
    ],
)
def test_long_requests_are_read(say, want):
    assert brief.read(say)["want"] == want


@pytest.mark.parametrize(
    "say",
    [
        "사과 추천해 줘",
        "아이 간식 추천해 줘",
        "단백질 간식",
        "LA갈비 5만 원 안에서 추천해 줘",
        "스트레스",
        "간식 만드는 법 알려줘",
        "3만원 이하 한우 선물",
        "두부 요리에 쓸 재료 추천",
        "유기농 우유 추천해 줘",
    ],
)
def test_plain_requests_are_left_alone(say):
    assert brief.read(say) is None


def test_nothing_is_added_that_was_not_said():
    b = brief.read("단백질 많고 칼로리 낮은 간식 있을까요?")
    assert not any(
        [b["budget"], b["review"], b["cert"], b["add"], b["child"], b["solo"], b["mall"], b["cheap"], b["modest"]]
    )


@pytest.mark.parametrize(
    "title,want", [("단백질바 당류 3g", "충족"), ("단백질바 당류 9g", "불일치"), ("단백질바", "미확인")]
)
def test_missing_number_is_not_zero(title, want):
    assert brief.cut_state(title, {"nut": "당", "n": 5.0, "op": "이하"}) == want


def test_supplement_is_not_comfort_food():
    b = brief.read(MOOD)
    cards = [
        {"key": "a", "title": "굿바이 스트레스 테아닌 30정", "price": 9900},
        {"key": "b", "title": "크림스프 180g", "price": 3000},
    ]
    assert [c["title"] for c in brief.sift(cards, {"must": "."}, b)["fit"]] == ["크림스프 180g"]


def test_table_is_tracked_and_screen_is_unchanged():
    root = Path(__file__).resolve().parents[3]
    assert "!data/brief_picks.csv" in (root / ".gitignore").read_text(encoding="utf-8")
    assert all(r["name"] and r["query"] and r["must"] and r["note"] for r in brief._rows())
