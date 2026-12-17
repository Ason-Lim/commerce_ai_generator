"""2026-12-16 질문 카드 12개(원본 문구)를 실제 서버에 물어본 결과 — 맞음 0 · 일부 4 · 실패 8 을 고친다.

넓은 말은 품목을 먼저 제안 · 두 품목은 둘 다 · 못 지킨 조건은 말하기 · 앞말(용도·빼기)은 유지 · 500g+500g(총1kg)은 1kg.
"""

from __future__ import annotations

import datetime as dt
import re

import pytest

from app.services.chat import shop_ask as sa
from app.services.chat.explain import parse_weight, weight_note
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp, md, titles

DEC = dt.date(2026, 12, 16)


@pytest.fixture(autouse=True)
def december(monkeypatch):
    monkeypatch.setattr("app.services.chat.service._month_now", lambda: 12)
    real = sa.broad
    monkeypatch.setattr(sa, "broad", lambda t, today=None: real(t, today or DEC))


class Anything(ByQuery):
    """표에 없는 말은 0건이 아니라 관계없는 상품 — 쿠팡처럼."""

    def __call__(self, query, priority, session_id):
        self.calls.append(query)
        return {
            "items": list(self.table.get(query, [_cp("콜라 1.5L", 2000, 999)])),
            "recommendation_path": "canonical_provider",
        }


def svc(db, table, kw=None):
    shop = Anything(table)
    return ChatService(
        db,
        shopping=shop,
        recipe_chat=RecipeChat(statement_factory=str),
        keyword_extractor=(lambda t: {"keyword": kw}) if kw else None,
    ), shop


def chips(res):
    return [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]


# ── A-0: 100g당 값 ──────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "title,weight,kind",
    [
        ("[직접발골] 국내산 한돈 1등급이상 삼겹살 스킨포장 냉장 구이용 500g+500g(총1kg)", 1000, "multiplied"),
        ("무료배송 추가할인 삼겹살 500g+500g (총 1kg)", 1000, "multiplied"),
        ("불고기 1kg+500g 총 1.5kg", 1500, "multiplied"),
        (
            "+특별할인+ 국내산 냉장 한돈 오겹살 500g+500g (구이용) (총1kg), 2개",
            None,
            "count_unclear",
        ),  # 1kg 인지 2kg 인지 모름
        ("대방어 400g 사면 100g 추가증정! 총 500g", 400, "bonus_paid"),  # 12-06 결정 그대로
        ("삼겹살 500g+500g 증정 (총1kg)", 500, "bonus_paid"),
        ("사과 3kg+1kg", None, "bonus"),
    ],
)
def test_split_pack_total(title, weight, kind):
    got = parse_weight(title)
    assert (got["weight"], got["kind"]) == (weight, kind)


def test_split_pack_card_price(sqlite_db):
    s, _ = svc(
        sqlite_db,
        {
            "한돈 삼겹살": [
                _cp("국내산 한돈 삼겹살 구이용 500g+500g(총1kg)", 26900, 1),
                _cp("한돈 삼겹살 600g", 18000, 2),
            ]
        },
    )
    res = s.handle(None, message="한돈 삼겹살 추천")
    card = next(
        i for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"] if "500g+500g" in i["title"]
    )
    assert card["per100g"] == 2690 and weight_note(card["title"]) is None


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text,group",
    [
        ("오늘 저녁 가족 반찬, 제철 국내산 식재료로 추천해 줘", "반찬"),
        ("5만 원대 연말 감사 선물, 실패 없는 지역 특산물 골라줘", "특산물"),
        ("자취생도 남김없이 먹는 소포장 제철 과일 추천해 줘", "과일"),
        ("에어프라이어 10분 컷! 요즘 핫한 지역 별미 간식 뭐야?", "에어간식"),
        ("손질 끝! 퇴근 후 10분 만에 끓이는 제철 국거리 추천", "국거리"),
        ("아이 간식으로 좋은 국내산 무농약 겨울 간식 골라줘", "간식"),
        ("주말 외식 대신 집에서 즐기는 산지직송 해산물 밀키트는?", "밀키트"),
        ("겨울철 기력 보충에 좋은 제철 수산물 보양식 추천해 줘", "수산물"),
        ("당도 높고 식감 부드러운 제철 과일 선물용으로 찾아줘", "과일"),
        ("부모님 드실 부드럽고 단 과일 추천해 주세요", "과일"),
        ("혼자 먹기 좋은 소포장 제철 과일 추천해줘", "과일"),
    ],
)
def test_broad_reads_cards_and_paraphrases(text, group):
    assert sa.broad(text)["group"] == group


