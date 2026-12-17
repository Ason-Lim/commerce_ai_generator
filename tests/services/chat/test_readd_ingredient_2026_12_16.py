"""2026-12-16 사용자 화면: '삶은 문어는 빼 줘' 뒤 — '삶은·문어' 2개를 뺀 것으로 적히고, 다시 넣을 버튼이 없었다."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.chat import dish_ctx
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat

SID = "00000000-0000-4000-8000-0000000000a1"
DISH = "삶은 문어 무국"
ITEMS = ["문어", "무", "대파", "다진 마늘", "국간장", "굵은소금", "청양고추(선택)"]


def _svc(db):
    s = ChatService(
        db, shopping=lambda *a: {"items": []}, recipe_chat=RecipeChat(statement_factory=str), keyword_extractor=None
    )
    state, rev, persist = s._load(SID)
    ctx = {"dish": DISH, "have": [], "exclude": [], "only": [], "turn": 1, "recipe_items": ITEMS}
    s._try_commit(SID, dict(state, dish_ctx=ctx), rev, persist)
    return s


def _card(res):
    return next(b["data"] for b in res["blocks"] if b["type"] == "ingredient_actions")


def _ctx():
    return {"dish": DISH, "recipe_items": ITEMS}


@pytest.mark.parametrize(
    "said,want",
    [
        (["삶은", "문어"], ["문어"]),
        (["다진", "마늘"], ["다진 마늘"]),
        (["문어"], ["문어"]),
        (["삶은", "문어", "무"], ["문어", "무"]),
    ],
)
def test_state_word_is_not_an_ingredient(said, want):
    assert dish_ctx.known_names(_ctx(), said) == want


def test_exclude_then_put_back(sqlite_db):
    s = _svc(sqlite_db)
    card = _card(s.handle(SID, message="삶은 문어는 빼 줘"))
    assert card["changed"].startswith(f"문어는 이번 {DISH}에서 뺐어요") and "삶은·문어" not in card["changed"]
    assert card["excluded"] == [{"name": "문어", "send": "문어도 다시 넣을래"}] and card["summary"] == "뺌 1"
    assert "문어" not in [r["name"] for r in card["rows"]] and "잘못 빼셨다면" in card["changed"]
    # 다른 재료를 바꾼 뒤에도 되돌릴 수 있다
    card = _card(s.handle(SID, message="무는 집에 있어"))
    assert [x["name"] for x in card["excluded"]] == ["문어"]
    card = _card(s.handle(SID, message=card["excluded"][0]["send"]))
    assert "문어" in [r["name"] for r in card["rows"]] and card["excluded"] == []
    assert "뺌" not in str(card["status"])


def test_spoken_ways_to_put_back(sqlite_db):
    s = _svc(sqlite_db)
    for say in (
        "문어 다시 넣어 줘",
        "삶은 문어 다시 넣을래",
        "다시 넣어 줘",
        "문어도 다시 추가해 줘",
        "문어 다시 추가",
    ):
        s.handle(SID, message="문어는 빼 줘")
        card = _card(s.handle(SID, message=say))
        assert card["excluded"] == [] and "문어" in [r["name"] for r in card["rows"]], say


def test_put_in_needs_excluded():
    assert dish_ctx.put_back_items("문어 추가해 줘", _ctx()) is None


def test_old_record_with_state_word_is_hidden():
    ctx = dict(_ctx(), exclude=["삶은", "문어"], src={"exclude:삶은": 3, "exclude:문어": 3})
    assert dish_ctx.card(ctx, mode="compact")["summary"] == "뺌 1"


def test_screen_shows_put_back_and_one_line_menu():
    src = (Path(__file__).resolve().parents[3] / "frontend/src/components/IngredientActions.tsx").read_text(
        encoding="utf-8"
    )
    assert "d.excluded.map" in src and "whitespace-nowrap" in src
    assert "{open && more.map(btn)}" in src and "absolute" not in src        # [빼기]는 뜨는 창이 아니라 같은 줄에
