"""딸기 고르는 법 (2026-11-30) — '알뜰·발견' 카드 "딸기 처음 사 보는데 뭘 보고 골라야 해?" 답이 너무 상식적이었다.

① 품종·눈으로 볼 곳·온라인 구매·보관 네 칸으로, 출처와 함께 (AI 호출 없음).
② 아래 상품 후보와 연결: 후보의 품종 구성, 크기만 적고 중량이 없는 후보 수, 후보에 없는 품종으로 다시 찾는 칩.
"""

from __future__ import annotations

from app.services.ai import guides
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

Q = "딸기 처음 사 보는데 뭘 보고 골라야 해?"


def _item(name, price):
    return {"product_name": name, "price": price, "product_url": "https://www.coupang.com/p",
            "platform_name": "coupang", "is_coupang": True}


ITEMS = [
    _item("설향 딸기 생딸기 고당도, 1박스, 중과 350g", 25400),
    _item("설향 딸기 대과", 13330),
    _item("설향 딸기 중과", 25600),
    _item("설향보다 맛있는 초고당도 장희 딸기", 25900),
]


class RecipeNLU:
    def parse(self, text):
        return {"action_intent": "recipe"}


def md(res):
    return "\n".join(b["data"].get("md", "") for b in res["blocks"] if b["type"] in ("text", "notice"))


def chips(res):
    return [c for b in res["blocks"] if b["type"] == "chips" for c in (b["data"].get("chips") or b["data"].get("items") or [])]


def _svc(db, items, calls):
    return ChatService(db, shopping=FakeShopping(items=items), nlu_loader=lambda: RecipeNLU(),
                       recipe_chat=RecipeChat(statement_factory=str),
                       food_tips=lambda t: calls.append(t) or {"tips": ["AI 가 쓴 줄"]})


def test_strawberry_entry_sources_are_known():
    d = guides.data()
    g = d["foods"]["딸기"]
    for item in g["varieties"] + g["tips"] + g["storage"]:
        srcs = [item["src"]] if isinstance(item["src"], str) else item["src"]
        for k in srcs:
            assert d["sources"][k]["url"].startswith("https://")
    assert all("src" not in it for it in g["online"])   # 온라인 칸은 우리 확인 방법 — 출처인 척하지 않는다


def test_render_four_sections_with_storage_always():
    name, g = guides.find("딸기", Q)
    text, srcs = guides.render_md(name, g)
    for head in ("1. 먼저 품종으로 맛을 정해요", "2. 눈으로 볼 곳은 '꼭지 주변'이에요", "3. 온라인으로 산다면", "4. 보관"):
        assert head in text
    assert "11.4브릭스" in text and "딴 뒤에 더 익지 않아요" in text and "2~3일" in text
    assert any("일리노이대" in s["name"] for s in srcs)


def test_old_foods_render_unchanged():
    name, g = guides.find("귤", "귤 고르는 법")
    text, _ = guides.render_md(name, g)
    lines, _ = guides.render(name, g)
    assert text == "\n".join(f"- {x}" for x in lines) and "**" not in text


def test_link_counts_varieties_weights_and_offers_other_varieties():
    name, g = guides.find("딸기", Q)
    cards = [{"title": i["product_name"]} for i in ITEMS]
    got = guides.link(name, g, cards)
    assert "후보 4개는 상품명 기준으로 설향 3개 · 장희 1개예요" in got["md"]
    assert "설향은 위에서 본 것처럼 **새콤함이 있는 맛**이에요" in got["md"]
    assert "중량(g)·알 수가 없는 후보가 2개" in got["md"]       # '설향 딸기 대과', '설향 딸기 중과' (350g 표기는 제외)
    assert "**금실로**" in got["md"] and "**죽향으로**" in got["md"]
    assert got["chips"] == ["금실 딸기 추천해 줘", "킹스베리 딸기 추천해 줘", "죽향 딸기 추천해 줘"]


def test_link_none_for_foods_without_varieties():
    name, g = guides.find("귤", "귤 고르는 법")
    assert guides.link(name, g, [{"title": "제주 감귤 5kg"}]) is None


def test_card_question_end_to_end(sqlite_db):
    calls = []
    res = _svc(sqlite_db, ITEMS, calls).handle(None, message=Q)
    text = md(res)
    assert "고르는 법이에요" in text and "1. 먼저 품종으로 맛을 정해요" in text
    assert "고른 후보와 견줘 보면" in text and calls == []
    assert "공공기관·대학 안내" in text and "이 사이트가 상품을 견줄 때 쓰는 확인 방법" in text
    kinds = [b["type"] for b in res["blocks"]]
    link_i = next(i for i, b in enumerate(res["blocks"]) if "고른 후보와 견줘 보면" in b["data"].get("md", ""))
    assert link_i < kinds.index("product_list")                 # 연결 문장은 상품 카드 바로 앞
    assert "금실 딸기 추천해 줘" in chips(res)
    assert res["blocks"][0]["data"].get("affiliate") is True     # 제휴 고지는 여전히 맨 위


def test_no_products_no_link(sqlite_db):
    text = md(_svc(sqlite_db, [], []).handle(None, message=Q))
    assert "고르는 법이에요" in text and "고른 후보와 견줘 보면" not in text
