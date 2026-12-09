"""2026-12-08 GPT 검토(김장) + 사용자 결정(전통음식 레시피 조사).

대화: '김장용 절임배추20kg, 뭘 보고 고르고 얼마나 사야 해?' → '김장하려면 절임배추를 사고 어떤 재료를 사야해? 전라도식 김장을 하려고 해'
→ '김치 속재료도 추천해 줘'.
- 20kg·전라도식·직접 담그기를 이어 간다 (4~5kg 기준으로 답하지 않음), 절임배추는 다시 찾지 않는다.
- 레시피는 후보 조사: 블로그·유튜브가 먼저, 공공데이터 레시피는 AI 검토를 통과한 참고만. 배합표 숫자는 출처 글에 있는 것만.
- 속재료 = 낱개 재료(지역 재료 포함), 완성 양념은 칩으로 따로. 재료 하나가 0건이어도 목록이 끊기지 않는다.
"""
from __future__ import annotations

from app.services.chat.service import ChatService, item_to_card
from app.services.recipe_chat import recipe_research as rr
from app.services.recipe_chat.discover import Hit
from app.services.recipe_chat.service import RecipeChat


class MapShopping:
    def __init__(self, empty=("새우젓",)):
        self.calls, self.empty = [], set(empty)

    def __call__(self, query, priority, session_id):
        self.calls.append(query)
        if query in self.empty:
            return {"items": []}
        base = query.split()[0]
        return {"items": [{"product_name": f"국산 {base} {n}", "price": 10000 + i * 1000, "is_coupang": True,
                           "product_url": f"https://www.coupang.com/vp/products/{abs(hash(query)) % 999}{i}"}
                          for i, n in enumerate(("1kg", "2kg", "500g"))]}


VIDEO_DESC = ("전라도식 김장김치 절임배추 20kg 기준\n[재료] 고춧가루 1kg, 멸치액젓 4컵, 새우젓 1컵, 다진마늘 2컵, "
              "다진생강 1/2컵, 찹쌀가루 1컵, 무 2개, 쪽파 1/3단, 홍갓 1/3단, 황석어젓 150g")


class FakeBlog:
    def search(self, q, **kw):
        return [Hit(title="전라도식 김장김치 담그는 법", link="https://blog.naver.com/a/1", source="남도밥상", date="2026-11-20",
                    kind="blog", desc="황석어젓과 멸치젓을 갈아 넣고 찹쌀풀을 넉넉히 쑤어 넣어요"),
                Hit(title="오늘 산책", link="https://blog.naver.com/a/2", source="x", date=None, kind="blog", desc="산책")]


class FakeVideo:
    def search(self, q, **kw):
        return [Hit(title="전라도식 김장김치 20kg", link="https://www.youtube.com/watch?v=abcdef12", source="땅끝마을",
                    date="2026-11-13", kind="video", provider="youtube")], 1

    def descriptions(self, ids):
        return {"abcdef12": VIDEO_DESC}


def writer(payload):
    return {"features": [{"text": "황석어젓·멸치젓을 갈아 넣고 찹쌀풀을 넉넉히 써요", "src": [1]},
                         {"text": "고춧가루를 3kg 넣어요", "src": [2]},            # 출처에 없는 숫자 → 버림
                         {"text": "황금 레시피예요", "src": [2]}],                   # 금지어 → 버림
            "recipes": [{"src": 2, "base": "절임배추 20kg", "items": [
                {"name": "고춧가루", "amount": "1kg"}, {"name": "멸치액젓", "amount": "4컵"}, {"name": "새우젓", "amount": "1컵"},
                {"name": "찹쌀가루", "amount": "1컵"}, {"name": "황석어젓", "amount": "150g"},
                {"name": "생새우", "amount": "300g"}]}]}                             # 출처에 없는 재료 → 버림


PUBLIC = [{"id": "nvpc-1", "source": "nongsaro_local", "source_name": "농촌진흥청 농사로 향토음식", "name": "배추김치",
           "region": "전남광주통합특별시", "summary": "광양 향토음식, 2001",
           "ingredients": [{"name": "배추김치", "amount": "5kg(4포기)"}, {"name": "미나리", "amount": "100g"},
                           {"name": "쪽파", "amount": "1/2단"}, {"name": "마른고추", "amount": "100g"},
                           {"name": "마늘", "amount": "60g"}, {"name": "멸치젓", "amount": ""}],
           "steps": [{"text": "찹쌀풀에 양념을 섞는다."}]},
          {"id": "nvpc-2", "source": "nongsaro_local", "source_name": "농사로", "name": "김치찌개", "region": "전남",
           "ingredients": [{"name": "김치", "amount": "200g"}] * 5, "steps": []}]


def reviewer(payload):
    return {"usable": True, "issues": ["첫 재료 '배추김치 5kg'은 배추의 오기로 보여요", "멸치젓 분량이 원문에 없어요"]}


