"""식품 전문가 리포트 저장본 (2026-12-26 사용자 요청 '이것을 db 에 저장하고 대화에 사용할 수 있게')."""

from __future__ import annotations

import pytest

from app.services import food_report as fr
from scripts import import_food_report as imp

ROWS = fr.rows_of("mushroom")


def test_file_becomes_rows_and_comes_back_the_same():
    kinds = {r["kind"] for r in ROWS}
    assert kinds == {*fr.MAPS, *fr.LISTS, "report"}
    doc = fr.load_file("mushroom")
    assert fr.assemble(ROWS) == {k: doc[k] for k in (*fr.MAPS, *fr.LISTS)}


def test_both_reports_are_stored():
    reports = [r["payload"] for r in ROWS if r["kind"] == "report"]
    assert [p["title"] for p in reports] == ["버섯 전문가 리포트", "버섯 요리 활용 리포트"]
    assert "참송이버섯" in reports[0]["md"] and "조리법별 순서" in reports[1]["md"]
    assert all("{{" not in p["md"] for p in reports)


def test_plan_writes_only_what_changed():
    old = {(r["kind"], r["name"]): (r["content_hash"], True) for r in ROWS}
    assert imp.plan(ROWS, old) == {"insert": [], "update": [], "same": len(ROWS), "retire": []}
    first = (ROWS[0]["kind"], ROWS[0]["name"])
    p = imp.plan(
        ROWS,
        {
            **old,
            first: ("옛 내용", True),
            ("items", "없어진버섯"): ("x", True),
            ("items", "이미 내린 버섯"): ("x", False),
        },
    )
    assert [(r["kind"], r["name"]) for r in p["update"]] == [first]
    assert p["retire"] == [("items", "없어진버섯")]
    assert (
        len(imp.plan(ROWS, {**old, first: (ROWS[0]["content_hash"], False)})["update"]) == 1
    )  # 내렸던 것을 다시 올린다


def test_two_rows_of_the_same_name_are_refused():
    with pytest.raises(ValueError):
        imp.plan([ROWS[0], ROWS[0]], {})


def test_store_reads_db_then_keeps_the_last_copy(monkeypatch):
    doc = {k: {} for k in fr.MAPS} | {k: [] for k in fr.LISTS} | {"items": {"DB 버섯": {}}}
    answers = [doc, RuntimeError("끊김")]

    def load(_engine, _topic):
        got = answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    monkeypatch.setattr(fr, "load_db", load)
    store = fr.Store(lambda: object(), ttl=0)
    assert store.get("mushroom") is doc and store.get("mushroom") is doc and not answers


@pytest.mark.parametrize("engine", [None, object()])
def test_store_answers_from_the_file_without_a_db(engine):
    store = fr.Store(lambda: engine)
    assert "참송이버섯" in store.get("mushroom")["items"] and store.source("mushroom") == "file"
