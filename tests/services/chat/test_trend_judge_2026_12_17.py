"""2026-12-17 사용자 질문 T-01~03 — 유행이 지났는지 물으면 상품 목록이 아니라 지금 위치로 답한다."""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import brief, trend_judge
from app.services.trends import interest
from tests.services.chat.test_brief_2026_12_17 import NUT, Talk
from tests.services.chat.test_evoo_retry_2026_11_22 import md
from tests.services.chat.test_shop_ask_2026_12_16 import chips

T1 = '"두바이 초콜릿 아직도 유행이야? 지금 줄 서서 먹을 만해?"'
T2 = '"탕후루는 이제 완전히 끝난 거지? 요즘 애들은 대신 뭐 먹어?"'
T3 = '"요아정(요거트 아이스크림) 아직도 인기 많아? 한물간 거 아니야?"'


@pytest.fixture(autouse=True)
def _clean():
    interest._CACHE.clear()
    yield
    interest._CACHE.clear()


def datalab(pre=0.0, tail=1.0, teen=None):
    """정점이 2년 반쯤 전인 유행 · 13~18세 비교 응답을 흉내 낸다."""

    def post(body):
        start, end = (dt.date.fromisoformat(body[k]) for k in ("startDate", "endDate"))
        n = (end - start).days // 7 + 1
        days = [(start + dt.timedelta(weeks=i)).isoformat() for i in range(n)]
        out = []
        for g in body["keywordGroups"]:
            if body.get("ages"):
                v = [1.0 if g["groupName"] == "__base" else (teen or {}).get(g["groupName"], 0.1)] * n
            else:
                v = [pre] * (n - 124) + [100.0] * 4 + [tail] * 120
            out.append({"title": g["groupName"], "data": [{"period": d, "ratio": x} for d, x in zip(days, v)]})
        return {"results": out}

    return post


def ask(db, text, post):
    t = Talk(db)
    t.s.trend_interest = post
    return t, t(text)


def test_dubai_chocolate(sqlite_db):
    t, m = ask(sqlite_db, T1, datalab(tail=0.4))
    assert t.r["stage"] == "trend_judge" and not t.calls  # 상품을 검색하지 않는다
    assert "유행은 지나갔어요" in m and "**1% 미만**이에요" in m
    assert "대기 시간은 저희가 받는 자료가 없어" in m and "드셔 볼 만한 분" in m and "견과류" in m
    assert "두바이 초콜릿 추천해 줘" in chips(t.r) and not any(b["type"] == "product_list" for b in t.r["blocks"])
    assert "판매량이나 매장 수가 아니" in str(t.r["blocks"])


def test_tanghulu_and_what_next(sqlite_db):
    t, m = ask(sqlite_db, T2, datalab(pre=3.0, tail=1.5, teen={"요아정": 8.4, "두쫀쿠": 4.7, "약과": 1.0}))
    assert "유행은 지나갔어요" in m and "없어진 것은 아니" in m and "유행하기 전보다도 낮아요" in m
    assert m.index("요아정") < m.index("두쫀쿠") and "약과" not in m and "13~18세" in m
    assert "요아정 추천해 줘" in chips(t.r) and "줄 설 만한지" not in m


def test_yoajung_is_not_the_same_as_tanghulu(sqlite_db):
    _t, m = ask(sqlite_db, T3, datalab(pre=1.4, tail=5.0))
    assert "유행 전보다는 여전히 많이 찾아요" in m and "약 5%" in m and "**약 3.6배** 수준이에요" in m
    assert "대신 무엇" not in m


def test_no_data_says_unknown(sqlite_db):
    _t, m = ask(sqlite_db, T2, lambda _b: None)
    assert "확인할 자료가 부족해요" in m and "지나갔어요" not in m and "말씀드리기 어려워요" in m


@pytest.mark.parametrize(
    "text",
    [
        T1,
        T2,
        T3,
        "탕후루 한물갔어?",
        "약과 요즘도 인기야?",
        "버터떡 유행 끝났나요?",
        "크룽지 사 볼 만해?",
        "두쫀쿠 유행이야?",
    ],
)
def test_detect(text):
    assert trend_judge.detect(text)


@pytest.mark.parametrize(
    "text",
    [
        "요즘 유행하는 과일 뭐야",
        "요즘 뜨는 식품",
        "두바이 초콜릿 추천해 줘",
        "두바이 초콜릿",
        "탕후루 만드는 법 알려줘",
        "요즘 대방어 왜 유행해?",
        "설향 딸기",
        "한우 사도 될까?",
        "남은 팥죽 아직도 먹어도 돼?",
        "김장 다 끝났어",
        "BTS 아직도 인기 많아?",
        "인기순으로 보여줘",
        "탕후루 말고 다른 간식 추천해 줘",
        "아직도 인기 많아?",
        "이 중에서 제일 인기 있는 거 뭐야?",
    ],
)
def test_not_a_judgment(text):
    assert trend_judge.detect(text, lambda _n: False) is None


def test_name_outside_the_table_needs_the_rank_files():
    assert trend_judge.detect("먹태 아직도 인기 많아?", lambda n: n == "먹태")["food"]["name"] == "먹태"
    assert trend_judge.detect("먹태 아직도 인기 많아?", lambda _n: False) is None


# ── 같은 날 운영 화면에서 나온 요청서 오류 ─────────────────────────────────────


def test_more_conditions_are_added_not_searched(sqlite_db):
    t = Talk(sqlite_db)
    t("당이 적고 단백질이 높은 간식 추천해 줘")
    m = t("쿠팡에서 1만 원 이하, 리뷰 200개 이상으로")
    assert {"쿠팡", "1만원 이하", "당 적게", "단백질 높게", "리뷰 200개 이상 (확인 필요)"} <= set(t.conds)
    assert "조건을 더해" in m and t.listed() and all(i["price"] <= 10000 for i in t.listed()) and "쿠팡" not in t.calls


def test_seller_words_after_a_plain_list(sqlite_db):
    t = Talk(sqlite_db)
    t("구운란 추천해 줘")
    m = t("쿠팡에서 1만 원 이하, 리뷰 200개 이상으로")
    assert "쿠팡" not in t.calls and "리뷰 수는 저희가 받는 상품 정보에 없어요" in m + str(t.r["blocks"])
    assert "12,900" not in str(
        [i["price"] for b in t.r["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    )
    m = t("리뷰 많은 걸로")
    assert not t.calls and "목록은 그대로" in m


def test_a_full_new_request_is_not_glued_to_the_last_topic(sqlite_db):
    t = Talk(sqlite_db)
    t("요즘 스트레스가 많아서 위로가 되는 음식이 먹고 싶어")
    m = t("아이 간식으로 첨가물 적고 유기농이면서 저렴한 걸 쿠팡이랑 컬리 비교해서 알려 줘")
    assert "아이 간식" in t.conds and "쌀과자" in m and "크림스프" not in str(t.r["blocks"])
    assert "가격 자료가 없어 비교하지 못해요" in m
    m = t("사과를 쿠팡이랑 컬리 비교해 줘")
    assert "**사과**" in m and "쌀과자" not in str(t.r["blocks"])


def test_package_weight_is_not_protein():
    b = brief.read(NUT)
    assert not [w for k, w in brief.marks("바 세트 미니 310g 단백질바 미니 324g", b) if k == "단백질"]
    assert brief.marks("프로틴바 단백질 20g", b) and brief.values([{"title": "310g 단백질바"}], "단백질")[0] == []