@pytest.mark.parametrize(
    "text",
    [
        "과일 칼 추천해줘",
        "냉동 과일 추천",
        "과일잼 추천",
        "밑반찬 추천해줘",
        "소고기 국거리 추천",
        "방울토마토 추천해줘",
        "아이 간식 추천해줘",
        "제철 과일 보관법",
        "봉화 특산물",
        "겨울 제철 회",
        "과일 왜 비싸?",
        "100g당 가성비 제일 좋은 국내산 한돈 구이용 찾아줘",
    ],
)
def test_broad_leaves_others(text):
    assert sa.broad(text) is None


@pytest.mark.parametrize(
    "text,pair",
    [
        ("겨울 제주 귤, 조생귤 vs 한라봉 당도랑 식감 비교해 줘", ("조생귤", "한라봉")),
        ("품격 있는 연말 선물, 산지직송 한우·과일 세트 비교해 줘", ("한우 선물세트", "과일 선물세트")),
        ("사과랑 배 비교해줘", ("사과", "배")),
        ("사과와 배 비교해줘", ("사과", "배")),
        ("삼겹살이랑 목살 100g당 비교해줘", ("삼겹살", "목살")),
        ("가격이랑 배송 비교해줘", None),
        ("한라봉 추천해줘", None),
        ("굴 상품 비교", None),
        ("1번이랑 2번 비교해줘", None),
    ],
)
def test_two(text, pair):
    assert sa.two(text) == pair


def test_who_and_compare_n():
    assert sa.who_only("40대 주부인데 가족이랑 먹을 거야") == "가족"
    assert sa.who_only("부모님 드릴 거예요") == "부모님"
    for t in ("가족 감귤 추천", "4명이 먹어요", "남편이 딸기를 좋아해", "부모님 선물 추천"):
        assert sa.who_only(t) is None
    assert sa.compare_n("2~3개 비교해 줘") == 3 and sa.compare_n("두 개만 비교해줘") == 2
    assert sa.compare_n("사과 2개 비교") is None


def test_table_is_clean():
    for r in sa._rows():
        re.compile(r["must"])
        assert re.search(r["must"], r["query"]), r
        assert not re.search(r"\d+\s*원|효능|면역|몸에\s*좋|가장\s*맛", r["note"]), r
        assert not r["months"] or r["source"], r  # 철을 말하면 출처가 있어야


# ── 답 ──────────────────────────────────────────────────────────────────────────────────
def test_no_pesticide_snack_never_recommends_plain(sqlite_db):
    s, shop = svc(
        sqlite_db,
        {
            "무농약 감귤": [
                _cp("일반 제주 감귤 3kg", 9000, 1),
                _cp("무농약 제주 감귤 3kg", 15000, 2),
                _cp("무농약 감귤 주스 1L", 8000, 3),
            ],
            "무농약 딸기": [_cp("설향 딸기 500g", 9000, 4)],
            "무농약 고구마": [],
        },
        kw="국내산",
    )
    res = s.handle(None, message="아이 간식으로 좋은 국내산 무농약 겨울 간식 골라줘")
    assert res["stage"] == "shop_broad" and shop.calls == ["무농약 감귤", "무농약 딸기", "무농약 고구마"]
    # 12-16 저녁 결정: '제주'만으로 국내산이라고 보지 않는다 — 추천이 아니라 원산지 확인 필요
    assert titles(res) == [] and "원산지 미확인 상품 보기" in chips(res)
    res = s.handle(res["session_id"], message="원산지 미확인 상품 보기")
    assert titles(res) == ["무농약 제주 감귤 3kg"]
    res = s.handle(None, message="아이 간식으로 좋은 국내산 무농약 겨울 간식 골라줘")
    assert "'무농약' 표기가 있는 상품을 찾지 못했어요" in md(res)


