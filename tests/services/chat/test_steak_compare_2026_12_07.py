"""2026-12-07 GPT 검토 — '크리스마스 스테이크, 5만 원 안에서' 비교 화면.

예전: 처음 안내·비교 버튼은 5개인데 비교 표는 11개(함박스테이크 6개 자동 추가까지), ②번에 '로켓배송 중 가장 저렴'
(①도 로켓프레시이고 더 쌈), 배송비 미확인인데 예산 안처럼 읽힘.
지금: 가공 제품군(함박)은 찾지 않고 칩으로 · 비교는 원래 후보만 · 로켓 이유는 전체 최저일 때만 · 고기 칸(형태·부위·원산지·등급).
"""

from __future__ import annotations

import pytest

from app.services.chat import product_compare as PC
from app.services.chat.service import ChatService
from app.services.commerce import search as S
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp

STEAK = [
    ("미트엔조이 시즈닝 부채살 스테이크", 13780),
    ("호주산 살치살 스테이크 (냉장)", 24600),
    ("최현석 한돈한우 직화 스테이크", 34600),
    ("미국산 초이스 부채살 스테이크 (냉장)", 36890),
    ("1++ 프리미엄 메가 스테이크 소고기", 45800),
]
HAMBAK = [("고메 함박스테이크 152g x 10개", 21980), ("포르미 한돈한우 함박스테이크 180g 10개", 38000)]


@pytest.mark.parametrize(
    "q,alt,other",
    [
        ("스테이크", "함박스테이크", True),
        ("스테이크", "소고기 스테이크", False),
        ("함박스테이크", "치즈 함박스테이크", False),
        ("소고기", "떡갈비", True),
        ("돼지고기", "돈까스", True),
    ],
)
def test_other_kind(q, alt, other):
    assert S.other_kind(q, alt) is other


@pytest.mark.parametrize(
    "title,form,cut,origin,grade",
    [
        (STEAK[0][0], "시즈닝·양념육", "부채살", None, None),
        (STEAK[1][0], "원육", "살치살", "호주산", None),
        (STEAK[2][0], "가공 제품", None, "국내산(한돈·한우)", None),
        (STEAK[3][0], "원육", "부채살", "미국산", "Choice (미국 USDA 등급)"),
        ("한우 1++(9) 살치살 300g", "원육", "살치살", "국내산(한우)", "1++ 근내지방도 9"),
        ("고메 함박스테이크", "가공 제품", None, None, None),
    ],
)
def test_meat_info(title, form, cut, origin, grade):
    m = PC.meat_info(title)
    assert (m["form"], m["cut"], m["origin"], m["grade"]) == (form, cut, origin, grade)


def test_meat_info_skips_non_meat():
    assert PC.meat_info("제주 감귤 5kg") is None


def _svc(sqlite_db, monkeypatch):
    monkeypatch.setenv("COUPANG_MORE_ON_FEW", "on")  # tests/conftest.py 기본값은 off
    monkeypatch.setattr(S, "retry_queries", lambda q, purpose="zero": ["함박스테이크"] if q == "스테이크" else [])
    monkeypatch.setattr(S, "coupang_gaps_siblings", lambda q: [])
    cards = [dict(_cp(t, p, i + 1), is_rocket=i in (0, 1, 3)) for i, (t, p) in enumerate(STEAK)]
    ham = [_cp(t, p, i + 30) for i, (t, p) in enumerate(HAMBAK)]
    shop = ByQuery({"스테이크": cards, "함박스테이크": ham})
    return ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str)), shop


def _md(res):
    return "\n".join(str((b.get("data") or {}).get("md", "")) for b in res["blocks"] if isinstance(b.get("data"), dict))


def _items(res):
    return [it for b in res["blocks"] if b["type"] == "product_list" for it in b["data"]["items"]]


