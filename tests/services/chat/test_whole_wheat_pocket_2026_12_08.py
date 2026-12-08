"""2026-12-08 GPT 검토 — '통밀 주머니빵' 대화 (PDF 8쪽).

1) '통밀 주머니빵이 머에요?' 를 문장 그대로 검색해 통밀식빵을 새로 추천 → 앞 상품을 두고 설명 (새 검색 없음)
   '그게 뭐야?'·'어떻게 먹는 거야?'·'식빵이랑 달라?' 도 같은 길
2) 상품명에 '통밀' 표기가 없는 피타브레드가 단가 최저로 1위 → 조건 표기 상품을 먼저, 표기 없는 상품은 '조건 확인 필요'
3) 빵에 '생과·생물' 냉동 규칙 → 빵·떡·만두는 냉동도 같은 후보 (냉동은 보관·해동 안내)
4) 같은 상품 페이지 판매 항목 안내가 '중량 옵션(…가격 범위…)' 으로 섞임 → 판매 항목·가격·중량을 나눠 한 번만
"""

from __future__ import annotations

import pytest

from app.services.chat import explain, food_tips
from app.services.chat.service import ChatService, _about_shown
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping


def _items(rows):
    return [{"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
            for i, (t, p) in enumerate(rows)]


POCKET = [
    ("사각 스퀘어 피타브레드 샌드위치빵 포켓빵, 1개, 600g", 17200),
    ("투파얀 피타브레드 포켓빵 건강빵 샌드위치 100% 통밀 340g", 10800),
    ("새싹발아통밀 포켓빵 비건 건강빵 피타브레드 샌드위치 포켓빵 500g", 12510),
    ("브로드카세 저당 통밀 포켓 브레드 1 (냉동)", 16910),
]


def _blocks_text(res):
    out = []
    for b in res["blocks"]:
        d = b.get("data") or {}
        if isinstance(d, dict):
            out.append(str(d.get("md", "")) + "\n" + str(d.get("more", "")))
            for it in d.get("items") or []:
                if isinstance(it, dict):
                    out += [w.get("text", "") for w in it.get("why") or [] if isinstance(w, dict)]
    return "\n".join(out)


def _lists(res):
    return [b["data"] for b in res["blocks"] if b.get("type") == "product_list"]


def test_whole_wheat_condition_comes_before_price(sqlite_db):
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=_items(POCKET)), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="통밀 포켓빵 2~3개 비교해서 추천해 줘")
    lists = _lists(res)
    first = [i["title"] for i in lists[0]["items"]]
    assert all("통밀" in t for t in first)                    # 조건 표기 상품만 추천 자리에
    every = [i for d in lists for i in d["items"]]
    square = next(i for i in every if i["title"].startswith("사각 스퀘어"))
    assert square["title"] not in first
    assert "'통밀' 표기가 없어" in " ".join(w["text"] for w in square["why"])
    # 냉동 빵은 '생과·생물' 칸으로 나누지 않는다
    text = _blocks_text(res)
    assert "생과·생물" not in text
    frozen = next(i for i in every if "냉동" in i["title"])
    assert any("보관·해동" in w["text"] for w in frozen["why"])
    assert not any((d.get("title") or "").startswith("냉동 상품") for d in lists)


def test_no_condition_match_keeps_everyone():
    cards = [dict(explain.enrich({"key": str(i), "title": t, "price": p}, {})) for i, (t, p) in
             enumerate([("피타브레드 600g", 17200), ("포켓빵 340g", 10800)])]
    picked = explain.choose(cards, ask="통밀 포켓빵")
    assert len(picked["picks"]) == 2                          # 둘 다 표기가 없으면 거르지 않는다


@pytest.mark.parametrize("text,kind", [("그게 뭐야?", "what"), ("이거 뭐예요", "what"), ("어떻게 먹는 거야?", "eat"),
                                       ("식빵이랑 달라?", "diff"), ("식빵하고 뭐가 달라요?", "diff")])
def test_shown_questions(text, kind):
    assert food_tips.shown_question(text)["kind"] == kind


@pytest.mark.parametrize("text", ["사과 추천해줘", "이거 얼마야?", "통밀식빵 추천"])
def test_not_shown_questions(text):
    assert food_tips.shown_question(text) is None


def test_about_shown_needs_previous_list():
    state = {"mode": "shopping", "seen": [{"query": "통밀주머니빵", "cards": []}]}
    assert _about_shown("통밀 주머니빵이 머에요?", state)["food"] == "통밀주머니빵"
    assert _about_shown("식빵이랑 달라?", state)["text"] == "통밀주머니빵와 식빵 차이가 뭐예요?"
    assert _about_shown("과메기가 뭐야", state) is None          # 다른 식품 이름 — 평소 식품 설명 길
    assert _about_shown("그게 뭐야?", {"mode": "recipe", "seen": state["seen"]}) is None


