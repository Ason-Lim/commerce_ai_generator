"""'무염버터 찾아줘'에 가염버터가 섞였다 (2026-12-30 실제 사이트). 같은 뜻 표기는 같게, 반대 표기는 다르게."""

from __future__ import annotations

import pytest

from app.domain.commerce.requests import SearchRequest
from app.services.chat import explain
from app.services.commerce import as_asked, label_mark
from app.services.commerce.search import collect
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp

BUTTER = [
    "루어팍 가염버터 미니포션 10g 40개",
    "서울우유 무염버터 450g",
    "앵커 버터 454g",
    "이즈니 무염버터 250g",
    "프레지덩 버터 언솔티드 200g",
    "곰곰 무염버터 1kg",
]
JAM = ["가당 딸기잼 1kg", "무가당 딸기잼 300g", "설탕 무첨가 딸기잼 280g", "무설탕 딸기잼 200g", "딸기잼 500g"]


def _got(say, titles):
    q = say.replace(" 찾아줘", "")
    cards = [_cp(t, (i + 1) * 2000, i + 1) for i, t in enumerate(titles)]
    table = {k: cards for k in (q, q.replace(" ", ""), q.split()[-1])}
    return collect(SearchRequest(text=say, limit=10), shopping=ByQuery(table), annotate_prices=False)["picked"]


def _names(cards):
    return [c["title"] for c in cards]


@pytest.mark.parametrize("say", ["무염버터 찾아줘", "무염 버터 찾아줘", "가염 말고 무염버터 찾아줘"])
def test_unsalted_has_no_salted(say):
    q = "무염 버터" if " 버터" in say else "무염버터"
    cards = [_cp(t, (i + 1) * 2000, i + 1) for i, t in enumerate(BUTTER)]
    table = {k: cards for k in (say.replace(" 찾아줘", ""), q, "무염버터", "무염 버터", "버터")}
    p = collect(SearchRequest(text=say, limit=10), shopping=ByQuery(table), annotate_prices=False)["picked"]
    assert not any("가염" in t for t in _names(p["picks"] + p["others"]))
    assert p["picks"] and all(label_mark.has("무염", t) for t in _names(p["picks"]))


def test_salted_has_no_unsalted():
    p = _got(
        "가염버터 찾아줘",
        ["서울우유 무염버터 450g", "루어팍 가염버터 200g", "앵커 가염버터 454g", "이즈니 가염버터 250g"],
    )
    assert len(p["picks"]) and not any("무염" in t for t in _names(p["picks"] + p["others"]))


def test_few_left_keeps_with_reason():
    p = _got("무염버터 찾아줘", ["루어팍 가염버터 200g", "서울우유 무염버터 450g"])
    assert _names(p["picks"]) == ["서울우유 무염버터 450g"]
    assert "가염" in p["others"][0]["why"][-1]["text"] or any("가염" in w["text"] for w in p["others"][0]["why"])


def test_all_against_is_said():
    cards = as_asked.mark([{"key": "a", "title": "루어팍 가염버터 200g"}], "무염버터", "무염버터 찾아줘")
    assert "반대되는 표기" in as_asked.none_note(cards, "무염버터", "무염버터 찾아줘")


def test_no_sugar_words_mean_the_same():
    p = _got("무설탕 딸기잼 찾아줘", JAM)
    picks = _names(p["picks"])
    assert picks and all(label_mark.has("무설탕", t) for t in picks)
    assert "가당 딸기잼 1kg" not in _names(p["picks"] + p["others"])
    held = {c["title"] for c in p["others"] if c.get("attr_miss")}
    assert held == {"딸기잼 500g"}


@pytest.mark.parametrize("attr, title, ok", [
    ("무염", "프레지덩 언솔티드 버터", True),
    ("무염", "Unsalted butter 200g", True),
    ("무염", "버터 200g", False),
    ("가염", "Unsalted butter 200g", False),
    ("가염", "언솔티드 버터", False),
    ("가염", "솔티드 카라멜 버터", True),
    ("무설탕", "무가당 두유", True),
    ("무가당", "무설탕 두유", False),
    ("무가당", "설탕 무첨가 잼", True),
    ("디카페인", "카페인 제거 원두", True),
    ("저염", "나트륨 25% 줄인 간장", True),
    ("무지방", "지방 0.5g 우유", False),
    ("통밀", "통 밀빵", True),
])  # fmt: skip
def test_has(attr, title, ok):
    assert label_mark.has(attr, title) is ok


@pytest.mark.parametrize("ask, want", [
    ("무염버터 찾아줘", ["무염"]),
    ("무염 말고 가염버터 찾아줘", ["가염"]),
    ("가염버터 말고 무염버터", ["무염"]),
    ("가염 무염 상관없이 버터 추천해줘", []),
    ("추가염소 치즈", []),
    ("설탕 무첨가 땅콩버터", ["설탕무첨가"]),
    ("무첨가 두유", ["무첨가"]),
    ("유기농 아니어도 되는 사과", []),
    ("디카페인 커피 추천", ["디카페인"]),
    ("버터 찾아줘", []),
])  # fmt: skip
def test_required_attrs(ask, want):
    assert explain.required_attrs(ask) == want


def test_refused_only():
    look = label_mark.reader("버터", "가염 말고 버터 찾아줘")
    assert look("루어팍 가염버터") and not look("앵커 버터") and not look("가염/무염 선택 버터")
    assert label_mark.reader("버터", "버터 찾아줘") is None


@pytest.mark.parametrize("text, left", [
    ("가염 말고 무염버터 찾아줘", "무염버터 찾아줘"),
    ("가염버터 말고 무염버터 찾아줘", "무염버터 찾아줘"),
    ("통밀 말고 호밀빵 찾아줘", "호밀빵 찾아줘"),
    ("무가당 요거트 말고 달달한 걸로", "무가당 요거트 말고 달달한 걸로"),
    ("무염버터 찾아줘", "무염버터 찾아줘"),
])  # fmt: skip
def test_strip(text, left):
    assert label_mark.strip(text) == left
