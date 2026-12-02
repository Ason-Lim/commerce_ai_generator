"""2026-12-01 검색어를 스스로 바꾸기 2단계 — 추가 후보 칸 노출·클릭으로 바꿔 쓸 말 표를 스스로 고친다 (승인 없이 자동)."""
from __future__ import annotations

from datetime import datetime

import pytest

from app.services.commerce import coupang_gaps as cg
from app.services.commerce import synonym_learn as sl
from app.services.privacy.retention import AGG_HIDDEN

HEADER = "# 시험 표\nfrom,to,kind,when,note\n올리브유,올리브오일,alias,both,\n"


class Clock:
    def __init__(self, day="2026-12-01"):
        self.now = datetime.fromisoformat(day + "T10:00:00+09:00")

    def __call__(self):
        return self.now


@pytest.fixture
def env(tmp_path, monkeypatch):
    table = tmp_path / "query_synonyms.csv"
    table.write_text(HEADER, encoding="utf-8")
    monkeypatch.setattr(cg, "SYNONYMS", table)
    monkeypatch.setattr(cg, "_rows_cache", None)
    monkeypatch.setenv("COUPANG_GAPS", "on")
    monkeypatch.delenv("SYNONYM_LEARN", raising=False)
    clock = Clock()
    store = sl.LearnStore(tmp_path / "gaps.sqlite3", clock=clock)
    return store, table, clock


def bump(store, q, a, src, shown, clicks):
    for _ in range(shown):
        store.bump(q, a, src, "shown")
    for _ in range(clicks):
        store.bump(q, a, src, "clicks")


def rows(table):
    cg._rows_cache = None
    return {(r["from"], r["to"]): r for r in cg.synonym_rows(table)}


def test_clicked_partial_word_goes_into_table(env):
    store, table, _ = env
    bump(store, "초코호빵", "호빵", "partial", 30, 4)
    bump(store, "초코호빵", "초코", "partial", 30, 0)          # 평균을 낮추는 칸
    got = sl.learn(store, table)
    assert [(a["query"], a["alt"]) for a in got["added"]] == [("초코호빵", "호빵")]
    r = rows(table)[("초코호빵", "호빵")]
    assert r["kind"] == "broaden" and r["when"] == "few" and r["note"].startswith("자동 2026-12-01")
    assert ("초코호빵", "초코") not in rows(table)
    assert cg.retry_queries("초코호빵", purpose="few") == ["호빵"] and cg.retry_queries("초코호빵") == []
    assert store.changes()[0]["action"] == "add"
    assert "올리브유,올리브오일,alias,both," in table.read_text(encoding="utf-8")   # 사람이 쓴 줄 그대로


@pytest.mark.parametrize("shown,clicks", [(29, 5), (30, 2)])
def test_too_little_evidence_changes_nothing(env, shown, clicks):
    store, table, _ = env
    before = table.read_text(encoding="utf-8")
    bump(store, "초코호빵", "호빵", "partial", shown, clicks)
    assert sl.learn(store, table) == {"added": [], "dropped": []}
    assert table.read_text(encoding="utf-8") == before


def test_below_average_or_not_partial_is_not_added(env):
    store, table, _ = env
    bump(store, "초코호빵", "호빵", "partial", 100, 3)         # 3%
    bump(store, "녹차호빵", "호빵", "partial", 30, 10)         # 평균을 끌어올림
    bump(store, "올리브유", "카놀라유", "alias", 30, 10)        # 조각이 아님 → 올리지 않음
    added = {(a["query"], a["alt"]) for a in sl.learn(store, table)["added"]}
    assert added == {("녹차호빵", "호빵")}


def test_hidden_query_is_never_added(env):
    store, table, _ = env
    bump(store, "010-1234-5678 초코호빵", "호빵", "partial", 30, 5)     # 개인정보 모양 → 묶인 검색어
    assert store.stats("2026-11-01")[(AGG_HIDDEN, "호빵")]["shown"] == 30
    assert sl.learn(store, table)["added"] == []


def test_auto_row_without_clicks_is_dropped_but_human_row_stays(env):
    store, table, clock = env
    table.write_text(HEADER + "초코호빵,호빵,broaden,few,자동 2026-11-20 노출 30·클릭 3\n"
                     "초코호빵,초코 찐빵,broaden,few,조건(호빵)이 빠짐\n", encoding="utf-8")
    bump(store, "초코호빵", "호빵", "broaden", 30, 0)
    bump(store, "초코호빵", "초코 찐빵", "broaden", 30, 0)
    got = sl.learn(store, table)
    assert [(d["query"], d["alt"]) for d in got["dropped"]] == [("초코호빵", "호빵")]
    assert ("초코호빵", "호빵") not in rows(table) and ("초코호빵", "초코 찐빵") in rows(table)
    assert store.changes()[0]["action"] == "drop"


def test_runs_once_a_day(env):
    store, _, clock = env
    assert store.claim_day() and not store.claim_day()
    clock.now = datetime.fromisoformat("2026-12-02T09:00:00+09:00")
    assert store.claim_day()


def test_shown_and_clicked_from_cards(env):
    store, table, _ = env
    cards = [{"more_q": "초코호빵", "more_as": "호빵", "more_broad": True, "more_partial": True, "key": "a"},
             {"more_q": "초코호빵", "more_as": "호빵", "more_broad": True, "more_partial": True, "key": "b"}]
    sl.shown(cards, store)                       # 한 칸 = 노출 1 (상품 수가 아님)
    sl.clicked(cards[0], store)
    sl.clicked({"more_as": "호빵"}, store)        # 검색어를 모르면 기록하지 않음
    g = store.stats("2026-11-01")[("초코호빵", "호빵")]
    assert (g["shown"], g["clicks"], g["srcs"]) == (1, 1, {"partial"})


def test_switch_off(env, monkeypatch):
    store, table, _ = env
    monkeypatch.setenv("SYNONYM_LEARN", "off")
    sl.shown([{"more_q": "초코호빵", "more_as": "호빵", "more_partial": True}], store)
    assert store.stats("2026-11-01") == {}


def test_saved_card_keeps_learning_fields():
    from app.services.chat import saved

    c = saved.compact({"key": "k", "title": "삼립 호빵", "more_as": "호빵", "more_q": "초코호빵",
                       "more_broad": True, "more_partial": True})
    assert (c["more_q"], c["more_broad"], c["more_partial"]) == ("초코호빵", True, True)
