"""레시피 갱신이 직접 넣은 출처(cook_recipebook)와 못 받은 출처를 지우지 않는다 (네트워크 없음)."""

import json

import pytest

from scripts import update_recipes as ur


def _r(rid, source):
    return {"id": rid, "name": rid, "source": source, "ingredients": [{"name": "쌀"}], "steps": [{"text": "짓는다"}]}


OLD = [
    _r("fs-old", "foodsafety"),
    _r("epis-old", "epis"),
    _r("local-old", "nongsaro_local"),
    _r("cookbook-01", "cook_recipebook"),
    _r("cookbook-02", "cook_recipebook"),
]


@pytest.fixture
def refresh(monkeypatch, tmp_path):
    out = tmp_path / "recipes.json"
    out.write_text(json.dumps({"recipes": OLD}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(ur, "OUT", out)
    monkeypatch.setattr(ur, "load_env", dict)

    def go(*args, **got):
        def fn(value):
            def collect(env, limit):
                if isinstance(value, Exception):
                    raise value
                return list(value)

            return collect

        rows = {
            "fs": [_r("fs-new", "foodsafety")],
            "epis": [_r("epis-new", "epis")],
            "local": [_r("local-new", "nongsaro_local")],
            "head": [_r("head-new", "nongsaro_head")],
        } | got
        monkeypatch.setattr(ur, "SOURCES", {c: (fn(rows[c]), src) for c, (_f, src) in ur.SOURCES.items()})
        monkeypatch.setattr("sys.argv", ["update_recipes.py", *args])
        code = ur.main()
        return code, out

    return go


def _ids(out):
    return {r["id"] for r in json.loads(out.read_text(encoding="utf-8"))["recipes"]}


def test_full_refresh_keeps_hand_added_recipes(refresh):
    code, out = refresh()
    assert code == 0
    assert _ids(out) == {"fs-new", "epis-new", "local-new", "head-new", "cookbook-01", "cookbook-02"}
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["counts"]["cook_recipebook"] == 2 and sum(doc["counts"].values()) == doc["total"] == 6


@pytest.mark.parametrize("local", [[], RuntimeError("장애")])
def test_source_that_gave_nothing_keeps_old_rows(refresh, local):
    _code, out = refresh(local=local)
    assert {"local-old", "cookbook-01"} <= _ids(out) and "fs-old" not in _ids(out)


def test_only_one_source_keeps_the_rest(refresh):
    _code, out = refresh("--only", "fs")
    assert _ids(out) == {"fs-new", "epis-old", "local-old", "cookbook-01", "cookbook-02"}


def test_unreadable_previous_file_is_not_overwritten(refresh):
    _code, out = refresh()
    out.write_text("{깨진 파일", encoding="utf-8")
    code, out = refresh()
    assert code == 1 and out.read_text(encoding="utf-8") == "{깨진 파일"