def test_budget_gift_and_small(sqlite_db):
    s, _ = svc(
        sqlite_db,
        {
            "나주 배 선물세트": [_cp("나주 배 선물세트 5kg", 39000, 1), _cp("나주배 선물세트 7.5kg", 55000, 2)],
            "영광 굴비 선물세트": [_cp("영광 굴비 선물세트 10미", 120000, 3)],
        },
    )
    res = s.handle(None, message="5만 원대 연말 감사 선물, 실패 없는 지역 특산물 골라줘")
    assert titles(res) == ["나주배 선물세트 7.5kg"] and "**영광 굴비** — 5만원대 상품을 찾지 못했어요" in md(res)
    s, _ = svc(
        sqlite_db,
        {"감귤": [_cp("제주 감귤 5kg", 15900, 1), _cp("제주 감귤 1.5kg", 8900, 2), _cp("감귤 로얄과", 7000, 3)]},
    )
    res = s.handle(None, message="자취생도 남김없이 먹는 소포장 제철 과일 추천해 줘")
    assert titles(res) == ["제주 감귤 1.5kg"]


def test_health_words_are_not_promised(sqlite_db):
    s, _ = svc(sqlite_db, {"생굴": [_cp("통영 생굴 1kg", 15000, 1), _cp("굴소스 500g", 4000, 2)]})
    res = s.handle(None, message="겨울철 기력 보충에 좋은 제철 수산물 보양식 추천해 줘")
    assert titles(res) == ["통영 생굴 1kg"] and "건강 효과는 말씀드리지 않아요" in md(res)


def test_nothing_matches_says_so(sqlite_db):
    s, _ = svc(sqlite_db, {})
    res = s.handle(None, message="무농약 과일 추천해줘")
    assert titles(res) == [] and "조건에 맞지 않는 상품을 추천으로 보여 드리지는 않았어요" in md(res)


def test_two_items_both_shown(sqlite_db):
    s, shop = svc(
        sqlite_db,
        {"조생귤": [_cp("제주 조생 감귤 5kg", 15000, 1)], "한라봉": [_cp("제주 한라봉 3kg", 24000, 2)]},
        kw="조생귤",
    )
    res = s.handle(None, message="겨울 제주 귤, 조생귤 vs 한라봉 당도랑 식감 비교해 줘")
    assert shop.calls == ["조생귤", "한라봉"] and titles(res) == ["제주 조생 감귤 5kg", "제주 한라봉 3kg"]
    text = md(res)
    assert "100g당 300원" in text and "100g당 800원" in text and "나오는 때 1~3월 (아직" in text and "브릭스" in text


def test_hanwoo_and_fruit_sets(sqlite_db):
    s, _ = svc(
        sqlite_db,
        {
            "한우 선물세트": [_cp("한우 선물세트 1kg", 99000, 1)],
            "과일 선물세트": [_cp("사과 배 선물세트 5kg", 45000, 2)],
        },
    )
    res = s.handle(None, message="품격 있는 연말 선물, 산지직송 한우·과일 세트 비교해 줘")
    assert len(titles(res)) == 2 and "100g당" not in md(res).split("광고")[0] and "서로 다른 종류" in md(res)


def test_attr_missing_is_said_in_plain_search(sqlite_db):
    s, shop = svc(
        sqlite_db,
        {"딸기": [_cp("설향 딸기 500g", 9000, 1)], "무농약 딸기": [_cp("설향 딸기 1kg", 15000, 2)]},
        kw="딸기",
    )
    res = s.handle(None, message="우리 애가 무척 좋아하는 무농약 딸기 추천해 주세요")
    assert "**무농약** 표기가 있는 상품을 찾지 못했어요" in md(res) and "무농약 딸기" in shop.calls


