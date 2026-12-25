"""2026-11-22: 홈 예시 '돌잔치 답례품 … 먹거리' → 막걸리 — 올리기 전 실제 검색 결과로 검사."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "verify_trend_examples", Path(__file__).resolve().parents[1] / "scripts" / "verify_trend_examples.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


def _got(query, titles, note=None, category="식품"):
    cards = [{"title": t, "category": category} for t in titles]
    return {"query": query, "picked": {"picks": cards, "others": []}, "error": None, "search_note": note}


@pytest.fixture(autouse=True)
def _chat(monkeypatch):
    """대화 답 확인은 test_card_answer_2026_12_25.py 에서 따로 본다."""
    monkeypatch.setattr(v, "ask_chat", lambda q: {"blocks": [{"type": "product_list", "data": {"items": [1]}}]})


ITEM = {"category": "선물용", "keyword": "답례품", "question": "돌잔치 하객 답례품으로 1만 원대 먹거리 추천해 줘"}


def test_makgeolli_case_is_rejected():
    got = _got("막걸리", ["K-막걸리 믹스", "수제 하우스막걸리 세트"],
               note="쿠팡에서 '먹거리'로는 상품이 나오지 않아 비슷한 말 '막걸리'(으)로 보고 찾았어요")
    problems = v.check(ITEM, got)
    assert any("검색어가 키워드와 다름" in p for p in problems)
    assert "비슷한 말로 고쳐 찾음" in problems and "술" in problems


def test_good_example_passes():
    got = _got("답례품", ["돌답례품 수제 쿠키 세트", "답례품 떡 선물세트 10개", "꿀 스틱 답례품"])
    assert v.check(ITEM, got) == []


def test_core_keyword_and_too_few():
    assert v.core("귤10kg") == "귤"
    item = {"category": "제철과일", "keyword": "귤10kg", "question": "귤 10kg 박스로 사려는데"}
    assert any("상품 1개" in p for p in v.check(item, _got("귤 10kg", ["제주 감귤 10kg"])))
    assert v.check(item, _got("귤 10kg", ["제주 감귤 10kg", "귤 로얄과 10kg"])) == []


# ── 2026-12-07: 홈 카드 3장 — 붙여 쓴 키워드 · 빈 칸 채우기 ──
def test_compound_keyword_found_in_parts():
    assert v.keyword_in("고래사어묵", "고래사 꼬치어묵 사각 & 새우봉")
    assert v.keyword_in("파라타빵", "드림 냉동 정통 인도빵 파라타")
    assert not v.keyword_in("복숭아사과", "동원 마시는유산균 쿨피스 복숭아맛")
    assert not v.keyword_in("칸쵸초코호빵", "초코 호빵 10개")          # '칸쵸' 없음
    item = {"category": "지금 오르는", "keyword": "고래사어묵", "question": "요즘 많이 찾는 고래사어묵 추천해 줘"}
    assert v.check(item, _got("고래사어묵", ["고래사 꼬치어묵 사각", "고래사 국탕용 모둠어묵 760g"])) == []


def test_empty_slot_is_filled_from_other_slots(tmp_path, monkeypatch):
    import datetime as dt
    import json

    from app.services.trends import examples

    def it(slot, cat, kw):
        return {"slot": slot, "category": cat, "keyword": kw, "question": f"{kw} 추천해 줘", "kind": "product"}

    cands = {
        "지금 오르는": [it("지금 오르는", "지금 오르는", "칸쵸초코호빵"), it("지금 오르는", "지금 오르는", "이수근해각포")],
        "때·행사": [it("때·행사", "때·행사", "스테이크"), it("때·행사", "때·행사", "케이크")],
        "오늘의 생활": [it("오늘의 생활", "오늘의 생활", "칼국수")],
        "알뜰·발견": [it("알뜰·발견", "알뜰 장보기", "딸기"), it("알뜰·발견", "보관·활용", "단감")],
    }
    today = dt.date.today().isoformat()
    (tmp_path / f"trend_examples_candidates_{today}.json").write_text(json.dumps(cands, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(examples, "folder", lambda: tmp_path)
    monkeypatch.setattr(v, "ROOT", tmp_path)
    monkeypatch.setattr(v, "PAUSE", 0)
    monkeypatch.setattr(v, "_bind", lambda: None)
    monkeypatch.setattr(v, "ai_review", lambda item, got: None)

    def search(q):
        kw = q.replace(" 추천해 줘", "")
        if kw in ("칸쵸초코호빵", "이수근해각포"):
            return _got(kw, [])
        return _got(kw, [f"국산 {kw} 1kg", f"{kw} 선물"])

    monkeypatch.setattr(v, "search", search)
    assert v.main([]) == 0
    out = json.loads((tmp_path / f"trend_examples_{today}.json").read_text(encoding="utf-8"))
    assert len(out) == 4
    filled = out[-1]
    assert filled["slot"] == "지금 오르는" and filled["keyword"] == "단감"     # 화면에 없는 분류(보관·활용)를 먼저
    assert filled["filled_from"] == "알뜰·발견"
    assert len({o["keyword"] for o in out}) == 4


def test_alias_search_counts_as_keyword():
    item = {"category": "지금 오르는", "keyword": "이수근해각포", "question": "요즘 많이 찾는 이수근해각포 추천해 줘"}
    got = _got("이수근해각포", ["구룡포 해각포 홍게 다리", "홍게 해각포 동해산 손질 다리"],
               note="쿠팡이 '이수근해각포'로는 맞는 상품을 주지 않아 '해각포'로 다시 찾았어요")
    assert any("키워드 든 것" in p for p in v.check(item, got))           # 다시 찾은 말을 모르면 떨어짐
    got["searched_as"] = "해각포"
    assert v.check(item, got) == []


# ── 2026-12-16: 앞 후보가 다 떨어지면 최근 7일에 나온 소재(레드향)가 되풀이됐다 ──
def test_recent_material_is_last_resort(tmp_path, monkeypatch):
    import datetime as dt
    import json

    from app.services.trends import examples

    def it(slot, kw, relaxed=()):
        return {"slot": slot, "category": slot, "keyword": kw, "question": f"{kw} 추천해 줘", "kind": "product", "relaxed": list(relaxed)}

    cands = {
        "지금 오르는": [it("지금 오르는", "감자빵"), it("지금 오르는", "조기")],
        "때·행사": [it("때·행사", "팥죽", ["소재 7일"])],                       # 행사는 되풀이해도 그대로
        "오늘의 생활": [it("오늘의 생활", "칼국수")],
        "알뜰·발견": [it("알뜰·발견", "딸기"), it("알뜰·발견", "레드향", ["소재 7일"])],
    }
    today = dt.date.today().isoformat()
    (tmp_path / f"trend_examples_candidates_{today}.json").write_text(json.dumps(cands, ensure_ascii=False), encoding="utf-8")
    for name, val in (("ROOT", tmp_path), ("PAUSE", 0), ("_bind", lambda: None), ("ai_review", lambda item, got: None)):
        monkeypatch.setattr(v, name, val)
    monkeypatch.setattr(examples, "folder", lambda: tmp_path)
    bad = {"딸기"}

    def search(q):
        kw = q.replace(" 추천해 줘", "")
        return _got(kw, [] if kw in bad else [f"국산 {kw} 1kg", f"{kw} 선물"])

    monkeypatch.setattr(v, "search", search)

    def run():
        assert v.main([]) == 0
        return [o["keyword"] for o in json.loads((tmp_path / f"trend_examples_{today}.json").read_text(encoding="utf-8"))]

    assert run() == ["감자빵", "팥죽", "칼국수", "조기"]
    bad.add("조기")
    assert run() == ["감자빵", "팥죽", "칼국수", "레드향"]                   # 다른 것이 하나도 없을 때만