def test_explain_question_does_not_search_again(sqlite_db):
    shop = FakeShopping(items=_items(POCKET))
    asked = []

    def tips(text):
        asked.append(text)
        return {"food": "통밀 포켓빵", "tips": ["속을 채워 샌드위치처럼 먹는 납작한 빵이에요", "피타브레드라고도 불러요"]}

    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str), food_tips=tips)
    first = svc.handle(None, message="통밀주머니빵 추천해줘")
    calls = len(shop.calls) if hasattr(shop, "calls") else None
    res = svc.handle(first["session_id"], message="통밀 주머니빵이 머에요?")
    assert res.get("stage") == "food_info" or res.get("kind") == "food_info" or not _lists(res)
    assert not _lists(res)                                    # 상품을 새로 찾거나 다시 붙이지 않는다
    if calls is not None:
        assert len(shop.calls) == calls
    text = _blocks_text(res)
    assert "앞에서 보여 드린 상품" in text and "'통밀' 표기가 있는 상품은" in text
    assert "상품 다시 보기" in str(res["blocks"])
    assert asked and "통밀주머니빵" in asked[-1].replace(" ", "")
    # 가리키는 말만 있는 질문도
    res2 = svc.handle(first["session_id"], message="어떻게 먹는 거야?")
    assert not _lists(res2) and "먹는 법" in asked[-1]


def test_page_items_reason_is_split_and_said_once():
    card = explain.enrich({"key": "a", "title": "새싹발아통밀 포켓빵", "price": 12510,
                           "same_name_options": {"basis": "page", "count": 2, "price_min": 12510, "price_max": 24740,
                                                 "items": []}}, {})
    other = explain.enrich({"key": "b", "title": "통밀 포켓빵 500g", "price": 9000}, {})
    other2 = explain.enrich({"key": "c", "title": "통밀 포켓빵 300g", "price": 7000}, {})
    picked = explain.choose([other, other2, card], ask="통밀 포켓빵")
    c = next(o for o in picked["picks"] + picked["others"] if o["title"] == "새싹발아통밀 포켓빵")
    text = " ".join(w["text"] for w in c["why"])
    # 2026-12-08 16:35 GPT 검토: 더 짧게 — 가격 범위는 괄호, 중량 옵션이라고 부르지 않음
    assert "판매 항목 2개가 있지만 (가격 12,510~24,740원) 항목별 중량을 확인하지 못해 단가 비교에서 뺐어요" in text
    assert "중량 옵션(" not in text


# ── 16:43 GPT 검토: '가장 인기있는 통밀 주머니빵을 소개해줘' ─────────────────────────────


def test_popular_followup_says_unknown_and_introduces_one(sqlite_db):
    shop = FakeShopping(items=_items(POCKET))
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    first = svc.handle(None, message="통밀주머니빵 추천해줘")
    n_calls = len(getattr(shop, "calls", []) or [])
    res = svc.handle(first["session_id"], message="가장 인기있는 통밀 주머니빵을 소개해줘")
    text = _blocks_text(res)
    assert "판매량이나 후기 수가 없어" in text and "인기 1위라는 뜻은 아니에요" in text
    lists = _lists(res)
    assert len(lists) == 1 and len(lists[0]["items"]) == 1                 # 하나만 소개
    assert "통밀" in lists[0]["items"][0]["title"]
    assert len(getattr(shop, "calls", []) or []) == n_calls                # 새 검색 없음
    assert "상품 다시 보기" in str(res["blocks"])


def test_popular_new_search_says_not_ranked_by_popularity(sqlite_db):
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=_items(POCKET)), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="인기 많은 통밀 포켓빵 추천해줘")
    assert "인기 순으로 고르지 못했어요" in _blocks_text(res)


def test_scope_words_and_particles():
    from app.services.commerce.search import _ro, search_note

    assert _ro("통밀 포켓빵") == "으로" and _ro("사과") == "로" and _ro("귤") == "로"
    note = search_note("통밀주머니빵", "통밀 포켓빵", None)
    assert note == "'통밀주머니빵' 검색에서 맞는 후보를 확보하지 못해 '통밀 포켓빵'으로도 찾았어요"
    cards = [explain.enrich({"key": str(i), "title": t, "price": p}, {}) for i, (t, p) in
             enumerate([("통밀 포켓빵", 9000), ("100% 통밀 피타", 8000), ("피타브레드", 5000)])]
    picked = explain.choose(cards, ask="통밀 포켓빵")
    assert picked["picks"][0]["why"][0]["text"].startswith("'통밀' 표기가 있는 후보 2개 중")
