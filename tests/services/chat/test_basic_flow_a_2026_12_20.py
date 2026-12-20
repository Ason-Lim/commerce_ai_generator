"""2026-12-20 시험 PDF 'A. 기본 연속 대화' — 조건 한 곳 · 화면 번호 일치 · 재료 상품 제외 · 아까와 비교 · 확인 안 된 부분.

시험에서 드러난 것:
- A4: '피스타치오 스프레드 … 두쫀쿠 두바이쫀득쿠키'(재료)를 쫀득쿠키 후보로 보였다.
- A4: 아래 요약의 ①~④가 화면 카드 번호와 달랐다 (A7 '왜 이걸 골랐어'도).
- A5: '없으면 없다고 해'에 판매처 무료배송 표시를 '결제 화면 확인 안 됨'으로 보고 후보가 없다고 했다.
- A6: '조건을 짧게 정리해 줘'에 예산만 말하고 맛 취향을 빠뜨렸다 ('예산은 예산 … 총액이어요').
- A8: 이미 보인 마카롱을 '다른 종류'로 또 냈다. A3: 보인 적 없는 형부떡볶이를 '뺀 것'이라고 했다.
- A9·A10: '아까 추천과 뭐가 달라?'·'지금 후보 중 확인 안 된 부분'을 식품 이름으로 되물었다.
"""

from __future__ import annotations

import re

import pytest

from app.services.chat import cond_say, search_gate
from app.services.chat import trend_snack as ts
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp


def _ship(name, price, item_id, fee):
    return dict(_cp(name, price, item_id), shipping_fee=fee)


def _f(name, reason, kind="shop"):
    return {"name": name, "search": name, "reason": reason, "kind": kind, "what": None}


FOODS = {
    "foods": [
        _f("창억떡", "네이버 식품 장보기 검색 순위 최근 2주 10위예요 (12월 19일까지)"),
        _f("형부떡볶이", "12월 19일까지 네이버 검색량이 평소의 약 4.2배예요", "surge"),
        _f("초콜릿", "12월 17일까지 네이버 검색량이 평소의 약 3.5배예요", "surge"),
        _f("두쫀쿠", "네이버 식품 장보기 검색 순위가 오르는 중이에요 (최근 2주 154위, 12월 19일까지)"),
        _f("마카롱", "네이버 식품 장보기 검색 순위가 오르는 중이에요 (최근 2주 245위, 12월 19일까지)"),
        _f("약과", "네이버 식품 장보기 검색 순위 최근 2주 30위예요 (12월 19일까지)"),
        _f("찹쌀떡", "네이버 식품 장보기 검색 순위 최근 2주 40위예요 (12월 19일까지)"),
    ]
}
PRODUCTS = {
    "창억떡": [
        _cp("창억떡 부드럽고 쫄깃한 호박인절미 (냉동)", 9810, 701),
        _ship("창억떡 호박인절미 500g", 15080, 702, 0),
    ],
    "형부떡볶이": [_cp("형부떡볶이 밀키트 2인분", 8900, 703)],
    "초콜릿": [
        _ship("달곰온 크리스마스 수입초콜릿 캔디 리본형 선물세트", 9600, 704, 0),
        _cp("밀카 오레오 밀크 초콜릿", 5900, 705),
    ],
    "두쫀쿠": [
        _ship("누피 피스타치오 스프레드 300g 두쫀쿠 두바이쫀득쿠키", 8900, 706, 0),
        _ship("두쫀쿠 쫀득 쿠키 2입", 7900, 707, 0),
    ],
    "마카롱": [_ship("달달지다 수제 마카롱 8구 세트", 14100, 708, 0)],
    "약과": [_ship("쫀득 찹쌀 약과 10입", 8800, 709, 0)],
}


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    world = World(sqlite_db)
    world.s.trend_snack_foods = lambda: FOODS
    return world


def _play(w, *says):
    out = []
    for say in says:
        r = w.ask(say)
        where = f"'{say}' → {r['stage']} {r['queries']}: {r['text'][:300]}"
        assert not any(search_gate.after(q) or q in ("추천", "지금 후보", "입맛") for q in r["queries"]), where
        assert "어떤 식품인지 알 수 없어" not in r["text"], where
        assert r["stage"] != "follow_unclear", where
        out.append(r)
    return out


