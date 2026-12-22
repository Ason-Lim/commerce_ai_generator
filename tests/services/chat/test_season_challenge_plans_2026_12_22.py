"""제철 답의 앞뒤 · 앞 답을 따지는 말 · 여러 계획 나누기 (2026-12-22 사용자 PDF '랍스터' · 측정 SCOPE)."""

from __future__ import annotations

import re

import pytest

from app.services.chat import challenge, followup, pick_say, plans, service, talk_more, wide_say
from app.services.chat import season_answer as sa
from tests.dialog_eval.regression.flows_1222e.shelf import LOBSTER
from tests.dialog_eval.world import World


def _md(r):
    return "\n".join(str((b.get("data") or {}).get("md") or "") for b in r["blocks"])


def _lists(r):
    return [b["data"] for b in r["blocks"] if b["type"] == "product_list"]


@pytest.fixture
def talk(sqlite_db, monkeypatch):
    monkeypatch.setattr(service, "_month_now", lambda: 12)
    monkeypatch.setattr(service, "_ym_now", lambda: "2026-12")
    w = World(sqlite_db)
    plain, calls = w.shop, []

    def shop(query, priority, session_id):
        calls.append(query)
        if "랍스터" in query:
            return {"items": [dict(i) for i in LOBSTER], "recommendation_path": "canonical_provider"}
        return plain(query, priority, session_id)

    w.s.shopping = shop

    def say(text):
        r = w.s.handle(w.sid, message=text)
        w.sid = r["session_id"]
        return r

    say.calls = calls
    return say


# ── 제철 ───────────────────────────────────────────────────────────────────────────
def test_lobster_season_is_not_one_answer():
    got = sa.conclusion("보통 5월부터 8월까지", 12, "랍스터")
    assert got["varies"] and "33·34구역" in got["legend"] and 12 in got["months"]
    assert "정할 수 없어요" in got["md"] and "제철이 아니에요" not in got["md"]
    assert sa.conclusion("가을~겨울", 12, "랍스터") == got  # AI 가 뭐라고 하든 확인한 자료로만
    assert "용량이 적혀" in sa.advice_md(None, False) and "마릿수가 적혀" in sa.advice_md(sa.guide("랍스터"), False)
    assert "varies" not in sa.conclusion("보통 5월부터 8월까지", 12, "복숭아")


def test_season_answer_comes_before_products(talk):
    r = talk("랍스터 제철이 언제야? 지금 사도 맛있어?")
    kinds = [b["type"] for b in r["blocks"]]
    head = "\n".join(str(b["data"].get("md") or "") for b in r["blocks"][: kinds.index("product_list")])
    for w in ("산지마다", "이런 때는 괜찮아요", "이런 때는 권하지 않아요", "고를 때 볼 순서", "캐나다 해양수산부"):
        assert w in head
    assert head.index("정할 수 없어요") < head.index("이런 때는 괜찮아요") < head.index("캐나다 해양수산부")


def test_one_letter_food_is_searched_by_name(talk):
    talk("굴 제철이 언제야?")
    assert talk.calls and all("제철" not in q and "언제" not in q for q in talk.calls)


def test_open_cards_have_no_number_gap(talk):
    seen = _lists(talk("랍스터 추천해 줘"))
    nos = [it["no"] for d in seen for it in d["items"]]
    assert nos == list(range(1, len(nos) + 1))
    assert "대용량" in seen[-1]["title"] and seen[-1]["collapsed"]  # 접은 칸이 맨 뒤


def test_month_fish_only_for_that_month():
    assert "굴과 숭어" in sa.fish_md("2026-12") and "제철이라고 적힌 것은 아니에요" in sa.fish_md("2026-12")
    assert "아직 없어요" in sa.fish_md("2027-01")


