"""빼 달라는 것이 추천에 나오던 것 (2026-12-24 실제 서버) — '글루텐 빼고'에 약과, '통조림 말고' 복숭아에 병조림."""

from __future__ import annotations

import pytest

from app.services.chat import out_say
from app.services.commerce import asked_for, made_out, wheat_free
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_shop_ask_2026_12_16 import svc

SNACKS = ["미니 약과 1kg", "글루텐프리 쌀과자 300g", "글루텐프리 쿠키 200g", "수제 버터 쿠키 300g", "현미 쌀과자 200g",
          "통밀 크래커 500g", "군고구마 말랭이 500g", "구운 아몬드 500g"]  # fmt: skip
PEACH = ["국산 복숭아 병조림 370g", "황도 복숭아 통조림 400g", "설아 복숭아 1.5kg", "백도 복숭아 2kg", "복숭아컵 113g"]


@pytest.fixture
def ask(sqlite_db):
    def _ask(titles, *says):
        s, shop = svc(sqlite_db, {})
        shop.table = type("T", (dict,), {"get": lambda self, q, d=None: [_cp(t, 9000 + i * 100, i) for i, t in enumerate(titles, 1)]})()
        r, sid = None, None
        for say in says:
            shop.calls.clear()
            r = s.handle(sid, message=say)
            sid = r["session_id"]
        shown = [c["title"] for b in r["blocks"] if b["type"] == "product_list" for c in b["data"]["items"]]
        return shown, str(r["blocks"]), shop.calls

    return _ask


@pytest.mark.parametrize("title, bad", [
    ("미니 약과 1kg", True), ("버터 쿠키", True), ("쌀빵 5개", True), ("우리밀 국수", True), ("찰보리쌀 1kg", True), ("진간장 1L", True),
    ("글루텐프리 쿠키", False), ("Gluten Free 파스타", False), ("밀가루 없는 쿠키", False), ("밀가루 무첨가 호밀빵", True),
    ("베트남 쌀국수 500g", False), ("우삼겹 순두부 밀키트", False), ("서울우유 밀크티", False), ("파인애플 1kg", False), ("보리먹인돼지 삼겹살", False),
    ("구운 아몬드", False), ("현미칩 옥수수칩 두부과자 혼합세트", True), ("글루텐프리 동전 쌀 두부과자", False), ("군고구마 말랭이", False),
])  # fmt: skip
def test_usually_wheat(title, bad):
    assert wheat_free.bad(title) is bad


@pytest.mark.parametrize("say, word", [
    ("글루텐 빼고 간식", "글루텐"), ("밀가루 안 들어간 과자", "밀가루"), ("밀가루 들어간 건 빼줘", "밀가루"), ("글루텐 못 먹는 친구", "글루텐"),
    ("밀가루 추천해줘", None), ("밀키트 말고 국밥", None), ("글루텐 뺀 빵 만드는 법", None),
])  # fmt: skip
def test_told(say, word):
    assert wheat_free.told(say) == word


@pytest.mark.parametrize("say", [
    "글루텐 빼고 빵 대체할 간식. 만오천", "글루텐 빼고 간식 추천해줘", "밀가루 안 들어간 간식 추천해줘", "글루텐프리 과자 추천해줘",
    "글루텐 없는 쿠키 추천해줘", "밀 알레르기 있어. 밀가루 빼고 과자 추천해줘",
])  # fmt: skip
def test_wheat_goods_are_not_recommended(ask, say):
    shown, text, _calls = ask(SNACKS, say)
    assert shown and not {"미니 약과 1kg", "수제 버터 쿠키 300g", "통밀 크래커 500g"} & set(shown)
    assert "글루텐이 없다고 확인된 것은 아니에요" in text


def test_kept_for_later_turns_until_put_back(ask):
    shown, text, calls = ask(SNACKS, "글루텐 빼줘", "쿠키 추천해줘")
    assert shown == ["글루텐프리 쿠키 200g"] and calls == ["글루텐프리 쿠키"]
    shown, text, _ = ask(SNACKS, "글루텐 빼줘", "약과 추천해줘")
    assert not shown and "글루텐프리 표기가 없는 상품" in text
    shown, text, _ = ask(SNACKS, "글루텐 빼줘", "글루텐 다시 넣어 줘", "약과 추천해줘")
    assert shown == ["미니 약과 1kg"]


def test_labelled_goods_come_first(ask):
    """사이트에서 표기 없는 쌀과자가 1번, 글루텐프리 표기 상품이 2번이었다."""
    shown, text, calls = ask(["현미 쌀과자 200g", "글루텐프리 쌀과자 300g", "글루텐프리 쿠키 200g"], "글루텐 빼고 간식 추천해줘")
    assert calls == ["글루텐프리 과자"]
    assert all("글루텐프리" in t for t in shown[:2]) and shown[-1] == "현미 쌀과자 200g"
    assert "표기가 없어" in text


@pytest.mark.parametrize("say, query", [
    ("글루텐프리 과자 추천해 줘", "글루텐프리 과자"), ("무설탕 과자 추천해 줘", "무설탕 과자"), ("유기농 사과 추천해 줘", "유기농 사과"),
])  # fmt: skip
def test_condition_word_alone_is_not_searched(say, query):
    from app.services.chat.service import shopping_terms

    assert shopping_terms(say)[0] == query


def test_diet_plan_still_answers(ask):
    _shown, text, calls = ask(SNACKS, "글루텐 뺀 저포드맵 식단 짜줘")
    assert "하루를 짰어요" in text and not calls


def test_label_data_with_wheat_is_left_out(monkeypatch):
    from app.services.commerce import ingredients

    monkeypatch.setattr(ingredients, "label", lambda t: {"allergens": ["밀", "대두"], "raw": ""})
    assert wheat_free.bad("담백한 현미 과자")


@pytest.mark.parametrize("say", [
    "복숭아 추천. 통조림 말고", "통조림 말고 복숭아 추천해줘", "병조림 아닌 복숭아 찾아줘", "통조림이나 병조림 말고 복숭아 추천해줘",
])  # fmt: skip
def test_canned_peach_is_left_out(ask, say):
    shown, _text, calls = ask(PEACH, say)
    assert sorted(shown) == ["백도 복숭아 2kg", "설아 복숭아 1.5kg"] and calls == ["복숭아"]


def test_asking_for_canned_peach_still_shows_it(ask):
    shown, _text, calls = ask(PEACH, "복숭아 통조림 추천해줘")
    assert "황도 복숭아 통조림 400g" in shown and calls == ["복숭아 통조림"]


def test_minced_out_keeps_the_garlic(ask):
    shown, _t, calls = ask(["다진마늘 1kg", "깐마늘 500g", "통마늘 1kg"], "다진 마늘 말고 마늘 추천해줘")
    assert sorted(shown) == ["깐마늘 500g", "통마늘 1kg"] and calls == ["마늘"]
    shown, _t, _c = ask(["다진마늘 1kg", "깐마늘 500g", "통마늘 1kg"], "다진 마늘 말고 마늘 추천해줘", "마늘 추천해줘")
    assert "깐마늘 500g" in shown


def test_strip_and_fruit():
    assert made_out.strip("통조림이나 병조림 말고 생복숭아 추천해줘") == "생복숭아 추천해줘"
    assert made_out.strip("복숭아 통조림 추천해줘") == "복숭아 통조림 추천해줘"
    assert asked_for.fruit("생복숭아", "통조림 말고 생복숭아") == "복숭아"
    assert asked_for.fruit("복숭아", "복숭아 통조림 추천해줘") is None
    assert out_say.NOW.get() is None
