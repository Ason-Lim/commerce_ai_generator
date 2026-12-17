"""'매운 건 빼고'·'견과 빼 줘' 뒤에도 앞 조건이 남고, 뺀 것은 다시 고를 때도 빠져 있다 (2026-12-17 평가 L05)."""

from __future__ import annotations

from tests.dialog_eval.world import World


def names(got):
    return " ".join(i["title"] for i in got["items"])


def test_soup_stays_after_excluding_spicy(sqlite_db):
    w = World(sqlite_db)
    w.ask("우울해서 그런데 위로가 될 만한 음식 뭐 있을까")
    w.ask("국물 있는 걸로")
    got = w.ask("매운 건 빼고")
    assert {"국물", "매운 것 빼고"} <= set(got["conds"])
    assert "국물" in got["conds"] and got["queries"] == [] and got["items"]
    more = w.ask("조금 더 새로운 느낌으로 바꿔 줘")  # 새로운 국물은 똠얌·마라탕·쌀국수였다
    assert "국물" in more["conds"] and any("매운" in c for c in more["conds"])
    assert not any(x in names(more) for x in ("똠얌", "마라")) and not any(
        "똠얌" in q or "마라" in q for q in more["queries"]
    )


def test_nuts_stay_out_when_the_budget_changes(sqlite_db):
    w = World(sqlite_db)
    w.ask("당이 적고 단백질이 높은 간식 추천해 줘")
    w.ask("견과류 빼고")
    got = w.ask("예산은 2만 원 이하로")
    assert "견과류 빼고" in got["conds"] and got["items"]
    assert not any(x in names(got) for x in ("견과", "아몬드", "땅콩")) and not any("견과" in q for q in got["queries"])


def test_undo_and_reset_bring_them_back(sqlite_db):
    w = World(sqlite_db)
    w.ask("당이 적고 단백질이 높은 간식 추천해 줘")
    w.ask("견과류 빼고")
    assert "견과류 빼고" not in w.ask("방금 조건 취소하고 이전 조건으로 되돌려 줘")["conds"]
    w.ask("견과류 빼고")
    w.ask("처음 조건으로")
    assert "견과류 빼고" not in w.ask("예산은 2만 원 이하로")["conds"]


def test_plain_shopping_is_unchanged(sqlite_db):
    w = World(sqlite_db)
    w.ask("구운란 추천해 줘")
    assert w.ask("훈제 빼고")["conds"] == []