def research(dish, region, amount):
    return rr.research(dish, region, blog=FakeBlog(), video=FakeVideo(), writer=writer, reviewer=reviewer,
                       rows=PUBLIC, amount=amount)


def _md(res):
    return "\n".join(str((b.get("data") or {}).get("md", "")) for b in res["blocks"] if isinstance(b.get("data"), dict))


def test_research_order_and_checks():
    got = research("배추김치", "전라도", "절임배추 20kg")
    assert [s["kind"] for s in got["sources"]] == ["blog", "video"]          # 제목에 김치·김장 없는 글은 뺌
    assert [f["text"] for f in got["features"]] == ["황석어젓·멸치젓을 갈아 넣고 찹쌀풀을 넉넉히 써요"]
    assert [i["name"] for i in got["recipes"][0]["items"]] == ["고춧가루", "멸치액젓", "새우젓", "찹쌀가루", "황석어젓"]
    assert got["public"][0]["id"] == "nvpc-1" and len(got["public"][0]["issues"]) == 2
    md = rr.render_md(got, main_kg=20)
    assert md.index("후보 [2]") < md.index("참고: 공공데이터 레시피")      # 블로그·유튜브 후보가 먼저, 공공은 참고
    assert "황금" not in md and "표준" not in md and "[1](https://blog.naver.com/a/1)" not in md
    assert "[1] [전라도식 김장김치 담그는 법](https://blog.naver.com/a/1)" in md


def test_public_recipe_needs_ai_review():
    assert rr.research("배추김치", "전라도", blog=None, video=None, reviewer=None, rows=PUBLIC)["public"] == []
    no = rr.research("배추김치", "전라도", reviewer=lambda p: {"usable": False}, rows=PUBLIC)
    assert no["public"] == []


def test_scaling_is_shown_as_calculation():
    got = {"dish": "배추김치", "region": "전라도", "sources": [{"n": 1, "kind": "video", "title": "t", "link": "https://y/1",
                                                                "source": "s", "date": None}],
           "features": [], "recipes": [{"src": 1, "base": "절임배추 10kg",
                                         "items": [{"name": "고춧가루", "amount": "500g"}] * 5}], "public": []}
    assert "(계산) 이 후보는 10kg 기준이라 20kg이면 분량을 약 2.0배로" in rr.render_md(got, main_kg=20)


def test_kimjang_conversation_keeps_20kg_and_region(sqlite_db):
    shop = MapShopping()
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str), recipe_research=research)
    sid = svc.handle(None, message="김장용 절임배추20kg, 뭘 보고 고르고 얼마나 사야 해?")["session_id"]
    n = len(shop.calls)
    res = svc.handle(sid, message="김장하려면 절임배추를 사고 어떤 재료를 사야해? 전라도식 김장을 하려고 해")
    text = _md(res)
    assert res["stage"] == "kimchi_plan"
    assert "절임배추 20kg으로 전라도식 김장을 직접 담그는 기준" in text and "4~5kg" not in text
    assert "전라도식 배추김치 레시피 후보" in text and "참고: 공공데이터 레시피" in text
    assert "절임배추" not in shop.calls[n:]                                   # 이미 정한 주재료는 다시 찾지 않음
    assert "추가 재료 상품" in text
    n = len(shop.calls)
    res = svc.handle(sid, message="김치 속재료도 추천해 줘")
    text = _md(res)
    asked = shop.calls[n:]
    assert res["stage"] == "kimchi_stuffing" and "김치 속재료" not in asked and "김치양념" not in " ".join(asked)
    assert asked and set(asked) <= {"무", "쪽파", "찹쌀가루", "생강", "깐마늘", "홍갓", "청각", "생새우", "황석어젓", "새우젓",
                                    "멸치액젓", "고춧가루"}
    assert "완성 양념 대신 직접 배합할 속재료" in text and "절임배추 20kg 전라도식 김장" in text
    chips = [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"].get("items", b["data"].get("chips", []))]
    assert any("완성 김치양념" in str(c) for c in chips)


def test_zero_result_ingredient_keeps_the_list(sqlite_db):
    shop = MapShopping(empty=("새우젓",))
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="배추김치 담그려는데 양념 재료 뭐가 필요해?")
    text = _md(res)
    assert "**새우젓** — 이번 검색에서 구매 후보를 확보하지 못했어요." in text
    assert "멸치액젓" in text


def test_fruit_placeholder_reason_is_dropped():
    card = item_to_card({"product_name": "절임배추 10kg", "price": 24500, "recommendation_reason": "과일 품질 신호는 제한적입니다."}, 1)
    assert card["reason"] == ""


def test_youtube_descriptions_call():
    from app.services.recipe_chat.discover import YouTubeSearch

    seen = {}

    def http(url, params, headers):
        seen.update(url=url, params=params)
        return 200, {"items": [{"id": "abcdef12", "snippet": {"description": VIDEO_DESC}}]}

    yt = YouTubeSearch("k", http_get=http)
    assert yt.descriptions(["abcdef12", "bad id!"]) == {"abcdef12": VIDEO_DESC}
    assert seen["url"].endswith("/youtube/v3/videos") and seen["params"]["id"] == "abcdef12"
    assert YouTubeSearch("k", http_get=lambda *a, **k: (403, None)).descriptions(["abcdef12"]) == {}


