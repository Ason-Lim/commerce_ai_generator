"""2026-12-07 GPT 검토 — 딸기 대화 누적 오류 (PDF 17쪽).

1) '100g당 가격으로 비교해서' 를 '100g 상품'으로 읽음 → 비교 단위는 사려는 양이 아니다
2) 머리말 '후보 8개' 와 '후보 5개 중 100g당 가장 저렴' 이 이어지지 않음 → 단가로 견준 범위
3) 금실 칸에 고른 옵션이 '설향 700g' 인 상품 → 옵션 품종 우선
4) '딸기 과육에 대해서 설명해줘' 에 바로 앞 상품 목록을 다시 붙임 → 답만 + 칩
5) 확인 답을 다시 보내면(시간 초과 뒤) 다른 길로 감 → 같은 요리로 이어 감
"""

from __future__ import annotations

import pytest

from app.services.chat import explain
from app.services.chat.service import ChatService, _head_line, _option_variety_ok
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

NAMES = ["설향", "금실", "킹스베리", "매향"]


@pytest.mark.parametrize(
    "ask,want",
    [
        ("딸기 용량이 제각각인데 100g당 가격으로 비교해서 추천해 줘", None),
        ("우유 100ml 기준 가격으로 골라 줘", None),
        ("딸기 1kg 100g당 가격 비교", 1000.0),
        ("딸기 500g 추천", 500.0),
    ],
)
def test_per_unit_is_not_an_amount(ask, want):
    got = explain.asked_amount(ask)
    assert (got or {}).get("value") == want


def test_head_line_says_which_candidates_were_unit_priced():
    cards = [
        {"key": str(i), "per100g": 2500 + i if i < 5 else None, "role": "value" if i == 0 else "alt"} for i in range(8)
    ]
    line = _head_line("딸기", 8, 4, {"picks": cards[:4], "others": cards[4:]})
    assert "전체 8개 중 중량이 확인된 5개를 상품가 기준 100g당 가격으로 견줬어요" in line
    plain = [dict(c, role="lowest") for c in cards]
    assert "중량이 확인된" not in _head_line("딸기", 8, 4, {"picks": plain[:4], "others": plain[4:]})


@pytest.mark.parametrize(
    "title,name,ok",
    [
        ("페이머스파머스 최상급 고당도 명품딸기 설향 금실 스마트팜 강릉, 1박스, 설향 700g", "금실", False),
        ("페이머스파머스 최상급 고당도 명품딸기 설향 금실 스마트팜 강릉, 1박스, 설향 700g", "설향", True),
        ("먼저 맛보는 금실딸기, 1박스, 500g", "금실", True),
        ("금실딸기 500g", "금실", True),
    ],
)
def test_option_variety(title, name, ok):
    assert _option_variety_ok(title, name, NAMES) is ok


class Tips:
    def __call__(self, text):
        return {"food": "딸기", "tips": ["과육은 수분이 많아 부드러운 편이에요", "무른 딸기는 잼으로 쓰기 좋아요"]}


def test_info_question_right_after_products_does_not_reprint_them(sqlite_db):
    items = [
        {
            "product_name": f"설향 딸기 {g}g",
            "price": p,
            "product_url": f"https://www.coupang.com/{g}",
            "is_coupang": True,
        }
        for g, p in ((500, 15900), (700, 17800), (250, 7990))
    ]
    shop = FakeShopping(items=items)
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str), food_tips=Tips())
    sid = svc.handle(None, message="딸기 추천해 줘")["session_id"]
    res = svc.handle(sid, message="딸기 과육에 대해서 설명해줘")
    assert res["stage"] == "food_info"
    assert not [b for b in res["blocks"] if b["type"] == "product_list"]
    chips = [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "딸기 상품 다시 보기" in chips
    again = svc.handle(sid, message="딸기 상품 다시 보기")
    assert [b for b in again["blocks"] if b["type"] == "product_list"]


def test_info_question_without_recent_products_still_shows_them(sqlite_db):
    items = [
        {
            "product_name": "설향 딸기 500g",
            "price": 15900,
            "product_url": "https://www.coupang.com/a",
            "is_coupang": True,
        }
    ]
    svc = ChatService(
        sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str), food_tips=Tips()
    )
    res = svc.handle(None, message="딸기 과육에 대해서 설명해줘")
    assert [b for b in res["blocks"] if b["type"] == "product_list"]


