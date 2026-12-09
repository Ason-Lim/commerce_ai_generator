"""2026-12-09 GPT 검토(봉골레 PDF) · 사용자 '봉골레 등 오일 파스타에도 대화' · '블로그·유튜브 추천이 사라졌다'.

통과 기준
- 봉골레는 알리오 올리오의 별칭이 아니다 — 요리 이름은 따로, 같은 묶음(오일 베이스 파스타)이면 준비 목록 요리만 바꾼다.
- 앞서 고객이 말한 엑스트라버진 조건은 풀어 달라고 하기 전까지 유지한다.
- 첫 줄은 실제 결과대로 — 국내 결과에 엑스트라버진이 없으면 '엑스트라버진 칸이 먼저'라고 하지 않는다.
- '고를 때 볼 점'은 한 번, 같은 해외 직구 목록은 두 번째부터 접는다(모바일).
- 블로그·유튜브 언급 브랜드는 표에 있는 이름만, 출처와 함께, 보장 아님을 밝히고 국내 결과 뒤·직구 앞에.
"""

from __future__ import annotations

from types import SimpleNamespace

from app.services.chat import olive_guide, prep_plan, product_research
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp

OILS = [_cp("해표 압착 올리브유", 6900, 1), _cp("Basso 도나파올라 포마스 올리브오일, 1L, 1개", 11990, 2),
        _cp("올리타리아 엑스트라 버진 올리브유, 1L, 1개", 15900, 5), _cp("폰타나 엑스트라버진 올리브유 500ml", 9900, 6)]


def _md(res):
    return "\n".join(b["data"].get("md", "") for b in res["blocks"] if b["type"] in ("text", "notice"))


def _svc(sqlite_db, research=None, oils=OILS):
    shop = ByQuery({"올리브유": oils, "엑스트라버진 올리브유": [o for o in oils if "버진" in str(o)] or oils})
    return ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str),
                       product_research=research), shop


def test_detect_dishes_and_kept_grade():
    d = olive_guide.detect("봉골레 파스타에 쓸 올리브유 추천")
    assert d["dishes"] == ["봉골레"] and d["query"] == "올리브유"                  # '파스타'는 봉골레에 흡수
    d = olive_guide.detect("알리오 올리오, 봉골레 둘 다 쓸 올리브유")
    assert d["dishes"] == ["알리오 올리오", "봉골레"] and "공용" in olive_guide.lead(d)
    assert olive_guide.kept_grade("엑스트라버진 올리브유", "봉골레에 쓸 올리브유")
    assert not olive_guide.kept_grade("엑스트라버진 올리브유", "등급 상관없이 올리브유")
    assert not olive_guide.kept_grade("올리브유", "봉골레에 쓸 올리브유")
    assert prep_plan.same_group("알리오 올리오", ["봉골레"]) and prep_plan.same_group("알리오 올리오", ["오일 파스타"])
    assert not prep_plan.same_group("알리오 올리오", ["샐러드"])


def test_tips_are_corrected():
    md = olive_guide.lead(olive_guide.detect("봉골레에 쓸 올리브유"))
    assert "맛·향 평가" in md and "한 병으로도 충분해요" in md and "(선택)" in md
    assert "냉압착" not in md                                           # '냉압착 = 향이 진함'으로 단정하지 않는다
    assert "봉골레: 조개의 은은한 맛" in md and "판매처 설명으로 확인" in md
    assert "냉압착" not in str(prep_plan.dishes())