# ── 앞 답을 따지는 말 ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "say, stage, has",
    [
        ("제철이 아닌데 왜 랍스터를 추천했나요?", "challenge_season", "제철이라서 보여 드린 것은 아니에요"),
        ("제철 아니라고 했다가 왜 추천했어?", "challenge_season", "상품 3개"),
        ("캐나다산이라고만 돼 있고 지역은 몰라.", "challenge_region", "언제 잡았는지 모르기"),
        ("지금은 상품 말고 설명만 해줘.", "challenge_explain", "상품 없이"),
        ("제철로 확인된 다른 해산물도 비교해줘.", "challenge_other", "굴과 숭어"),
        ("배송비까지 싼 순서야?", "challenge_order", "상품값만 낮은 순서"),
        ("배송비 모른다면서 예산 안이라고 했잖아", "challenge_ship", "배송비를 모르는 상품: 2개"),
        ("원산지 확인 안 됐다면서 국내산 목록에 넣었네?", "challenge_origin", "상품명에 적힌 말만"),
    ],
)
def test_doubt_is_answered_without_search(talk, say, stage, has):
    talk("랍스터 제철이 언제야? 지금 사도 맛있어?")
    n = len(talk.calls)
    r = talk(say)
    assert r["stage"] == stage and has in _md(r), _md(r)
    assert not _lists(r) and len(talk.calls) == n


@pytest.mark.parametrize(
    "say", ["제철 과일 추천해 줘", "배송비 포함 3만 원 이하", "국내산으로만", "왜 추천했어?", "가격 낮은 순으로 보여줘"]
)
def test_plain_asks_are_not_doubt(say):
    ctx = {"season_ctx": {"food": "랍스터", "varies": True, "now": 12}}
    assert challenge.read(say, ctx, [{"title": "랍스터", "price": 1}]) is None


def test_why_recommended_is_not_why_none():
    assert not talk_more._WHY_NONE.search("제철이 아닌데 왜 안 나는 랍스터를 추천했나요?")
    assert talk_more._WHY_NONE.search("왜 상품이 없어?")


def test_missing_butter_is_admitted(talk):
    talk("오늘 저녁 둘이 스테이크. 집에 부채살 400g 있어.")
    r = talk("버터 없다는데 왜 버터를 쓰라고 해?")
    assert r["stage"] == "challenge_lack" and "버터가 없다고 하셨는데" in _md(r)
    assert "없는 것: 버터" in _md(talk("올리브유는 있어"))


# ── 가격순 ─────────────────────────────────────────────────────────────────────────
def test_price_order_keeps_bulk_apart(talk):
    talk("랍스터 추천해 줘")
    r = talk("가격 낮은 순으로")
    main, bulk = _lists(r)
    assert [i["price"] for i in main["items"]] == [21900, 32900, 38900]
    assert "결제 금액 순서는 아니에요" in main["note"] and "배송비 포함 확인된" not in main["note"]
    assert bulk["collapsed"] and "12kg" in bulk["items"][0]["title"]
    assert not _lists(talk("가격 낮은 순으로"))  # 이미 그 순서면 카드를 되풀이하지 않는다


def test_second_one_follows_the_screen(talk):
    talk("랍스터 추천해 줘")
    talk("가격 낮은 순으로")
    assert "캐나다산 활랍스터" in _md(talk("두 번째 거 살래"))
    talk("처음 조건으로")
    assert "활 랍스터 600g" in _md(talk("두 번째 거 살래"))


def test_only_live_ones_by_price(talk):
    talk("랍스터 추천해 줘")
    main = _lists(talk("활랍스터만 가격순으로."))[0]
    assert [i["price"] for i in main["items"]] == [32900, 38900]


def test_price_basis_is_not_mixed():
    a = {"key": "a", "rank": 1, "price": 10000, "total": 14000, "shipping_status": "confirmed"}
    b = {"key": "b", "rank": 2, "price": 12000}
    assert [c["key"] for c in followup.sort_view([b, a], "price")[0]] == ["a", "b"]
    assert "10,000원" in followup.price_line([a, b], [a, b])
    assert followup.with_ship([a]) and not followup.with_ship([a, b])