def test_wrap_dessert_variety_answer_leads_with_what_to_check(sqlite_db):
    from tests.services.chat.test_food_knowledge import Gen, md

    items = [
        {
            "product_name": "설향 딸기 500g",
            "price": 15900,
            "product_url": "https://www.coupang.com/a",
            "is_coupang": True,
        }
    ]
    svc = ChatService(
        sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str), food_tips=Gen()
    )
    text = md(svc.handle(None, message="인절미 딸기를 만들려고 하는데 어떤 품종의 딸기로 만들면 될까요?"))
    assert "**먼저 볼 것** 인절미처럼 통째로 떡에 감쌀 거라면" in text
    assert text.index("먼저 볼 것") < text.index("품종별 차이")


def test_why_others_were_not_picked(sqlite_db):
    """2026-12-07 사용자(해각포): 상품가가 더 낮은 다른 후보를 왜 추천하지 않았는지 머리말·카드에 쓴다."""
    items = [
        {"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
        for i, (t, p) in enumerate(
            [
                ("국내산 해각포(깐거) 150g 홍게다리살", 39500),
                ("홍게 해각포 50g", 17950),
                ("국내산 1등안주 해각포 1팩", 16000),
                ("구룡포 해각포 홍게 다리", 19000),
            ]
        )
    ]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="해각포 추천해 줘")
    text = "\n".join((str((b.get("data") or {}).get("md", "")) + "\n" + str((b.get("data") or {}).get("more", ""))) for b in res["blocks"] if isinstance(b.get("data"), dict))
    assert "**①·② 상품은** 상품명에 중량이 적혀 있어" in text and "**다른 후보 중 ③·④은** 중량 표기가 없어" in text   # 2026-12-08: 번호로
    others = [it for b in res["blocks"] if b["type"] == "product_list" for it in b["data"]["items"]][2:]
    whys = [w["text"] for it in others for w in it.get("why") or []]
    assert any(
        w.startswith("상품가는 1번보다 낮지만 상품명에 중량이 없어 같은 양 기준으로 값을 견줄 수 없었어요")
        for w in whys
    )