def test_bongole_after_aglio_keeps_grade_and_switches_dish(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="알리오 올리오 만들고 싶어")["session_id"]
    r = svc.handle(sid, message="올리브유 추천해 줘")
    assert "**고를 때 볼 점**" in _md(r)
    svc.handle(sid, message="엑스트라 버진으로")
    r = svc.handle(sid, message="봉골레에 쓸 올리브유도 추천해 줘")
    md = _md(r)
    assert shop.calls[-1] == "엑스트라버진 올리브유"                        # 앞서 말한 조건 유지
    assert "**봉골레용 올리브유**" in md and "엑스트라버진** 조건은 그대로 유지" in md
    assert "**고를 때 볼 점**" not in md and "봉골레: 조개의 은은한 맛" in md   # 일반 팁 반복 없이 봉골레 팁만
    state, _rev, _ok = svc._load(sid)
    assert state["plan"]["dish"]["name"] == "봉골레"
    names = [i["ingredient"] for i in state["plan"]["items"]]
    assert "바지락" in names and names.count("올리브유") == 1
    assert prep_plan.item(state["plan"], "올리브유")["must"][0]["value"] == "엑스트라버진"   # 고객 제한은 그대로


def test_relax_words_release_grade():
    # 대화 흐름 시험은 '상관없이'가 예산 질문의 답으로 먼저 잡혀(기존 라우팅) 여기서는 규칙만 본다
    assert not olive_guide.kept_grade("엑스트라버진 올리브유", "봉골레에 쓸 올리브유, 등급 상관없이")
    assert not olive_guide.kept_grade("엑스트라버진 올리브유", "포마스도 괜찮아요")
    assert olive_guide.detect("봉골레에 쓸 올리브유, 등급 상관없이")["query"] == "올리브유"


def test_lead_matches_results_when_no_evoo(sqlite_db):
    svc, _shop = _svc(sqlite_db, oils=OILS[:2])
    md = _md(svc.handle(None, message="봉골레에 쓸 올리브유 추천해 주세요"))
    assert "(엑스트라버진 칸이 먼저)" not in md
    assert "이번 국내 결과에는 엑스트라버진 표기 상품이 없어요" in md


def test_followup_view_keeps_purpose_line(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="알리오 올리오 만들고 싶어")["session_id"]
    svc.handle(sid, message="올리브유 추천해 줘")
    svc.handle(sid, message="엑스트라 버진으로")
    r = svc.handle(sid, message="더 저렴한 걸로")
    assert r["stage"] == "shopping_followup"
    assert "(알리오 올리오용·엑스트라버진 조건은 그대로)" in _md(r)


def test_repeated_direct_block_is_collapsed(sqlite_db, monkeypatch):
    monkeypatch.setenv("DIRECT_IN_CHAT", "1")
    monkeypatch.setenv("SHOPIFY_CATALOG", "1")
    svc, _shop = _svc(sqlite_db)
    r1 = svc.handle(None, message="알리오 올리오에 쓸 올리브유 추천해 주세요")
    d1 = [b for b in r1["blocks"] if b["type"] == "direct_buy"]
    assert d1 and not d1[0]["data"].get("collapsed")
    r2 = svc.handle(r1["session_id"], message="봉골레에 쓸 올리브유 추천해 주세요")
    d2 = [b for b in r2["blocks"] if b["type"] == "direct_buy"]
    assert d2 and d2[0]["data"]["collapsed"] is True


# ── 블로그·유튜브 언급 브랜드 ──────────────────────────────────────────────────
def _hit(title, link, desc=""):
    return SimpleNamespace(title=title, link=link, desc=desc)


class FakeBlog:
    def __init__(self):
        self.queries = []

    def search(self, q, kind="blog", display=20, sort="sim"):
        self.queries.append(q)
        return [_hit("파스타엔 올리타리아 엑스트라버진", "https://blog.naver.com/a/1"),
                _hit("데체코 올리브유 후기", "https://blog.naver.com/b/2", "모니니도 같이 써 봄"),
                _hit("모르는브랜드 올리브유", "https://blog.naver.com/c/3")]


class FakeVideo:
    def search(self, q, max_results=10):
        return [_hit("봉골레 만들기", "https://www.youtube.com/watch?v=v1")], 1

    def descriptions(self, ids):
        return {"v1": "사용한 오일: Olitalia extra virgin"}


