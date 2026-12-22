"""2026-12-21 사용자 시험 '홍화씨오일이 뜨는 이유' — 대상 이름·정정·근거를 한 곳에서 (trend_facts · trend_why.retarget)."""

import pytest

from app.services.chat import cat_talk, search_gate, trend_facts, trend_lead, trend_why
from tests.dialog_eval.world import World

REPORT = {
    "generated_at": "2026-12-21T06:00:00+09:00",
    "data_until": "2026-12-20",
    "items": [
        {"keyword": "홍화씨오일", "status": "surging", "ratio_recent": 10.71, "onset": "2026-12-02"},
        {"keyword": "모링가가루", "status": "new", "ratio_recent": None, "onset": "2026-12-10"},
        {"keyword": "산양삼", "status": "rising", "ratio_recent": 1.6, "onset": None},
    ],
}
NAMES = trend_facts.names(REPORT, {})


@pytest.fixture
def w(sqlite_db):
    w = World(sqlite_db)
    w.s.trend_report = lambda: REPORT
    return w


def chips(w, say):
    r = w.s.handle(w.sid, message=say)
    w.sid = r["session_id"]
    return [c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]


@pytest.mark.parametrize(
    "say,name",
    [
        ("홍화씨 오일 뜨는 이유", "홍화씨오일"),
        ("홍화씨오일이 뜨는 이유", "홍화씨오일"),
        ("모링가 가루는 왜 화제야", "모링가가루"),
        ("홍화씨 뜨는 이유", None),  # 원료는 오일과 다른 식품
        ("산양삼 왜 인기야", None),  # 손님 화면에 내는 급상승·신규만
    ],
)
def test_match_ignores_spacing_only(say, name):
    assert trend_facts.match(say, NAMES) == name


def test_every_path_reads_the_same_item():
    a, b = (trend_lead.find_item(k, REPORT) for k in ("홍화씨 오일", "홍화씨오일"))
    assert a is b is REPORT["items"][0]
    assert trend_lead.find_item("홍화씨", REPORT) is None


@pytest.mark.parametrize("say", ["홍화씨 오일은 왜 떴어?", "홍화씨오일이 왜 떴어?", "홍화씨오일 검색량 왜 늘었어?"])
def test_why_says_growth_and_unknown_cause(w, say):
    r = w.ask(say)
    assert "10.7배" in r["text"] and "왜 늘었는지" in r["text"] and "찾지 못했어요" in r["text"] and not r["queries"], (r["stage"], r["text"])


def test_alias_is_said_out_loud(w):
    assert "'홍화씨유'와 같은 기름" in w.ask("홍화씨유 왜 인기야?")["text"]


def test_number_needs_a_date():
    f = trend_facts.read("홍화씨오일", dict(REPORT, data_until=None), {})
    assert trend_facts.growth(f) is None and "배" not in trend_facts.why_md(f)


def test_missing_report_does_not_claim_it_was_checked():
    assert "급상승" not in trend_facts.why_md(trend_facts.read("육포", None, {}))


@pytest.mark.parametrize(
    "say,prev,open_,want",
    [
        ("홍화씨오일", "홍화씨", True, "홍화씨오일"),
        ("아니, 오일 말이야", "홍화씨", True, "홍화씨 오일"),
        ("육포", "모링가", True, "육포"),  # 앞 질문이 풀리지 않았다 — 같은 질문의 대상만 바꾼 말
        ("육포", "홍화씨오일", False, None),  # 답을 들은 뒤의 새 식품 이름은 새 요청
        ("홍화씨오일 추천해줘", "홍화씨", True, None),
        ("아니 씨앗 말고 병에 든 기름만 얘기하자.", "홍화씨", True, None),
        ("응 좋아", "홍화씨", True, None),
        ("고마워", "홍화씨", True, None),
    ],
)
def test_retarget(say, prev, open_, want):
    assert trend_why.retarget(say, prev, open_, NAMES) == want


def test_bare_name_in_new_chat_still_searches(w):
    r = w.ask("홍화씨오일")
    assert r["stage"].startswith("shopping") and r["queries"]


def test_products_only_when_asked_and_quiet_is_kept(w):
    assert chips(w, "홍화씨 오일 뜨는 이유") == ["어떤 식품인지 알려줘", "홍화씨오일 제품도 볼래"]   # 2026-12-22 계기를 못 찾으면 대신 식품 이야기
    assert chips(w, "상품은 안 봐도 돼. 원인만 말해 줘") == []
    assert chips(w, "늘었다는 사실이랑 이유를 나눠서 알려줘") == []
    r = w.ask("홍화씨오일 제품도 볼래")
    assert r["queries"] and all("홍화씨오일" in q for q in r["queries"])


@pytest.mark.parametrize(
    "q,ok",
    [
        ("홍화씨오일이 이유", False),
        ("홍화씨오일이 가격", False),
        ("홍화씨오일", True),
        ("흑임자 라떼", True),
        ("떡볶이 떡", True),
    ],
)
def test_garbled_query_is_not_a_button(q, ok):
    assert search_gate.clean_query(q) is ok


@pytest.mark.parametrize(
    "say,kw", [("모링가 왜 떴어?", "모링가"), ("떡볶이 왜 인기야?", "떡볶이"), ("딸기가 왜 떴어?", "딸기")]
)
def test_why_up_name_keeps_its_last_letter(say, kw):
    assert cat_talk.read(say)["kw"] == kw