def test_basic_flow_a(w):
    got = _play(
        w,
        "요즘 뜨는 간식 뭐 있어?",
        "인기보다 내 입맛에 맞는 게 중요해.",
        "달달하고 쫀득한 거. 너무 느끼한 건 싫어.",
        "배송비까지 만 원 안으로 찾아줘",
        "조건에 맞는 게 없으면 없다고 해",
        "내가 원하는 조건을 짧게 정리해 줘.",
        "왜 이걸 골랐어?",
        "다른 느낌으로도 보여줘.",
        "아까 추천과 뭐가 달라?",
        "지금 후보 중 내 조건이 확인 안 된 부분도 알",
    )
    a3, a4, a5, a6, a7, a8, a9, a10 = got[2:]
    # A3: 처음 목록에 없던 식품을 '뺀 것'이라고 하지 않는다
    if "형부떡볶이" not in got[0]["text"]:
        assert "형부떡볶이" not in a3["text"]
    # A4: 재료(스프레드)는 쫀득쿠키 후보가 아니다
    assert all("스프레드" not in i["title"] for i in a4["items"]), a4["items"]
    # A4: 요약의 번호 = 화면 번호 (맛이 다 확인된 후보만 '확인된 후보'에)
    titles = [i["title"] for i in a4["items"]]
    if m := re.search(r"확인된 후보: ([①-⑩ ]+)\.", a4["text"]):
        for ch in m.group(1).split():
            n = "①②③④⑤⑥⑦⑧⑨⑩".index(ch)
            t = titles[n]
            assert re.search(r"달|초코|쿠키|약과|꿀", t) and re.search(r"쫀득|쫄깃|떡|약과|찹쌀", t), (ch, t, titles)
    # A5: 판매처 무료배송 표시로 맞는 후보가 있으면 '없다'고 하지 않고, 결제 확인만 덧붙인다
    assert "결제 화면에서 총액까지 확인된 후보는 없어요" not in a5["text"]
    # A6: 조건 정리에 맛 취향·피함·예산·우선순위가 모두 — 문장 오류 없이
    for need in ("달콤", "쫀득", "느끼", "1만 원", "입맛"):
        assert need in a6["text"], a6["text"]
    assert "예산은 예산" not in a6["text"] and "이어요" not in a6["text"] and not a6["queries"]
    # A7: '왜 이걸 골랐어'의 ①은 화면의 ①
    first = a4["items"][0]["title"]
    assert first[:8] in a7["text"].split("②")[0], (first, a7["text"][:300])
    # A8: 이미 본 식품은 '다른 종류'로 다시 내지 않는다
    seen = {"창억떡", "초콜릿", "두쫀쿠", "마카롱"} & set(
        re.findall(r"창억떡|초콜릿|두쫀쿠|마카롱", a3["text"] + a4["text"])
    )
    other_part = a8["text"].split("그대로 둘게요.")[-1]
    assert a8["stage"] == "trend_snack_other" and not any(f"**{n}**" in other_part for n in seen), a8["text"]
    # A9: 방금 것은 종류 이름, 그 전은 상품 — 나눠 말한다 (검색 없음)
    assert a9["stage"] == "trend_snack_diff" and not a9["queries"] and "상품이 아니라" in a9["text"]
    # A10: 화면 번호대로 후보마다 확인 안 된 것
    assert a10["stage"] == "trend_snack_unsure" and not a10["queries"] and "①" in a10["text"]
    assert "느끼" in a10["text"]


def test_diff_between_card_lists(w):
    got = _play(w, "요즘 뜨는 간식 뭐 있어?", "배송비까지 만 원 안으로 찾아줘", "아까 추천이랑 지금 거 뭐가 달라?")
    assert got[2]["stage"] == "trend_snack_diff" and "아까" in got[2]["text"] and "지금" in got[2]["text"]
    assert "빠진 것" in got[2]["text"] or "새로 들어온 것" in got[2]["text"]


def test_first_list_has_nothing_to_compare(w):
    got = _play(w, "요즘 뜨는 간식 뭐 있어?", "아까 추천과 뭐가 달라?")
    assert got[1]["stage"] == "trend_snack_diff" and "비교할 이전 추천이 없어요" in got[1]["text"]


@pytest.mark.parametrize(
    "text,kind",
    [
        ("아까 추천과 뭐가 달라?", "diff"),
        ("처음 거랑 지금 거 차이가 뭐야", "diff"),
        ("지금 후보 중 내 조건이 확인 안 된 부분도 알려줘", "unsure"),
        ("모르는 부분만 따로 알려줘", "unsure"),
        ("내가 원하는 조건을 짧게 정리해 줘.", "summary"),
        ("하나만 골라줘", None),
        ("왜 이걸 골랐어?", None),
    ],
)
def test_talk_words(text, kind):
    assert ts.talk(text) == kind


def test_ingredient_titles():
    assert not ts.ready_title("누피 피스타치오 스프레드 300g 두쫀쿠 두바이쫀득쿠키", "두쫀쿠")
    assert not ts.ready_title("미니마카롱 600ml 씨리얼 초코 홈베이킹", "마카롱")
    assert ts.ready_title("피스타치오 스프레드 200g", "피스타치오스프레드")  # 그 식품 자체면 남긴다
    assert ts.ready_title("창억떡 호박인절미 500g", "창억떡")


def test_summary_sentence():
    md = ts.summary_md(
        {"want": ["sweet", "chewy"], "avoid": ["greasy"], "cap": 10_000, "taste_first": True, "sweet": True}
    )
    assert md.startswith("**달콤하고 쫀득한 간식**을 찾고 계세요.")
    assert "너무 느끼한 것은 피하고, 배송비까지 **1만 원 이하**예요." in md and "입맛을 우선" in md


def test_budget_only_one_line_grammar():
    state = {"buy_conds": {"budget": {"max": 10_000, "total": True}}}
    md = cond_say.one_line(state)
    assert "예산은 예산" not in md and "이어요" not in md
