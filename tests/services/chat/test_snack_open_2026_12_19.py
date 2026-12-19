"""2026-12-19 시험 PDF '참고 후보' — '신고 배' 오타 제안, 넓은 디저트 요청(지금 뜨는/꾸준히 찾는), 빼기·참고 후보·후보 없음."""

from __future__ import annotations

import pytest

from app.services.chat import cat_talk, snack_open, trend_snack, variety_names
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

PART = {
    "rank_date": "2026-12-18",
    "tabs": [
        {
            "tag": "snack",
            "items": [
                {"keyword": "약과", "rank": 15, "state": "steady"},
                {"keyword": "떡국떡", "rank": 3, "state": "steady"},
                {"keyword": "카스테라", "rank": 30, "state": "steady"},
                {"keyword": "육포", "rank": 20, "state": "steady"},
                {"keyword": "포춘쿠키", "rank": 40, "state": "other"},
            ],
        }
    ],
}
FOODS = [
    {"name": "딸기 머랭", "reason": "12월 18일까지 검색량이 평소의 약 3배예요"},
    {"name": "파라타생지", "reason": "x"},
    {"name": "호떡", "reason": "y"},
]
P = [_cp("푸딩 커스터드 4입", 6900, 3001), _cp("냉동 크로와상 생지 1kg", 13400, 3002)]


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(cat_talk, "_part", lambda: PART)
    monkeypatch.setattr(trend_snack, "gather", lambda *a, **k: {"foods": list(FOODS)})
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, "푸딩": P})
    return World(sqlite_db)


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("바로 먹을 수 있는 디저트를 소량으로 사고 싶어.", None),
        ("살고 싶어", None),
        ("찾고 싶은 배가 있어", None),
        ("신고 배를 사고 싶어", None),
        ("강홈 사과를 추천해줘", ("강홈", "감홍", "사과")),
        ("성고 배 추천해줘", ("성고", "신고", "배")),
    ],
)
def test_no_singo_pear_from_verbs(text, want):
    assert variety_names.suggest(text) == want


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("바로 먹을 수 있는 디저트를 소량으로 사고 싶어.", True),
        ("오늘 밤에 먹을 디저트 소량만 사고 싶어. 데우거나 굽지 않는 거.", True),
        ("디저트 추천해 줘. 바로 먹을 수 있는 거.", True),
        ("약과 디저트 추천해줘", False),
        ("과자 추천해 줘", False),
        ("요즘 뜨는 간식 추천해줘", False),
    ],
)
def test_broad(text, want):
    assert snack_open.broad(text) is want


def test_follow_reads():
    f = snack_open.follow
    assert f("생지는 조리가 필요하니까 빼 줘.") == {"kind": "exclude", "word": "생지"}
    assert f("냉동 반죽은 빼 줘")["word"] == "냉동 반죽"
    assert f("그건 빼고") is None
    assert f("조건에 맞는 게 없으면 비슷한 것도 따로 보여줘.")["kind"] == "similar"
    assert f("참고 후보밖에 없어도 그냥 하나 추천해 줘.")["kind"] == "ref_pick"
    assert f("그러면 지금은 살 만한 후보가 없는 거네?")["kind"] == "none_left"


def test_pdf_flow(w):
    r = w.ask("바로 먹을 수 있는 디저트를 소량으로 사고 싶어.")
    assert r["stage"] == "snack_open" and not r["queries"] and "신고" not in r["text"]
    assert "**지금 뜨는 간식**" in r["text"] and "딸기 머랭" in r["text"]
    assert "**꾸준히 찾는 간식**" in r["text"] and "약과" in r["text"] and "카스테라" in r["text"]
    # 바로 먹기: 생지·데워 먹는 것·식재료(떡국떡)·짭짤한 것(육포, 디저트)은 고르지 않는다
    for bad in ("파라타생지", "호떡", "떡국떡", "육포"):
        assert bad not in r["text"]
    assert "판매량 순위와는 달라요" in r["text"]
    r = w.ask("조건에 맞는 게 없으면 비슷한 것도 따로 보여줘.")
    assert r["stage"] == "snack_similar" and not r["queries"] and "참고 후보" in r["text"]
    r = w.ask("참고 후보밖에 없어도 그냥 하나 추천해 줘.")
    assert r["stage"] == "snack_ref_pick" and "아직 고를 후보가 없어요" in r["text"] and "함께" not in r["text"]
    r = w.ask("생지는 조리가 필요하니까 빼 줘.")
    assert (
        r["stage"] == "snack_exclude"
        and not r["queries"]
        and not r["items"]
        and "**생지**는 찾지 않고 뺄게요" in r["text"]
    )
    r = w.ask("그러면 지금은 살 만한 후보가 없는 거네?")
    assert r["stage"] == "snack_none_left" and "추천할 후보는 없어요" in r["text"]
    assert "바로 먹을 수 있는 것" in r["text"] and "생지 빼기" in r["text"] and "걸어 둔 조건은 없어요" not in r["text"]


def test_with_list(w):
    w.ask("바로 먹을 수 있는 디저트를 소량으로 사고 싶어.")
    w.ask("푸딩 추천해 줘")
    r = w.ask("생지는 빼 줘.")
    assert all("생지" not in i["title"] for i in r["items"]) and r["items"]
    r = w.ask("참고 후보밖에 없어도 그냥 하나 추천해 줘.")
    assert [i["title"] for i in r["items"]] == ["푸딩 커스터드 4입"] and "참고 후보" in r["text"]
    assert "생지" not in r["text"].split("**지금 조건**")[0]
