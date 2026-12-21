"""'안'이 앞에 오는 부정 · 두 간식 흐름의 크림·버터 처리 통일 (2026-12-21 남은 빈틈).

1. '안 느끼하고 쫀득한 걸로 찾아줘' — 새 대화에서 '느끼'를 상품으로 검색했다. '안 달고'를 달콤 선호로, '안 매운 걸로'를 못 읽었다.
2. '요즘 뜨는 간식'에서 시작한 흐름은 크림·버터 표기 상품을 목록에서 뺐고, 새 대화 맛 찾기는 빼지 않고 뒤에 뒀다.
   → 둘 다 '느끼한 건 싫어'는 뒤에 두고 알린다 (크림·버터 전면 금지로 키우지 않음). '매운 건 빼 줘'만 뺀다.
"""

from __future__ import annotations

import pytest

from app.services.chat import snack_find, taste_pref
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS


@pytest.mark.parametrize(
    "text,want",
    [
        ("안 느끼하고 쫀득한 걸로", {"want": ["chewy"], "avoid": ["greasy"]}),
        ("안느끼하고 쫀득한걸로", {"want": ["chewy"], "avoid": ["greasy"]}),
        ("안 달고 쫀득한 거", {"want": ["chewy"], "avoid": ["too_sweet"]}),
        ("덜 달고 바삭한 거", {"want": ["crispy"], "avoid": ["too_sweet"]}),
        ("안 매운 걸로", {"avoid": ["spicy"]}),
        ("맵지 않은 간식", {"avoid": ["spicy"]}),
        ("안 쫀득하고 바삭한 거", {"want": ["crispy"]}),
        ("만 원 안 달달한 거", {"want": ["sweet"]}),  # '만 원 안'의 '안'은 부정이 아니다
    ],
)
def test_read_pre_negation(text, want):
    assert taste_pref.read(text) == want


def test_snack_find_reads_without_snack_word():
    got = snack_find.read("안 느끼하고 쫀득한 걸로 찾아줘")
    assert got and got["taste"] == {"want": ["chewy"], "avoid": ["greasy"]}


@pytest.fixture
def w(sqlite_db, monkeypatch):
    table = {
        **PRODUCTS,
        "슈톨렌": [_cp("버터 슈톨렌 200g", 8500, 601), _cp("슈톨렌 500g", 9000, 602)],
        "형부떡볶이": [_cp("형부떡볶이 매운맛 2인분", 8900, 603)],
    }
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **table})
    world = World(sqlite_db)
    world.s.trend_snack_foods = lambda: FOODS
    return world


def _titles(world):
    return [c["title"] for c in (world.s._load(world.sid)[0].get("tsnack") or {}).get("shown") or []]


def test_new_chat_no_search_for_negated_taste(w):
    r = w.ask("안 느끼하고 쫀득한 걸로 찾아줘")
    assert r["stage"] == "trend_snack_open" and not r["queries"]
    assert "쫀득한 간식" in r["text"] and "느끼한" in r["text"]


def test_trend_flow_keeps_butter_last(w):
    w.ask("요즘 뜨는 간식 뭐 있어?")
    r = w.ask("느끼한 건 싫어")
    titles = _titles(w)
    assert "버터 슈톨렌 200g" in titles and titles[-1] == "버터 슈톨렌 200g"
    assert "뒤에 뒀어요" in r["text"] and "개는 뺐어요" not in r["text"]


def test_trend_flow_still_drops_spicy(w):
    w.ask("요즘 뜨는 간식 뭐 있어?")
    r = w.ask("매운 건 빼줘")
    assert "형부떡볶이 매운맛 2인분" not in _titles(w)
    assert "매운 것" in r["text"] and "뺐어요" in r["text"]


def test_brief_taste_carried(w):
    w.ask("달달한 간식 찾아줘")
    r = w.ask("안 느끼하고 쫀득한 걸로")
    conds = (w.s._load(w.sid)[0].get("tsnack") or {}).get("conds") or {}
    assert r["stage"] == "trend_snack_open"
    assert set(conds["want"]) == {"sweet", "chewy"} and conds["avoid"] == ["greasy"]
