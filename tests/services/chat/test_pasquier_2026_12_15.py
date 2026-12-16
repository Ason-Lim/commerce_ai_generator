"""2026-12-15 사용자 PDF('파스키에 팬케이ㅡ'·'파스키에 팬케이크란') — G마켓·쿠팡에 있는 상품인데 우리 답은
팬케이크 믹스·다른 브랜드 케이크를 '파스키에 팬케이ㅡ' 후보로 보여 줬다.

원인(우리 쪽): ① 덜 친 낱자 'ㅡ'가 검색어에 그대로 ② 말끝 '란'(무엇이냐는 물음)이 검색어에 붙음
③ 파스키에가 브랜드 표에 없어 다른 브랜드로 조용히 바뀜 ④ 긴 문장은 첫 낱말 '파스키에'가 조사로 잘려 '파스키'
⑤ '팬케이크' 속 '케이크'를 '케이크 만들기'로 읽음."""

from app.services.chat import food_tips, query_norm
from app.services.chat.service import ChatService, dessert_use
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

OTHERS = [_cp("벨라 저당 핫케이크믹스 팬케이크믹스, 1개, 400g", 8900, 1),
          _cp("LES DELICES DU CHEF 미니 팬케이크 2개입 (냉동), 320g, 1개", 9900, 2)]
PASQ = _cp("브리오쉬 파스키에 팬케이크 (냉동), 280g, 1개", 12900, 3)


class Shop:
    def __init__(self, items):
        self.items, self.calls = items, []

    def __call__(self, query, priority, session_id):
        self.calls.append(query)
        return {"items": list(self.items), "recommendation_path": "canonical_provider"}


def _texts(r):
    return "\n".join(b["data"].get("md", "") for b in r["blocks"] if b["type"] in ("text", "notice"))


def _titles(r):
    return [i["title"] for b in r["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]


def test_fix_jamo():
    assert query_norm.fix_jamo("파스키에 팬케이ㅡ") == ("파스키에 팬케이크", ("팬케이ㅡ", "팬케이크"))
    assert query_norm.fix_jamo("사과 ㅋ 추천") == ("사과 추천", None)          # 떨어진 낱자 하나는 뗀다
    assert query_norm.fix_jamo("ㅋㅋ 사과 추천")[0] == "ㅋㅋ 사과 추천"            # 웃음 표시는 그대로
    assert query_norm.fix_jamo("사과 추천") == ("사과 추천", None)


def test_short_ran_is_about_but_egg_is_not():
    assert food_tips.asks_about("파스키에 팬케이크란")
    assert food_tips.asks_about("과메기란?")
    for food in ("유정란", "반숙란", "구운란", "계란"):
        assert not food_tips.asks_short_ran(food)


def test_pancake_is_not_cake_use():
    assert dessert_use("파스키에 팬케이크란") is None
    assert dessert_use("핫케이크 추천") is None


def test_typo_search_and_brand_miss(sqlite_db):
    shop = Shop(OTHERS)
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    r = svc.handle(None, message="파스키에 팬케이ㅡ")
    assert shop.calls[0] == "파스키에 팬케이크"
    t = _texts(r)
    assert "**팬케이크**로 읽었어요" in t and "**파스키에** 상품은 쿠팡 검색에서 찾지 못했어요" in t
    assert not _titles(r)                                            # 다른 브랜드 믹스를 후보로 내놓지 않음


def test_long_sentence_keeps_brand_and_item(sqlite_db):
    shop = Shop(OTHERS + [PASQ])
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    r = svc.handle(None, message="파스키에 팬케이크 추천해 줘")
    assert shop.calls[0] == "파스키에 팬케이크"
    assert _titles(r) and all("파스키에" in t for t in _titles(r))


def test_ran_question_searches_without_ran(sqlite_db):
    shop = Shop(OTHERS)
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    r = svc.handle(None, message="파스키에 팬케이크란")
    assert shop.calls and shop.calls[0] == "파스키에 팬케이크"
    assert "만들기로 이어 보기" not in _texts(r)


def test_coupang_option_one_is_total_weight():
    from app.services.chat.explain import parse_weight

    w = parse_weight("LES DELICES DU CHEF 미니 팬케이크 2개입 (냉동), 320g, 1개")
    assert w["weight"] == 320 and w["kind"] == "single"
    assert parse_weight("니신 핫케이크믹스 480g x 2개, 2개, 480g")["weight"] == 960          # 두 번 곱하지 않음
    assert parse_weight("만두 500g 10개입")["kind"] == "count_unclear"                         # 끝 옵션 꼴이 아니면 그대로


def test_finished_pancake_drops_mix():
    from app.services.commerce.search import finished_vs_mix

    cards = [{"title": "벨라 저당 핫케이크믹스 팬케이크믹스 400g"}, {"title": "LES DELICES DU CHEF 미니 팬케이크 (냉동) 320g"}]
    assert [c["title"][:3] for c in finished_vs_mix("냉동 팬케이크", "냉동 팬케이크 추천해 줘", cards)] == ["LES"]
    assert len(finished_vs_mix("팬케이크", "팬케이크 믹스 가루 추천", cards)) == 2           # 믹스를 찾으면 그대로
    assert len(finished_vs_mix("팬케이크", "팬케이크", cards[:1])) == 1                       # 완제품이 없으면 빼지 않음