def test_base_word_not_doubled():
    got = {"dish": "배추김치", "region": None, "sources": [{"n": 1, "kind": "video", "title": "t", "link": "https://y/1",
                                                          "source": "s", "date": None}],
           "features": [], "recipes": [{"src": 1, "base": "절임배추 20kg 기준", "items": [{"name": "무", "amount": "1개"}] * 5}],
           "public": []}
    md = rr.render_md(got, main_kg=20)
    assert "절임배추 20kg 기준," in md and "기준 기준" not in md


# ── 2026-12-08 15:22 사용자 PDF: '전라도식 김장 김치 속재료' — 레시피 상담으로 가서 AI 무응답·30초 초과 ─────────────

def test_regional_kimjang_stuffing_question_is_a_kimchi_turn(sqlite_db):
    from app.services.chat import kimchi_plan

    for q in ("전라도식 김장 김치 속재료", "전라도식 김장김치 속재료 추천"):
        assert kimchi_plan.detect(q)["kimchi"] == "배추김치", q
    for q in ("김장김치 추천해줘", "김장김치 10kg 얼마야"):           # 완제품 구매는 평소 쇼핑
        assert kimchi_plan.detect(q) is None, q
    shop = MapShopping()
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str), recipe_research=research)
    sid = svc.handle(None, message="김장용 절임배추20kg, 뭘 보고 고르고 얼마나 사야 해?")["session_id"]
    n = len(shop.calls)
    res = svc.handle(sid, message="전라도식 김장 김치 속재료")
    text = _md(res)
    assert res["stage"] == "kimchi_plan" and "전라도식 배추김치 레시피 후보" in text
    assert "절임배추 20kg으로 전라도식 김장" in text and "절임배추" not in shop.calls[n:]


def test_research_runs_searches_and_review_together():
    import threading
    import time as _t

    seen = []

    class SlowBlog(FakeBlog):
        def search(self, q, **kw):
            seen.append(("blog", threading.get_ident()))
            _t.sleep(0.3)
            return super().search(q, **kw)

    class SlowVideo(FakeVideo):
        def search(self, q, **kw):
            seen.append(("video", threading.get_ident()))
            _t.sleep(0.3)
            return super().search(q, **kw)

    def slow_review(p):
        _t.sleep(0.3)
        return reviewer(p)

    t0 = _t.monotonic()
    got = rr.research("배추김치", "전라도", blog=SlowBlog(), video=SlowVideo(), writer=writer, reviewer=slow_review, rows=PUBLIC)
    assert _t.monotonic() - t0 < 0.8                       # 차례로면 0.9초 이상
    assert [s["n"] for s in got["sources"]] == [1, 2] and got["public"]


# ── 2026-12-08 15:26 GPT 검토: 요약·카드 일치 · 말한 양 모르는 로켓 상품 · 실패 시 다시 시도 ──────────────────────

def test_head_line_separates_option_cards():
    from app.services.chat.service import _head_line

    picks = [{"key": k, "role": "value" if k == "a" else "alt", "per100g": p} for k, p in (("a", 174), ("b", 178))]
    others = [{"key": "e"}, {"key": "f", "weight_note": {"kind": "options", "detail": "10kg · 20kg"}}, {"key": "g"}]
    line = _head_line("절임배추 20kg", 5, 2, {"picks": picks, "others": others})
    assert "**다른 후보 중 ③·⑤은** 중량 표기가 없어" in line
    assert "**④은** 상품명에 중량 옵션은 있지만 표시 가격이 어느 옵션의 가격인지 확인하지 못해" in line


def test_rocket_without_asked_amount_is_not_the_fast_pick():
    from app.services.chat import explain

    def card(k, t, p, rocket=False):
        return dict(explain.enrich({"key": k, "title": t, "price": p}, {"product_name": t, "price": p}), rocket=rocket)

    cards = [card("a", "해남 절임배추 20kg 국내산 김장용 GAP인증 산지직송", 34880), card("b", "해남 땅끝산들 절임배추", 35900, rocket=True),
             card("c", "해남외갓집 절임배추, 20kg, 1박스", 35500)]
    got = explain.choose(cards, ask="김장용 절임배추20kg, 뭘 보고 고르고 얼마나 사야 해?")
    keys = {p["title"] for p in got["picks"]}
    assert "해남 땅끝산들 절임배추" not in keys and "b" not in {p["key"] for p in got["picks"]} and "fast" not in {p["role"] for p in got["picks"]}
    roomy = explain.choose(cards, ask="절임배추")                  # 양을 말하지 않았으면 예전처럼
    assert any(p["role"] == "fast" and p["title"] == "해남 땅끝산들 절임배추" for p in roomy["picks"])