# ── 여러 계획 ───────────────────────────────────────────────────────────────────────
def test_three_plans_do_not_mix(talk):
    talk("오늘 저녁 둘이 파스타. 집에 면 200g 있고 버터는 없어.")
    r = talk("별개로 동호회 선물 30명, 전체 60만 원. 저녁 계획은 남겨둬.")
    assert r["stage"] == "plan_start" and "30명" in _md(r) and "저녁: 파스타, 2명" in _md(r)
    talk("회사 선물은 또 따로 50명, 총 250만 원. 동호회랑 섞지 마.")
    m = _md(talk("동호회만 32명으로 바꾸고 저녁으로 돌아가."))
    assert "18,750원" in m and "지금은 **저녁**" in m and "면 200g" in m and "50명" not in m
    m = _md(talk("이제 회사 계획만 확인할래."))
    assert "50명" in m and "250만원" in m and "면 200g" not in m and "32명" not in m
    n = len(talk.calls)
    r = talk("각 계획 인원·예산·미확인·선택상태만 나눠. 더 검색하지 말고.")
    dinner, club, firm = [x for x in _md(r).split("\n\n") if x.startswith("**")]
    assert "2명" in dinner and "예산: 정하지 않음" in dinner
    assert "32명" in club and "60만원" in club and "50명" in firm and "250만원" in firm
    assert len(talk.calls) == n


def test_each_name_keeps_its_own_number(talk):
    talk("동호회 선물 30명, 전체 60만 원")
    talk("별개로 회사 선물 50명, 총 250만 원")
    talk("또 따로 가족 모임 준비 6명")
    m = _md(talk("회사는 55명, 동호회는 32명으로 바꿔 줘"))
    club = next(x for x in m.split("**") if "32명" in x)
    assert "250만원" not in club and "55명" in m


@pytest.mark.parametrize(
    "said, say",
    [
        ("회사 간식 40명 준비해야 해", "음료는 따로 준비할 거야"),
        ("회사 간식 40명 준비해야 해", "회사에서 40명이 먹을 간식, 음료는 따로 준비할 거야"),
        ("", "회사 선물 50명, 총 250만 원 따로 봐 줘"),
    ],
)
def test_apart_is_not_always_a_new_plan(said, say):
    state = {"turns": [{"text": said}] if said else [], "buy_conds": {"people": 40} if said else {}}
    assert plans.read(say, state) is None


# ── 사이트에서 찾은 것 ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("say", ["3만 원대로", "3만 원 이하로", "3만 원대로요", "5만원 정도"])
def test_gift_budget_follow(say):
    assert wide_say.follow(say, {"kind": "gift", "want": {}}) is not None


def test_one_pick_compares_same_amount():
    cards = [
        {"key": "a", "title": "닭가슴살 100g", "price": 21010, "per100g": 21010},
        {"key": "b", "title": "닭가슴살 100g 20팩", "price": 32900, "per100g": 1645},
        {"key": "c", "title": "닭가슴살 모음", "price": 9900},
    ]
    md, best, _ = pick_say.one(cards, {"kind": "one"}, None)
    assert best["key"] == "b" and "견주지 못했어요" in md
    md, best, _ = pick_say.one([dict(c, per100g=None) for c in cards], {"kind": "one"}, None)
    assert best["key"] == "c" and "상품가가 가장 낮아요" in md
    assert not re.search(r"상품가이", md)


def test_one_pick_keeps_the_budget():
    cards = [
        {"key": "a", "title": "홍화씨유 300ml 3개", "price": 37600, "per100ml": 4178},
        {"key": "b", "title": "홍화씨오일 180ml", "price": 19800, "per100ml": 11000},
    ]
    assert pick_say.one(cards, {"kind": "one"}, None, 20000)[1]["key"] == "b"


def test_new_plan_also_does_the_ask(talk):
    talk("거래처 선물 50곳, 총 250만 원")
    m = _md(talk("별개로 부모님 선물 5만 원대로 추천해줘"))
    assert "**부모님** 계획을 따로" in m and "과일 세트" in m
    m = _md(talk("아까 거래처 선물은 50곳에서 60곳으로 늘려"))
    assert "60곳" in m and "250만원" in m
    m = _md(talk("이제 거래처만 볼게"))
    assert "받는 곳 60곳" in m and "- 인원" not in m


def test_season_with_buy_ask_is_season_first(talk):
    assert "지금 사셔도" not in _md(talk("복숭아 제철 언제야? 지금 사도 돼?"))
    assert talk("랍스터 제철 언제야? 지금 사도 돼?")["stage"] == "shopping"
