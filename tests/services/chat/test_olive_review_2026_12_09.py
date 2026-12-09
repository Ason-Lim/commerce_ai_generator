"""2026-12-09 GPT 검토(올리브유 → 엑스트라 버진): 등급 섞임 안내 · 표기 변형 · 찾지 못함 범위 한정 · 비교 단위 100ml · 직구 환율."""

from __future__ import annotations

from app.services.chat import product_compare
from app.services.chat.service import ChatService
from app.services.commerce.search import grade_filter, olive_grade, olive_grades
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp


def _md(res):
    return "\n".join(b["data"].get("md", "") for b in res["blocks"] if b["type"] in ("text", "notice"))


def test_grade_spellings_are_one_grade():
    cards = [{"title": t} for t in ("Olio Extravergine di Oliva 250ml", "Aceite de Oliva Virgen Extra 500ml",
                                    "엑스트라 버진 올리브유", "Extra Virgin Olive Oil", "린돌리바 이바라 포머스 올리브 오일")]
    kept, info = grade_filter("엑스트라버진 올리브유", cards)
    assert len(kept) == 4 and info["dropped"] == 1            # 포머스는 다른 등급


def test_olive_grade_lines():
    assert olive_grade("Basso 도나파올라 포마스 올리브오일, 1L")[0] == "포마스"
    assert olive_grade("만토바 퓨어 올리브오일, 500ml")[0] == "퓨어"
    assert olive_grade("해표 압착 올리브유")[0] == "표기 없음"
    cards = [{"title": "해표 압착 올리브유", "why": []}, {"title": "Basso 포마스 올리브오일 1L", "why": []}]
    note = olive_grades("올리브유", cards)
    assert "등급이 섞여 있어요" in note and "포마스 1" in note and "표기 없음 1" in note
    assert "포마스" in cards[1]["why"][0]["text"]
    assert olive_grades("엑스트라버진 올리브유", [{"title": "x", "why": []}]) is None     # 등급을 말했으면 그대로
    assert olive_grades("올리브 절임", [{"title": "x", "why": []}]) is None


def test_first_olive_list_tells_grade_mix(sqlite_db):
    shop = ByQuery({"올리브유": [_cp("해표 압착 올리브유", 6900, 1), _cp("Basso 도나파올라 포마스 올리브오일, 1L, 1개", 11990, 2),
                                _cp("만토바 퓨어 올리브오일, 1개, 500ml", 13800, 3)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="올리브유")
    assert "올리브유 후보에 등급이 섞여 있어요" in _md(res)
    whys = str([b["data"]["items"] for b in res["blocks"] if b["type"] == "product_list"])
    assert "상품명 등급 표기 **포마스**" in whys and "상품명 등급 표기 **퓨어**" in whys


def test_grade_check_only_wording_is_scoped(sqlite_db, monkeypatch):
    monkeypatch.setenv("DIRECT_IN_CHAT", "1")
    monkeypatch.setenv("SHOPIFY_CATALOG", "1")
    shop = ByQuery({"올리브유": [_cp("해표 압착 올리브유", 6900, 1)], "엑스트라버진 올리브유": [_cp("해표 압착 올리브유", 10800, 1)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    first = svc.handle(None, message="올리브유")
    res = svc.handle(first["session_id"], message="엑스트라 버진")
    md = _md(res)
    assert "이번에 받은 쿠팡 검색 결과에서는" in md and "찾지 못했어요" not in md
    assert "해외 직구** 칸은 'extra virgin olive oil'로 찾은" in md
    kinds = [b["type"] for b in res["blocks"]]
    assert "search_links" in kinds and kinds.index("direct_buy") < kinds.index("search_links")   # 검색 링크보다 먼저


def test_compare_cta_uses_100ml_for_liquids():
    oil = [{"title": "Basso 포마스 올리브오일, 1L, 1개"}, {"title": "만토바 퓨어 올리브오일, 1개, 500ml"}, {"title": "해표 압착 올리브유"}]
    assert "100ml당 가격" in product_compare.cta("올리브유", 3, None, cards=oil)["data"]["sub"]
    rice = [{"title": "쌀 10kg"}, {"title": "쌀 4kg"}]
    assert "100g당 가격" in product_compare.cta("쌀", 2, None, cards=rice)["data"]["sub"]


def test_direct_fx_lists_other_currencies():
    from app.services.direct_buy.service import _public_fx

    fx = _public_fx({"rate": 1329.32, "source": "관세청 과세환율(수입)", "date": "2026-12-06", "kind": "customs", "stale": False,
                     "table": {"EUR": 1550.1, "GBP": 1790.5, "JPY": 9.1}},
                    [{"currency": "EUR"}, {"currency": "GBP"}, {"currency": "USD"}, {"currency": "KRW"}])
    assert "table" not in fx and fx["others"] == [{"currency": "EUR", "rate": 1550.1}, {"currency": "GBP", "rate": 1790.5}]
