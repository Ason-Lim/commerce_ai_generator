"""2026-12-18 시험 PDF '미확인 후보를 빼면 비교할 게 하나뿐이야?' + GPT 예시 대화 — 할인·가격 질문을 구매 판단으로."""

from __future__ import annotations

import pytest

from app.services.chat import price_talk as pt
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

MER = [
    dict(_cp("딸기 머랭 쿠키 1봉 60g", 6000, 801)),
    dict(_cp("딸기 머랭 2봉 세트", 8000, 802), is_free_shipping=True),
]


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, "딸기": MER, "머랭": MER})
    return World(sqlite_db)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("이 상품은 할인율이 큰데 정말 저렴한 편이야?", "worth"),
        ("30% 할인이라는데 싼 거 아니야?", "worth"),
        ("할인 전 가격은 모르겠어. 지금 표시된 값만 있어.", "shown_only"),
        ("평소보다 싼 거야?", "history"),
        ("쿠폰 쓰면 더 싸지 않아?", "coupon"),
        ("지금 살까, 할인할 때까지 기다릴까?", "wait"),
        ("그럼 할인하는지 알아보고 올게.", "hold"),
        ("100g당 가격보다 이번에 낼 돈이 중요해.", "pay_first"),
        ("배송비 모르는 건 따로 보여줘.", "ship_split"),
        ("미확인 후보를 빼면 비교할 게 하나뿐이야?", "few"),
        ("A는 6천 원, B는 8천 원이네. A가 낫지?", "told"),
        ("배송비까지 만 원이면 좋겠어.", "total_budget"),
        ("2만원 이하 사과", None),
    ],
)
def test_read(text, kind):
    assert pt.read(text) == kind


def test_told_parse():
    assert [(f["i"], f["kind"], f["won"]) for f in pt.told("내 화면에서는 A 배송비 3천 원이고, B는 무료야.")] == [
        (0, "ship", 3000),
        (1, "ship", 0),
    ]
    assert pt.told("A도 쿠폰 쓰면 7천 원이래.")[0]["kind"] == "coupon"
    assert pt.told_final("배송비까지 7천 원.") == 7000
    assert pt.counts("B는 두 봉지래.")[0]["count"] == 2
    assert pt.strip_discount("딸기 머랭 맛보고 싶은데 할인하는 거 있어?") == "딸기 머랭 맛보고 싶어"


def test_pdf_no_list_never_searches(w):
    for t in (
        "이 상품은 할인율이 큰데 정말 저렴한 편이야?",
        "할인 전 가격은 모르겠어. 지금 표시된 값만 있어.",
        "100g당 가격보다 이번에 낼 돈이 중요해.",
        "배송비 모르는 건 따로 보여줘.",
        "미확인 후보를 빼면 비교할 게 하나뿐이야?",
    ):
        r = w.ask(t)
        assert r["stage"].startswith("price_") and not r["queries"], t
    assert "싸다고 판단하기 어려워요" not in r["text"]


def test_gpt_seven_steps(w):
    r = w.ask("딸기 머랭 맛보고 싶은데 할인하는 거 있어?")
    assert "할인·쿠폰 정보는 저희가 받지 못해요" in r["text"] and r["queries"]
    r = w.ask("배송비까지 만 원이면 좋겠어.")
    assert r["stage"] == "price_total_budget" and "배송비까지 10,000원 이하" in r["text"]
    r = w.ask("A는 6천 원, B는 8천 원이네. A가 낫지?")
    assert "상품가만 보면 **A** 쪽이 2,000원 낮아요" in r["text"] and "총 6,000원" not in r["text"]
    r = w.ask("내 화면에서는 A 배송비 3천 원이고, B는 무료야.")
    assert "**B** 쪽이 1,000원 적어요" in r["text"]
    r = w.ask("B는 두 봉지래. 난 한 봉지만 먹어 보고 싶은데.")
    assert "처음 맛보기라면 **A** 쪽이 더 맞을 수 있어요" in r["text"]
    r = w.ask("A도 쿠폰 쓰면 7천 원이래.")
    assert "배송비까지 포함된 최종 금액인가요" in r["text"]
    r = w.ask("배송비까지 7천 원.")
    assert "**A** 쪽이 1,000원 적어요" in r["text"] and "최종 금액" in r["text"]


def test_ship_split_with_list(w):
    w.ask("딸기 머랭 추천해 줘")
    r = w.ask("배송비 모르는 건 따로 보여줘.")
    assert r["stage"] == "price_ship_split" and not r["queries"]