def test_research_counts_only_table_brands():
    product_research._cache.clear()
    run = product_research.make(FakeBlog(), FakeVideo())
    found = run("올리브유", "봉골레")
    names = [b["brand"] for b in found]
    assert names[0] == "올리타리아"                                      # 블로그 1 + 영상 1 (서로 다른 출처)
    assert "모르는브랜드" not in str(found)                              # 표에 없는 이름은 세지 않는다
    assert all(len(b["sources"]) >= product_research.MIN_MENTIONS for b in found)
    md = product_research.render_md("올리브유", "봉골레", found)
    assert "맛·품질을 확인한 것은 아니고" in md and "https://www.youtube.com/watch?v=v1" in md
    assert product_research.make(None, None) is None


def test_research_blocks_placed_before_direct(sqlite_db, monkeypatch):
    monkeypatch.setenv("DIRECT_IN_CHAT", "1")
    monkeypatch.setenv("SHOPIFY_CATALOG", "1")
    product_research._cache.clear()
    calls = []

    def research(ingredient, dish):
        calls.append((ingredient, dish))
        return product_research.make(FakeBlog(), FakeVideo())(ingredient, dish)

    svc, _shop = _svc(sqlite_db, research=research)
    r = svc.handle(None, message="봉골레에 쓸 올리브유 추천해 주세요")
    assert calls == [("올리브유", "봉골레")]
    types = [b["type"] for b in r["blocks"]]
    at = next(i for i, b in enumerate(r["blocks"]) if "블로그·유튜브에서" in (b["data"].get("md") or ""))
    assert types.index("product_list") < at < types.index("direct_buy")


def test_research_skipped_for_plain_search(sqlite_db):
    calls = []
    svc, _shop = _svc(sqlite_db, research=lambda i, d: calls.append(i) or [])
    svc.handle(None, message="참기름 추천해 줘")
    assert calls == []


# ── 손님이 말한 브랜드 (2026-12-09 사용자 '퓨도토 올리브유') ───────────────────────
def test_brand_table():
    from app.services.commerce import brands

    b = brands.find("퓨도토 올리브유")
    assert b["name"] == "퓨도토" and b["en"] == "Feudotto" and b["aliases"].count("퓨도토") == 1
    assert brands.find("Feudotto DOP 올리브오일")["name"] == "퓨도토"
    assert brands.find("올리브유 추천해 줘") is None
    assert brands.in_title(b, "2026 햇오일 퓨도토 유기농 엑스트라버진 올리브오일")


