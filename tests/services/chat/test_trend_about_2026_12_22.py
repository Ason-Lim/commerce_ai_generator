"""2026-12-22 사용자 결정: '왜 떴어?'에 확인된 계기가 없으면 솔직하게 '찾지 못했어요' + '대신 어떤 식품인지, 어떻게 먹는지 알려 드릴까요?'
— 그 뒤의 '어떻게 먹어?'·'어떤 식품이야?'·'응 알려줘'를 상품 검색어나 대상 이름으로 읽지 않고 그 식품 이야기로 받는다."""

import pytest

from app.services.chat import trend_facts, trend_why
from tests.dialog_eval.world import World, observe
from tests.services.chat.test_trend_target_2026_12_21 import REPORT


@pytest.fixture
def w(sqlite_db):
    w = World(sqlite_db)
    w.s.trend_report = lambda: REPORT
    return w


def ask(w, say):
    n = len(w.shop.calls)
    r = w.s.handle(w.sid, message=say)
    w.sid = r["session_id"]
    return dict(observe(r, w.shop.calls[n:]), chips=[c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]])


def chips_of(r):
    return r["chips"]


def test_unknown_cause_is_said_honestly_and_offers_what_we_can(w):
    r = ask(w, "홍화씨오일이 왜 떴어?")
    assert "확인된 보도나 방송은 아직 찾지 못했어요" in r["text"] and trend_facts.OFFER in r["text"]
    assert trend_facts.OFFER_CHIP in chips_of(r) and not r["queries"]


@pytest.mark.parametrize(
    "say", ["어떤 식품이야?", "어떻게 먹어?", "홍화씨오일은 어떤 식품이야?", "홍화씨오일 어떻게 먹어?", "응 알려줘", "네, 알려 주세요",
            "먹는 법 알려줘", trend_facts.OFFER_CHIP],
)
def test_follow_up_talks_about_the_same_food_without_searching(w, say):
    ask(w, "홍화씨오일이 왜 떴어?")
    r = ask(w, say)
    assert r["stage"] == "food_info" and not r["queries"] and not r["items"], (r["stage"], r["text"])
    assert "**홍화씨오일**" in r["text"] and "말씀이군요" not in r["text"] and "상품 다시 보기" not in r["text"]
    assert "홍화씨오일 제품도 볼래" in chips_of(r)


def test_answer_uses_food_knowledge_and_drops_health_claims(w):
    w.s.food_tips = lambda text: {"food": "홍화씨오일", "tips": ["가열하지 않는 샐러드 드레싱에 주로 넣어 먹어요",
                                                                 "뼈 건강에 도움을 줘요", "관절에 좋다고 알려져 있어요"]}
    ask(w, "홍화씨오일이 왜 떴어?")
    r = ask(w, "어떻게 먹어?")
    assert "샐러드 드레싱" in r["text"] and "뼈" not in r["text"] and "관절" not in r["text"]


def test_no_products_after_saying_none(w):
    ask(w, "홍화씨오일이 왜 떴어? 상품은 안 봐도 돼")
    r = ask(w, "어떻게 먹어?")
    assert r["stage"] == "food_info" and "제품도 볼래" not in " ".join(chips_of(r))


@pytest.mark.parametrize("say", ["그럼 원인은 뭐야?", "보관은 어떻게 해?", "홍화씨오일 제품도 볼래", "어디에 좋아서 먹어?", "요리용이면 어떤 거 사는 게 좋아?", "요리용이면 어떤 기름 사는 게 좋아?"])
def test_other_follow_ups_keep_their_answers(say):
    assert not trend_why.about(say, "홍화씨오일") or trend_why.follow(say, "홍화씨오일")["kind"] != "about"


def test_found_source_has_no_offer():
    f = trend_facts.read("홍화씨오일", REPORT, {})
    f = dict(f, src="같은 시기에 날짜와 출처가 확인된 일이 있어요.")
    assert trend_facts.OFFER not in trend_facts.why_md(f) and trend_facts.OFFER_CHIP not in trend_facts.why_chips(f)