def test_processed_kind_is_a_chip_not_auto_search(sqlite_db, monkeypatch):
    svc, shop = _svc(sqlite_db, monkeypatch)
    res = svc.handle(None, message="스테이크 5만원 이하 추천해 줘")
    assert "함박스테이크" not in shop.calls
    assert not any("함박" in it["title"] for it in _items(res))
    chips = [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "함박스테이크 추천해 줘" in chips
    whys = {it["title"]: [w["text"] for w in it.get("why") or []] for it in _items(res)}
    assert not any(
        "로켓배송으로 표시한 상품 중 가장 저렴" in w for t, ws in whys.items() if t != STEAK[0][0] for w in ws
    )
    assert any("배송비 별도 확인" in w for ws in whys.values() for w in ws)


def test_compare_uses_original_candidates_only(sqlite_db):
    seen = {
        "query": "스테이크",
        "at": "12/07 16:32",
        "cards": [{"key": f"k{i}", "title": t, "price": p} for i, (t, p) in enumerate(STEAK)]
        + [{"key": f"h{i}", "title": t, "price": p, "more_as": "함박스테이크"} for i, (t, p) in enumerate(HAMBAK)],
    }
    data = PC.build("스테이크", seen, None, lambda c: None)
    assert len(data["rows"]) == 5 and data["extra_groups"] == ["함박스테이크"]
    assert any("추가 후보 2개는 이 표에서 뺐어요" in n for n in data["notes"])
    assert not any("API" in n for n in data["notes"])
    assert {r["meat"]["form"] for r in data["rows"]} == {"원육", "시즈닝·양념육", "가공 제품"}
    group = PC.find_set({"seen": [seen]}, "함박스테이크")
    assert group and len(PC.build("함박스테이크", group, None, lambda c: None)["rows"]) == 2


def test_compare_turn_head_and_chip(sqlite_db, monkeypatch):
    svc, _ = _svc(sqlite_db, monkeypatch)
    sid = svc.handle(None, message="스테이크 5만원 이하 추천해 줘")["session_id"]
    res = svc.handle(sid, message="스테이크 상품 비교")
    assert res["stage"] == "product_compare"
    assert "방금 본 스테이크 후보 5개를 비교했어요" in _md(res)


XMAS = [
    ("호주산 살치살 스테이크 (냉장)", 24600),
    ("마이셰프 밀키트 빕스 클래식 스테이크 2인분", 35020),
    ("최현석 한돈한우 직화 스테이크", 34600),
    ("미국산 초이스 부채살 스테이크 (냉장)", 36890),
    ("김씨네한우 마장동 한우 1++ 채끝살 300g 소고기 구이용, 1개, 스테이크용 3~4cm, 300g", 38900),
    ("1++ 프리미엄 메가 스테이크 소고기", 45800),
    ("쿠즈락 한입스테이크 버터치킨커리맛 (냉동), 150g, 4개", 11000),
    ("만블링 한우 1++ 스테이크 (냉동), 150g, 1개", 16900),
    ("만블링 한우 등심 스테이크 (냉동), 200g, 2개", 36800),
]


def test_xmas_steak_raw_first_frozen_kept_processed_last(sqlite_db):
    """2026-12-07 GPT 검토: 냉동이라는 이유로 한우 원육을 '냉동 상품'으로 빼고, 밀키트·직화 제품이 추천 자리에,
    중량·부위가 적힌 한우 채끝 300g 은 접힌 후보에 있었다."""
    cards = [_cp(t, p, i + 1) for i, (t, p) in enumerate(XMAS)]
    svc = ChatService(sqlite_db, shopping=ByQuery({"스테이크": cards}), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="스테이크 5만원 이하 추천해 줘")
    lists = [b for b in res["blocks"] if b["type"] == "product_list"]
    assert not any((b["data"].get("title") or "").startswith("냉동 상품") for b in lists)
    picks = [it["title"] for it in lists[0]["data"]["items"]]
    assert not any(w in t for t in picks for w in ("밀키트", "직화", "커리맛"))
    assert any("채끝살 300g" in t for t in picks) and any("만블링 한우 등심" in t for t in picks)
    others = lists[1]["data"]["items"]
    assert [o["title"] for o in others][-3:] and all(
        any("밀키트·조리·양념 맛 표시" in w["text"] for w in o["why"])
        for o in others
        if any(k in o["title"] for k in ("밀키트", "직화", "커리맛"))
    )


def test_occasion_asks_people_then_sizes_each_product(sqlite_db):
    """2026-12-07 GPT 검토: 크리스마스·5만 원 — 인원과 행사 시점(도착 보장 아님)을 묻고, '4명이 먹어요' 에 상품마다 필요한 개수."""
    cards = [_cp(t, p, i + 1) for i, (t, p) in enumerate(XMAS)]
    shop = ByQuery({"크리스마스": cards})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    first = svc.handle(None, message="크리스마스 스테이크, 5만 원 안에서 추천해 줘")
    text = _md(first)
    assert "**몇 분이 드실 예정인가요?**" in text and "크리스마스 도착을 보장하지 않아요" in text
    chips = [c for b in first["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "4명이 먹어요" in chips
    calls = len(shop.calls)
    res = svc.handle(first["session_id"], message="4명이 먹어요")
    assert res["stage"] == "shopping_party" and len(shop.calls) == calls
    assert "약 600~800g" in _md(res)
    whys = {
        it["title"]: it["why"][0]["text"]
        for b in res["blocks"]
        if b["type"] == "product_list"
        for it in b["data"]["items"]
    }
    assert (
        whys["만블링 한우 등심 스테이크 (냉동), 200g, 2개"] == "4명 기준 약 600~800g — 이 상품(400g)이면 2개 필요해요"
    )
    assert (
        whys["만블링 한우 1++ 스테이크 (냉동), 150g, 1개"] == "4명 기준 약 600~800g — 이 상품(150g)이면 4~6개 필요해요"
    )
    assert whys["호주산 살치살 스테이크 (냉장)"].startswith("중량 표기가 없어 4명분이 되는지는")