def test_brand_miss_is_not_substituted(sqlite_db, monkeypatch):
    monkeypatch.setenv("DIRECT_IN_CHAT", "1")
    monkeypatch.setenv("SHOPIFY_CATALOG", "1")
    shop = ByQuery({"퓨도토 올리브유": [_cp("해표 압착 올리브유", 6900, 1)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    r = svc.handle(None, message="퓨도토 올리브유")
    md = _md(r)
    assert "**퓨도토** 상품은 쿠팡 검색에서 찾지 못했어요" in md and "API" not in md
    assert "다른 브랜드 상품으로 바꿔 보여 드리지 않았어요" in md
    assert not [b for b in r["blocks"] if b["type"] == "product_list"]           # 해표를 후보로 내놓지 않음
    links = [x["query"] for b in r["blocks"] if b["type"] == "search_links" for x in b["data"]["links"]]
    assert any("퓨도토 올리브유" in q for q in links)                             # 쿠팡·네이버 검색 링크
    direct = [b for b in r["blocks"] if b["type"] == "direct_buy"]
    assert direct and direct[0]["data"]["brand"]["en"] == "Feudotto"
    chips = [c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "올리브유 추천해 줘" in chips


def test_brand_hit_keeps_only_that_brand(sqlite_db):
    shop = ByQuery({"퓨도토 올리브유": [_cp("해표 압착 올리브유", 6900, 1),
                                     _cp("2026 햇오일 퓨도토 유기농 엑스트라버진 올리브오일 500ml", 83800, 2)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    r = svc.handle(None, message="퓨도토 올리브유 추천해 줘")
    titles = [i["title"] for b in r["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    assert titles and all("퓨도토" in t for t in titles)


def test_brand_kept_with_kept_grade(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="엑스트라버진 올리브유")["session_id"]
    svc.handle(sid, message="알리오 올리오에 쓸 퓨도토 올리브유")
    assert "퓨도토 엑스트라버진 올리브유" in shop.calls, shop.calls
    i = shop.calls.index("퓨도토 엑스트라버진 올리브유")                    # 앞선 등급 조건 + 말한 브랜드
    assert all("퓨도토" in c for c in shop.calls[i:])                          # 다시 찾을 때도 브랜드를 빼지 않음


def test_direct_item_brand_only(monkeypatch):
    from app.services.direct_buy import catalog, service

    class Offer:
        def __init__(self, title):
            self.title, self.url, self.price, self.currency = title, f"https://x/{title}", 2000, "USD"

    seen = []

    def fake_search(q, limit=10, http=None):
        seen.append(q)
        return SimpleNamespace(ok=True, error=None, offers=[Offer("Bono Val di Mazara Extra Virgin Olive Oil 500ml")])

    monkeypatch.setattr(catalog, "search", fake_search)
    monkeypatch.setattr(service, "_card", lambda o, st, rate: {"title": o.title, "url": o.url, "price": o.price,
                                                               "currency": o.currency})
    monkeypatch.setattr(service, "_fx", lambda: None)
    key = __import__("app.services.direct_buy.items", fromlist=["match"]).match("올리브유").key
    out = service.search_item(key, brand="퓨도토")
    assert seen[0].startswith("Feudotto ") and out["products"] == [] and out["brand"] == "퓨도토"   # 다른 브랜드로 채우지 않음


def test_mcp_warning_on_brand_miss():
    from app.domain.commerce.requests import SearchRequest
    from app.services.commerce import search

    shop = ByQuery({"퓨도토 올리브유": [_cp("해표 압착 올리브유", 6900, 1)]})
    res = search.search_products(SearchRequest(text="퓨도토 올리브유"), shopping=shop)
    assert res.status == "empty" and "퓨도토 상품은 쿠팡 검색에서 찾지 못했어요" in res.warnings[0]


# ── 원산지를 검색어에 남긴다 (2026-12-09 사용자 PDF '스페인산 올리브유' · 쿠팡 파트너스 사이트에 소르반 스페인산) ──────
SPAIN = [_cp("[소르반] 스페인산 올리브오일 가열조리용 포마스 (PET) 튀김용, 1개, 1L", 13710, 1),
         _cp("스페인산 피쿠알 포마스 올리브오일 올리브유", 9480, 2), _cp("해표 압착 올리브유", 7950, 3)]


def test_spanish_origin_kept_in_query(sqlite_db):
    shop = ByQuery({"스페인 올리브유": SPAIN})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    r = svc.handle(None, message="스페인산 올리브유")
    md = _md(r)
    assert shop.calls[0] == "스페인 올리브유"
    assert "**스페인산 올리브유**를 찾았어요" in md and "흔히" not in md.split("\n")[1]   # 원산지를 물음 — 요리 쓰임 아님
    assert "'스페인'을 검색어에 넣어 찾았고" in md
    assert "상품명에 '스페인' 원산지 표기가 있는 상품은 2개예요" in md
    whys = [w["text"] for b in r["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]
            for w in i.get("why") or [] if isinstance(w, dict)]
    assert "조건에 맞는 후보가 이 상품 하나예요" not in whys
    assert any(w.startswith("이 칸(등급 표기 없음)의 후보가 이 상품 하나예요") for w in whys)
    cta = [b for b in r["blocks"] if b["type"] == "compare_cta"]
    assert cta and "등급이 다른 후보는 참고로만 나란히" in str(cta[0]["data"])


def test_origin_query_falls_back_when_empty(sqlite_db):
    shop = ByQuery({"올리브유": SPAIN[2:]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    md = _md(svc.handle(None, message="그리스산 올리브유"))
    assert shop.calls[0] == "그리스 올리브유" and shop.calls[-1] == "올리브유"
    assert "'그리스 올리브유'로는 쿠팡 검색에서 쓸 상품을 찾지 못해 '올리브유'로 다시 찾았어요" in md