def test_attr_is_put_back_into_search(sqlite_db):
    s, _ = svc(
        sqlite_db,
        {"딸기": [_cp("설향 딸기 500g", 9000, 1)], "무농약 딸기": [_cp("무농약 설향 딸기 500g", 15000, 2)]},
        kw="딸기",
    )
    res = s.handle(None, message="우리 애가 무척 좋아하는 무농약 딸기 추천해 주세요")
    assert "무농약 설향 딸기 500g" in titles(res) and "표기가 있는 상품을 찾지 못했어요" not in md(res)


def test_beef_soup_has_no_bean_sprouts(sqlite_db):
    items = [
        _cp("국거리 콩나물 300g", 1500, 1),
        _cp("한우 국거리 300g", 14000, 2),
        _cp("호주산 소고기 국거리 500g", 12000, 3),
    ]
    s, _ = svc(sqlite_db, {"국거리": items, "국거리 소고기": items, "손질된 국거리 소고기": items}, kw="국거리")
    res = s.handle(None, message="손질된 국거리 소고기 추천해 주세요")
    assert titles(res) and not any("콩나물" in t for t in titles(res))


# ── 앞말을 잇기 ('생딸기 인절미 → 단맛·잼 빼기 → 가족 → 2~3개 비교') ────────────────────────────
def test_strawberry_conditions_survive(sqlite_db):
    berry = [
        _cp("설향 딸기 500g", 9000, 1),
        _cp("금실 딸기 500g", 12000, 2),
        _cp("딸기 1kg 특", 17000, 3),
        _cp("죽향 딸기 500g", 14000, 4),
    ]

    class Berry(ByQuery):
        def __call__(self, query, priority, session_id):
            self.calls.append(query)
            hit = [i for i in berry if query.split()[0] in i["product_name"]]
            return {
                "items": hit or (berry if "딸기" in query else [_cp("가족 감귤 랜덤과 5kg", 9000, 9)]),
                "recommendation_path": "x",
            }

    shop = Berry({})
    s = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    r1 = s.handle(None, message="생딸기 인절미에 넣을 딸기 추천해 줘")
    sid = r1["session_id"]
    assert "인절미" in md(r1)
    r2 = s.handle(sid, message="단맛이 좋은 걸로, 잼은 빼고")
    assert "잼" in md(r2) and "뺄게요" in md(r2) and "단맛" in md(r2)
    n = len(shop.calls)
    r3 = s.handle(sid, message="40대 주부인데 가족이랑 먹을 거야")
    assert r3["stage"] == "shop_who" and "딸기" in md(r3) and len(shop.calls) == n
    cond = next(b for b in r3["blocks"] if b["type"] == "conditions")["data"]["items"]
    assert any("인절미" in c for c in cond) and any("잼" in c and "빼기" in c for c in cond)
    r4 = s.handle(sid, message="2~3개 비교해 줘")
    table = next(b for b in r4["blocks"] if b["type"] == "product_compare")["data"]
    assert len(table["rows"]) == 3 and all("딸기" in r["title"] for r in table["rows"]) and len(shop.calls) == n


def test_who_without_context_goes_usual(sqlite_db):
    s, _ = svc(sqlite_db, {})
    assert s.handle(None, message="가족이랑 먹을 거예요")["stage"] != "shop_who"


def test_followups_after_broad_stay_in_shown(sqlite_db):
    s, shop = svc(
        sqlite_db,
        {
            "감귤": [_cp("제주 감귤 5kg", 15900, 1)],
            "딸기": [_cp("설향 딸기 500g", 8900, 2)],
            "황금향": [_cp("제주 황금향 3kg", 29000, 3)],
        },
    )
    r1 = s.handle(None, message="제철 과일 추천해 줘")
    n = len(shop.calls)
    r2 = s.handle(r1["session_id"], message="2~3개 비교해 줘")
    rows = next(b for b in r2["blocks"] if b["type"] == "product_compare")["data"]["rows"]
    assert {r["title"][:5] for r in rows} == {"제주 감귤", "설향 딸기", "제주 황금"} and len(shop.calls) == n
    r3 = s.handle(r1["session_id"], message="싼 순으로")
    assert titles(r3)[0] == "설향 딸기 500g" and len(shop.calls) == n


