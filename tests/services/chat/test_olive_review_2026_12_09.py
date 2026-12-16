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
    assert "등급이 섞여 있어" in note and "포마스 1" in note and "표기 없음 1" in note
    assert "포마스" in cards[1]["why"][0]["text"]
    assert olive_grades("엑스트라버진 올리브유", [{"title": "x", "why": []}]) is None     # 등급을 말했으면 그대로
    assert olive_grades("올리브 절임", [{"title": "x", "why": []}]) is None


def test_first_olive_list_groups_by_grade(sqlite_db):
    """2026-12-09 사용자 결정: 등급이 섞이면 등급별 칸으로 나눠 칸마다 따로 견준다 (엑스트라버진 → 퓨어 → 포마스 → 표기 없음)."""
    shop = ByQuery({"올리브유": [_cp("해표 압착 올리브유", 6900, 1), _cp("Basso 도나파올라 포마스 올리브오일, 1L, 1개", 11990, 2),
                                _cp("만토바 퓨어 올리브오일, 1개, 500ml", 13800, 3),
                                _cp("린돌리바 이바라 포머스 올리브 오일", 27160, 4),
                                _cp("올리타리아 엑스트라 버진 올리브유, 1L, 1개", 15900, 5)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="올리브유")
    md = _md(res)
    assert "**등급별로 나눠** 각각 견줬어요" in md and "같은 기준으로 견줘서" not in md
    assert "4개 칸으로 나눠, 칸마다 따로 견줬어요" in md
    titles = [b["data"].get("title") or "" for b in res["blocks"] if b["type"] == "product_list"
              and "다른 후보" not in (b["data"].get("title") or "")]
    assert titles[:4] == ["엑스트라버진 표기 · 1개", "퓨어 표기 · 1개", "포마스 표기 · 2개", "등급 표기 없음 · 1개"], titles
    items = [i for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    assert items[0]["title"].startswith("올리타리아")              # 엑스트라버진 칸이 먼저
    assert sum(1 for i in items if i.get("role_label") == "표시가 최저") == 1   # 포마스 칸(2개) 안에서만 견줌 · 1L 표기 상품이라 용량 미확인 아님
    assert "상품명 등급 표기" not in str(items)                  # 칸 제목이 등급을 말하므로 카드마다 되풀이하지 않음


def test_one_grade_keeps_single_list(sqlite_db):
    shop = ByQuery({"올리브유": [_cp("해표 압착 올리브유", 6900, 1), _cp("피에트로코리첼리 올리브유", 9160, 2)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="올리브유")
    assert "등급별로 나눠" not in _md(res)
    assert not any("표기 · " in (b["data"].get("title") or "") for b in res["blocks"] if b["type"] == "product_list")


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


# ── 2026-12-09 배포 뒤 PDF (린돌리바 … 해외 직구 가격은 얼마인가요?) ─────────────────────────────

def test_request_tail_still_links_to_previous_item(sqlite_db):
    """'엑스트라 버진을 추천해 주세요'가 앞 '올리브유'와 이어지지 않고 '엑스트라버진'만으로 찾았다."""
    from app.services.chat.service import refine_followup

    state = {"mode": "shopping", "seen": [{"query": "올리브유"}]}
    for t in ("엑스트라 버진을 추천해 주세요", "엑스트라버진으로 찾아 주세요", "엑스트라 버진 보여줘"):
        assert refine_followup(t, state)["text"] == "엑스트라버진 올리브유", t


def test_retry_keeps_unlabelled_olive_oil_for_grade_box(sqlite_db):
    """다시 찾아도 등급 표기 상품이 없으면, 관련 없는 첫 결과 대신 다시 찾은 올리브유를 '등급 확인 필요' 칸으로."""
    junk = [dict(_cp("듀라셀 알카라인 AA 건전지", 9000, 50), category_name="생활용품")]
    shop = ByQuery({"엑스트라버진": junk, "엑스트라버진 올리브유 500ml": [_cp("해표 압착 올리브유", 6900, 1)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="엑스트라 버진")
    lists_ = [b["data"] for b in res["blocks"] if b["type"] == "product_list"]
    assert any((d.get("title") or "").startswith("등급 확인 필요") and "해표 압착 올리브유" in str(d) for d in lists_)
    assert "관련 상품을 찾지 못했어요" not in _md(res)


def test_grade_lines_have_no_markdown_stars():
    for t in ("포마스 올리브오일", "퓨어 올리브오일", "엑스트라버진 올리브유"):
        assert "**" not in olive_grade(t)[1]


def test_overseas_price_question_says_what_direct_box_is(sqlite_db, monkeypatch):
    monkeypatch.setenv("DIRECT_IN_CHAT", "1")
    monkeypatch.setenv("SHOPIFY_CATALOG", "1")
    name = "린돌리바 이바라 포머스 올리브 오일"
    shop = ByQuery({name: [_cp(name, 27160, 1)]})
    # 운영처럼 긴 문장의 상품어는 AI 가 뽑는다 (전체 상품 이름)
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str),
                      keyword_extractor=lambda t: {"keyword": name})
    res = svc.handle(None, message=f"{name} 해외 직구 가격은 얼마인가요?")
    md = _md(res)
    assert "관련 트렌드 글이 아직 없어요" not in md
    # 2026-12-09 GPT 검토(두 번째): 다른 브랜드 해외 목록으로 조용히 바꾸지 않는다 — 확인 못 했다고 먼저, 직구 칸은 칩으로
    assert f"요청하신 **{name}**의 해외 판매 가격은 확인하지 못했어요" in md, md
    assert "27,160원은 쿠팡 **국내** 판매가이며 해외 직구 가격이 아니에요" in md
    at = 1 if (res["blocks"][0].get("data") or {}).get("affiliate") else 0
    assert "해외 판매 가격은 확인하지 못했어요" in (res["blocks"][at]["data"].get("md") or "")     # 답이 맨 앞
    assert "direct_buy" not in [b["type"] for b in res["blocks"]]
    chips = [i for b in res["blocks"] if b["type"] == "chips" for i in b["data"]["items"]]
    assert "해외직구" in chips
    items = [i for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    assert items[0].get("role_label") in (None, "확인된 판매가") or "확인된 판매가" in str(items[0])
    nxt = svc.handle(res["session_id"], message="해외직구")
    nmd = _md(nxt)
    assert "**올리브유** 품목으로 찾은 상품이에요" in nmd and "그 상품은 아니에요" in nmd, nmd


def test_grade_followup_phrasings_all_link():
    from app.services.chat.service import refine_followup

    state = {"mode": "shopping", "seen": [{"query": "올리브유"}]}
    for t in ("엑스트라 버진", "엑스트라 버진을 추천해 주세요", "그중 엑스트라 버진만", "올리브유는 엑스트라 버진으로"):
        got = refine_followup(t, state)
        assert got and got["text"] == "엑스트라버진 올리브유", t
