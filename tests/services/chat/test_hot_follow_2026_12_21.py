"""'지금 뜨는 식품' 화면에서 물은 말이 보던 목록에 이어진다 (2026-12-21 사용자 화면: '더 알려 줄 있나요')."""

from __future__ import annotations

import pytest

from tests.services.chat.test_hot_foods import REPORT, Shop, blocks_of, item, md, svc

MANY = dict(REPORT, items=REPORT["items"] + [item(k, 3.0) for k in ("방어", "약과", "굴", "딸기", "떡국떡")])


def listed(res):
    return [i["keyword"] for b in blocks_of(res, "trend_list") for i in b["data"]["items"]]


@pytest.fixture
def chat(sqlite_db):
    shop = Shop()
    s = svc(sqlite_db, report=MANY, shop=shop)
    s.shop_calls = shop.calls
    return s


@pytest.mark.parametrize(
    "q",
    [
        "더 알려 줄 있나요",
        "더 알려 줄 수 있나요?",
        "더 알려줘",
        "더 보여 주실 수 있나요",
        "또 뭐 있어?",
        "나머지도 보여줘",
    ],
)
def test_more_continues_the_list_on_the_page(chat, q):
    res = chat.handle(None, message=q, fresh=True, seen_hot=6)
    assert res["stage"] == "shopping_hot"
    assert listed(res) == ["약과", "굴", "딸기", "떡국떡"]  # 화면에 보이던 6개 다음부터
    assert not chat.shop_calls


def test_page_list_wins_over_an_older_chat(chat):
    sid = chat.handle(None, message="사과 추천해줘")["session_id"]
    chat.shop_calls.clear()
    res = chat.handle(sid, message="더 알려 줄 있나요", seen_hot=6)
    assert listed(res)[0] == "약과" and not chat.shop_calls


def test_everything_seen_says_so(chat):
    res = chat.handle(None, message="더 알려 줄 있나요", seen_hot=10)
    assert "여기까지" in md(res) and not listed(res)


def test_nth_food_and_then_another(chat):
    res = chat.handle(None, message="두 번째 거 왜 떴어?", seen_hot=6)
    assert "**홍익상회**" in md(res) and not chat.shop_calls
    res = chat.handle(res["session_id"], message="첫 번째 거는 왜 떴어?")
    assert "**빼빼로**" in md(res) and not chat.shop_calls


def test_nth_counts_in_the_latest_list(chat):
    sid = chat.handle(None, message="더 알려줘", seen_hot=6)["session_id"]
    assert "**굴**" in md(chat.handle(sid, message="두 번째 거 왜 떴어?"))


def test_nth_food_products(chat):
    chat.handle(None, message="첫 번째 거 추천해줘", seen_hot=6)
    assert chat.shop_calls and chat.shop_calls[0][0].startswith("빼빼로")


def test_which_food_when_not_said(chat):
    for q in ("그건 왜 떴어?", "더 자세히 알려줘", "아홉 번째 거 왜 떴어?"):
        res = chat.handle(None, message=q, seen_hot=6)
        assert "어떤 식품" in md(res)
        assert blocks_of(res, "chips")[0]["data"]["items"][0].startswith("빼빼로")
    assert not chat.shop_calls


def test_category_within_the_list(chat):
    res = chat.handle(None, message="이 중에 해산물은 뭐야?", seen_hot=6)
    assert listed(res) == ["도루묵", "과메기", "방어"]
    assert "없어요" in md(chat.handle(None, message="이 중에 김장은 뭐야?", seen_hot=6))
    assert not chat.shop_calls


def test_category_after_asking_why(chat):
    sid = chat.handle(None, message="두 번째 거 왜 떴어?", seen_hot=6)["session_id"]
    assert listed(chat.handle(sid, message="이 중에 해산물은 뭐야?")) == ["도루묵", "과메기", "방어"]
    assert not chat.shop_calls


def test_named_food_and_other_requests_are_untouched(chat):
    chat.handle(None, message="사과 추천해줘", seen_hot=6)
    assert chat.shop_calls[0][0].startswith("사과")


def test_without_the_page_nothing_changes(chat):
    # 2026-12-21 저녁: 이을 이야기가 없으면 '알려'를 식품처럼 되묻지 않고 무엇을 더 알고 싶은지 묻는다 (more_ask.py)
    assert chat.handle(None, message="더 알려 줄 있나요")["stage"] == "more_ask"
    # 다음 새 대화(fresh)에는 앞서 본 목록이 이어지지 않는다
    sid = chat.handle(None, message="더 알려줘", seen_hot=6)["session_id"]
    assert chat.handle(sid, message="두 번째 거 왜 떴어?", fresh=True)["stage"] == "twhy_why"


def test_products_shown_after_the_list_take_over(chat):
    sid = chat.handle(None, message="요즘 뜨는 식품")["session_id"]
    from app.services.chat import hot_follow

    state, *_ = chat._load(sid)
    assert not hot_follow.live(state)  # 상품 카드가 함께 나온 답 — '두 번째'는 상품일 수 있다


def test_more_after_the_chat_answer_understands_the_same_words(chat):
    sid = chat.handle(None, message="요즘 뜨는 식품")["session_id"]
    assert chat.handle(sid, message="더 알려 줄 있나요")["stage"] == "shopping_hot"


def test_route_passes_the_count():
    from app.api.chat_routes import ChatIn

    assert ChatIn(message="더 알려줘", seen_hot=6).seen_hot == 6
    with pytest.raises(ValueError):
        ChatIn(message="더 알려줘", seen_hot=99)