def test_hot_question_still_hot():
    from app.services.chat import hot

    assert hot.is_hot_request("요즘 유행하는 과일 뭐야") is not None


@pytest.mark.parametrize(
    "more,want",
    [
        ("3만원 이하요", ["제주 감귤 5kg", "설향 딸기 500g", "제주 황금향 3kg"]),
        ("1kg으로", ["설향 딸기 500g"]),
        ("소포장으로", ["설향 딸기 500g"]),
        ("1만원 이하", ["설향 딸기 500g"]),
    ],
)
def test_condition_added_after_broad(sqlite_db, more, want):
    s, _ = svc(
        sqlite_db,
        {
            "감귤": [_cp("제주 감귤 5kg", 15900, 1)],
            "딸기": [_cp("설향 딸기 500g", 8900, 2)],
            "황금향": [_cp("제주 황금향 3kg", 29000, 3)],
        },
    )
    r1 = s.handle(None, message="제철 과일 추천해 줘")
    r2 = s.handle(r1["session_id"], message=more)
    assert r2["stage"] == "shop_broad" and titles(r2) == want


def test_conditions_stack(sqlite_db):
    s, _ = svc(
        sqlite_db,
        {
            "감귤": [_cp("제주 감귤 5kg", 15900, 1), _cp("감귤 1kg", 12000, 4)],
            "딸기": [_cp("설향 딸기 500g", 8900, 2)],
            "황금향": [],
        },
    )
    sid = s.handle(None, message="제철 과일 추천해 줘")["session_id"]
    assert titles(s.handle(sid, message="1kg으로")) == ["감귤 1kg", "설향 딸기 500g"]
    assert titles(s.handle(sid, message="1만원 이하요")) == ["설향 딸기 500g"]
    assert s.handle(sid, message="딸기 추천해 줘")["stage"] == "shopping"


def test_family_side_dish_skips_baby_food(sqlite_db):
    """실제 서버(12-16): '가족 반찬' 대구에 이유식용 다진 대구가 먼저 나왔다."""
    cod = [_cp("베베프레시 다짐 대구살 4개입 (냉동)", 10800, 1), _cp("국내산 순살 대구살 500g", 12000, 2)]
    s, _ = svc(sqlite_db, {"국내산 시금치": [], "국내산 대구살": cod, "국내산 브로콜리": []})
    assert titles(s.handle(None, message="오늘 저녁 가족 반찬, 제철 국내산 식재료로 추천해 줘")) == ["국내산 순살 대구살 500g"]


def test_air_fryer_potato_is_frozen_fries(sqlite_db):
    fries = [_cp("국내산 깐감자 2kg", 11800, 1), _cp("곰곰 스트레이트컷 감자튀김(냉동)", 5130, 2)]
    s, shop = svc(sqlite_db, {"고구마": [], "생밤": [], "냉동 감자튀김": fries})
    assert titles(s.handle(None, message="에어프라이어 10분 컷! 요즘 핫한 지역 별미 간식 뭐야?")) == ["곰곰 스트레이트컷 감자튀김(냉동)"]


def test_domestic_side_dish_only_domestic(sqlite_db):
    """실제 서버(12-16 17:33): '제철 국내산 가족 반찬'에 남방대구가 맨 앞에 나왔다. 원산지 미확인은 따로 (12-16 저녁 결정)."""
    cod = [_cp("다미원 남방대구 스테이크용 (냉동)", 9800, 1), _cp("순살 민대구살 (냉동)", 12000, 2), _cp("국내산 대구살 500g", 15000, 3)]
    s, _ = svc(sqlite_db, {"국내산 시금치": [], "국내산 대구살": cod, "국내산 브로콜리": []})
    r = s.handle(None, message="오늘 저녁 가족 반찬, 제철 국내산 식재료로 추천해 줘")
    lists = [(b["data"].get("title") or "", [i["title"] for i in b["data"]["items"]]) for b in r["blocks"] if b["type"] == "product_list"]
    assert lists == [("", ["국내산 대구살 500g"]), ("원산지 확인 필요 1개", ["순살 민대구살 (냉동)"])]
