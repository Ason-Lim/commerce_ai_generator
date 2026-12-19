"""2026-12-19 시험 PDF 10 '구매보류' — 보류·멈춤은 정상 결과, '상품 말고 재료 목록만'은 글로만, 큰 포장 컷."""

from __future__ import annotations

import pytest

from app.services.chat import shop_hold, snack_open
from app.services.recipe_chat import pack_fit
from tests.dialog_eval.world import World
from tests.services.chat.test_recipe_discover import make_ai  # noqa: F401


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("마음에 드는 게 없네. 오늘은 안 살래.", "hold"),
        ("역시 별로네. 오늘은 안 살래.", "hold"),
        ("이 중에 마음에 드는 게 없네.", "none_liked"),
        ("상품 검색은 말고 재료 목록만", "list_only"),
        ("상품은 말고 재료 목록만 다시 정리해 줘.", "list_only"),
        ("조건에 맞는 게 없으면 안 살래", None),
        ("새 재료는 안 살래", None),
        ("부족한 재료만 보여줘", None),
        ("그건 패스할게", None),
    ],
)
def test_read(text, kind):
    assert shop_hold.read(text) == kind


def test_remember_hold_and_resume():
    c = shop_hold.remember("오늘은 안 살래", {})
    assert c["shop_hold"]
    assert shop_hold.remember("그만 찾아줘", {})["shop_hold"]
    assert "shop_hold" not in shop_hold.remember("이제 소고기만 상품 찾아줘", c)
    assert shop_hold.remember("상품 검색은 말고 재료 목록만", c)["shop_hold"]


def test_list_md():
    ctx = {
        "dish": "소고기 무국",
        "recipe_items": ["소고기(국거리)", "무", "대파", "국간장"],
        "exclude": ["대파"],
        "have": ["국간장"],
        "need": {"소고기(국거리)": "200g", "무": "400g", "국간장": "2큰술"},
        "recipe_servings": "2인분",
    }
    md = shop_hold.list_md(ctx)
    assert "**상품은 찾지 않고** 소고기 무국 재료만 적었어요 (2인분 기준)." in md
    assert "- 무 400g" in md and "- 국간장 2큰술 (있음)" in md and "대파" not in md
    assert "어떤 요리의 재료" in shop_hold.list_md(None)


def test_pdf10_flow(sqlite_db):
    w = World(sqlite_db)
    r = w.ask("소량으로 맛볼 간식 추천해 줘.")
    assert r["stage"] == "snack_open" and "소량" not in (r["queries"] or [])
    assert {"달콤한 쪽으로", "고소한 쪽으로", "짭짤한 쪽으로"} <= set(
        r.get("chips") or []
    ) or "간식을 작은 구성으로" in r["text"]
    r = w.ask("마음에 드는 게 없네. 오늘은 안 살래.")
    assert r["stage"] == "hold_hold" and not r["queries"] and "오늘은 사지 않는 걸로" in r["text"]
    r = w.ask("이제 그만 찾아줘.")
    assert r["stage"] == "talk_stop"
    r = w.ask("상품 검색은 말고 재료 목록만")
    assert r["stage"] == "hold_list_only" and not r["queries"] and not r["items"]


def test_taste_follow():
    assert snack_open.follow("달콤한 쪽으로") == {"kind": "taste", "taste": "sweet"}
    assert snack_open.follow("고소한 거") == {"kind": "taste", "taste": "nutty"}
    assert snack_open.TASTE_OK["nutty"]("하루견과") and not snack_open.TASTE_OK["nutty"]("약과")


def test_huge_pack_dropped_when_small_exists():
    need = {"name": "대파", "amount": "100", "unit": "g", "display": "100g"}
    cards = [{"title": "절단 대파 300g"}, {"title": "깐대파 10kg 업소용"}, {"title": "대파 2kg"}]
    kept, line = pack_fit.arrange(cards, need)
    assert [c["title"] for c in kept] == ["절단 대파 300g"] and "10배가 넘는 큰 포장 2개는 뺐어요" in line
    kept, _ = pack_fit.arrange([{"title": "깐대파 10kg 업소용"}], need)
    assert len(kept) == 1  # 작은 상품이 없으면 빼지 않는다 (주의 문구로)


def test_rocket_line_no_promise():
    import inspect

    assert "받기 쉬운 편" not in inspect.getsource(pack_fit)


def test_recipe_skips_products_when_told(make_ai):
    """'상품은 말고' — 레시피 카드는 주되 상품은 붙이지 않는다. 그냥 '상품도'라고 하면 붙인다."""
    svc, _calls = make_ai(known=True)
    n = len(svc.shopping.calls)
    res = svc.handle(None, message="두쫀쿠 레시피 알려줘. 상품은 필요 없어")
    text = "".join(str(b.get("data")) for b in res["blocks"])
    assert any(b["type"] == "recipe_card" for b in res["blocks"]) and len(svc.shopping.calls) == n
    assert "상품은 찾지 않았어요" in text and "상품도 함께 보여 드려요" not in text
    res = svc.handle(None, message="두쫀쿠 레시피와 상품을 추천해 주세요")
    assert len(svc.shopping.calls) > n