def test_other_products_leave_out_the_first_picks(sqlite_db):
    """2026-12-07 사용자: '다른 해각포 상품을 추천해 주세요' 에 처음 추천한 2개가 다시 1·2번에 나왔다."""
    items = [
        {"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
        for i, (t, p) in enumerate(
            [
                ("국내산 해각포(깐거) 150g 홍게다리살", 39500),
                ("홍게 해각포 50g", 17950),
                ("국내산 1등안주 해각포 1팩", 16000),
                ("구룡포 해각포 홍게 다리", 19000),
                ("동해산 말린홍게다리 마른안주", 19800),
            ]
        )
    ]
    shop = FakeShopping(items=items)
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    first = svc.handle(None, message="해각포 추천해 줘")
    lists = [b for b in first["blocks"] if b["type"] == "product_list"]
    first_picks = {it["title"] for it in lists[0]["data"]["items"]}
    calls = len(shop.calls)
    res = svc.handle(first["session_id"], message="다른 해각포 상품을 추천해 주세요")
    assert res["stage"] == "shopping_other" and len(shop.calls) == calls  # 새 검색 없음
    shown = [it["title"] for b in res["blocks"] if b["type"] == "product_list" for it in b["data"]["items"]]
    assert shown and not first_picks & set(shown)
    text = "\n".join((str((b.get("data") or {}).get("md", "")) + "\n" + str((b.get("data") or {}).get("more", ""))) for b in res["blocks"] if isinstance(b.get("data"), dict))
    assert (
        "앞서 추천한 2개" in text and "나머지 후보 2개 중에서 다시 골랐어요" in text
    )  # 상품명에 해각포가 없는 상품은 처음부터 빠짐


def test_variety_suitability_is_answered_not_searched(sqlite_db, monkeypatch):
    """2026-12-07 GPT 검토: 인절미 딸기 이야기 뒤 '금실, 장희 딸기가 적합한가요' 를 상품 검색('금실, 장희 딸기')으로 처리했다."""
    from app.services.ai import facts as facts_mod
    from tests.services.chat.test_food_knowledge import Gen

    fact = {
        "food": "딸기",
        "subject": "금실",
        "plain": "달고 단단하며, 저장성을 개선한 품종으로 소개돼요.",
        "evidence": None,
        "source_name": "경남일보 2025-11-30",
    }
    monkeypatch.setattr(facts_mod, "all_facts", lambda: [fact])

    items = [
        {
            "product_name": "설향 딸기 500g",
            "price": 15900,
            "product_url": "https://www.coupang.com/a",
            "is_coupang": True,
        }
    ]
    shop = FakeShopping(items=items)
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str), food_tips=Gen())
    sid = svc.handle(None, message="인절미 딸기에 사용하는 딸기 품종")["session_id"]
    calls = len(shop.calls)
    res = svc.handle(sid, message="금실, 장희 딸기가 적합한가요")
    assert res["stage"] == "food_suitability" and len(shop.calls) == calls
    text = "\n".join((str((b.get("data") or {}).get("md", "")) + "\n" + str((b.get("data") or {}).get("more", ""))) for b in res["blocks"] if isinstance(b.get("data"), dict))
    assert "금실 · 장희 — 딸기 인절미에 맞을까요?" in text and "모두 후보로 검토할 수 있어요" in text
    assert "- **금실**: 달고 단단하며" in text and "- **장희**: 아직 출처로 확인한 특징이 없어" in text
    chips = [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "금실 딸기 추천해줘" in chips and "장희 딸기 추천해줘" in chips


def test_compared_variety_is_not_a_mix():
    from app.services.chat import food_knowledge as fk

    assert fk.variety_mix("설향보다 맛있는 초고당도 장희 딸기", ["설향", "장희"]) is None
    assert (
        fk.variety_mix("고당도 하우스 설향,금실,죽향 딸기", ["설향", "금실", "죽향"])["detail"] == "설향 · 금실 · 죽향"
    )


@pytest.mark.parametrize(
    "title,weight",
    [
        ("논산 고당도 설향딸기 생딸기 산지직송 750g, 1세트, 설향딸기 가정용실속35구(750g)", 750.0),
        ("담양 킹스베리 딸기 특대과, 1박스, (10-11구)350g대과1팩", 350.0),
        ("계란 30구 1.8kg", None),
    ],
)
def test_fruit_piece_count_is_not_a_pack_count(title, weight):
    assert explain.parse_weight(title)["weight"] == weight


def test_count_need_is_kept_not_lost():
    """2026-12-07 GPT 검토: 레시피의 '생딸기 8개' 를 '필요량이 없어요' 라고 했다 · '생딸기' 와 상품명 '딸기' 는 같은 재료."""
    from app.services.recipe_chat import pack_fit

    kept, line = pack_fit.arrange(
        [{"title": "설향 딸기 500g", "key": "a"}],
        {"name": "생딸기", "amount": "8", "unit": "개", "display": "8개", "basis": "8개 분량"},
    )
    assert kept and "레시피에는 **8개**가 필요해요" in line and "과수·개수를 확인해 주세요" in line
    assert "필요량이 없어" not in line and "용량이 제목에 없는" not in line


def test_fruit_request_in_wrap_context_keeps_purpose(sqlite_db):
    items = [
        {
            "product_name": "설향 딸기 500g",
            "price": 15900,
            "product_url": "https://www.coupang.com/a",
            "is_coupang": True,
        }
    ]
    shop = FakeShopping(items=items)
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    sid = svc.handle(None, message="딸기를 감싼 인절미를 만들 거예요. 신 딸기는 싫어요")["session_id"]
    res = svc.handle(sid, message="딸기 추천해 줘")
    text = "\n".join((str((b.get("data") or {}).get("md", "")) + "\n" + str((b.get("data") or {}).get("more", ""))) for b in res["blocks"] if isinstance(b.get("data"), dict))
    assert "인절미 속에 넣을 딸기를 찾으시는 거죠" in text and "신맛이 적고 달콤한 딸기" in text
    assert [b for b in res["blocks"] if b["type"] == "product_list"]


def test_wrap_fruit_request_introduces_varieties_then_searches_them(sqlite_db, monkeypatch):
    """2026-12-07 (GPT 검토 다음 단계): 인절미용 딸기 — 확인된 품종(무른 품종 제외, 단맛 원하면 '달다' 먼저)을 소개하고 그 품종으로 찾는다."""
    from app.services.ai import facts as facts_mod

    monkeypatch.setattr(
        facts_mod,
        "all_facts",
        lambda: [
            {"food": "딸기", "subject": "설향", "plain": "과육은 조금 무른 편이에요", "source_name": "논문"},
            {"food": "딸기", "subject": "매향", "plain": "과육이 단단한 편이에요", "source_name": "논문"},
            {"food": "딸기", "subject": "금실", "plain": "달고 단단해요", "source_name": "경남일보"},
        ],
    )
    items = [
        {"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
        for i, (t, p) in enumerate([("금실 딸기 500g", 19000), ("매향 딸기 500g", 17000), ("설향 딸기 500g", 15000)])
    ]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    sid = svc.handle(None, message="딸기를 감싼 인절미를 만들 거예요. 신 딸기는 싫어요")["session_id"]
    res = svc.handle(sid, message="딸기 추천해 줘")
    text = "\n".join((str((b.get("data") or {}).get("md", "")) + "\n" + str((b.get("data") or {}).get("more", ""))) for b in res["blocks"] if isinstance(b.get("data"), dict))
    assert "인절미에 맞춰 먼저 볼 품종" in text and text.index("**금실**") < text.index("**매향**")
    assert "**설향**" not in text
    titles = [(b["data"].get("title") or "") for b in res["blocks"] if b["type"] == "product_list"]
    assert titles[:2] == ["금실 상품 1개", "매향 상품 1개"]


def test_dessert_fruit_search_puts_both_words_first(sqlite_db):
    """2026-12-07 GPT 검토: '인절미 딸기' 검색에 딸기설기·쑥 인절미·딸기 크레페 과자가 섞였다."""
    items = [
        {"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
        for i, (t, p) in enumerate(
            [
                ("딸기설기 떡 10개", 9900),
                ("딸기 크레페 과자 인절미맛 200g", 3500),
                ("쑥 인절미 500g", 8900),
                ("생딸기 인절미 6개입", 15900),
                ("딸기 인절미 찹쌀떡 8개", 14900),
            ]
        )
    ]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="인절미 딸기 추천해 줘")
    lists = [b for b in res["blocks"] if b["type"] == "product_list"]
    picks = [it["title"] for it in lists[0]["data"]["items"]]
    assert set(picks) <= {"생딸기 인절미 6개입", "딸기 인절미 찹쌀떡 8개"}
    whys = {
        it["title"]: " ".join(w["text"] for w in it.get("why") or []) for b in lists[1:] for it in b["data"]["items"]
    }
    assert "과자·스낵 표시" in whys.get("딸기 크레페 과자 인절미맛 200g", "")
    assert "'인절미' 표기가 없어요" in whys.get("딸기설기 떡 10개", "") and "'딸기' 표기가 없어요" in whys.get(
        "쑥 인절미 500g", ""
    )
