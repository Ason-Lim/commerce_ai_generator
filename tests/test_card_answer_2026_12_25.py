"""2026-12-25 사용자: 첫 화면 카드를 눌렀더니 답이 두 문장이거나 거절 — 아침 검사가 실제 답과 사진까지 본다."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from app.services.chat import blocks as B
from app.services.chat import first_read as fr
from tests.test_verify_trend_examples_2026_11_22 import _got, v

SHORT = ("참송이버섯은 물기만 살짝 털고 두툼하게 썰어 소금이나 버터를 곁들여 구우면 향이 잘 살아나요. 마늘, 파, 간장, 올리브오일 같은 재료와도 잘 어울려요.\n\n"
         "AI가 정리한 일반적인 설명이에요. 틀릴 수 있으니 중요한 것은 포장이나 판매처에서 확인해 주세요.")  # fmt: skip
GOODS = B.product_list([{"title": "복숭아향 사과 2kg", "price": 19900}])


def _ask(question, stage, *blocks):
    return v.answer_problems({"question": question}, {"stage": stage, "blocks": list(blocks)})


def test_todays_two_bad_answers_are_caught():
    assert _ask("참송이버섯 구워 먹는 법이랑 어울리는 재료 알려줘", "fr_explain", B.text(SHORT)) == ["답이 너무 짧음"]
    got = _ask("복숭아사과 요즘 시세 알려주고 상품도 추천해 줘", "fr_unknown_fact", B.text(fr.UNKNOWN))
    assert "답을 거절함" in got and "답에 시세 없음" in got and "답에 상품 없음" in got


def test_good_answers_pass():
    assert (
        _ask(
            "복숭아사과 요즘 시세 알려주고 상품도 추천해 줘", "shopping", B.text("**요즘 시세** KAMIS 소매 가격"), GOODS
        )
        == []
    )
    assert _ask("양갈비 추천해 줘", "shopping", B.notice("배송비는 확인할 수 없어요."), GOODS) == []
    assert _ask("귤 고르는 법 알려줘", "food", B.text("고르는 법이에요. " * 20)) == []
    assert _ask("어묵국 레시피 알려줘", "recipe", B.recipe_card({"title": "어묵국"})) == []
    assert _ask("어묵국 레시피 알려줘", "recipe", B.text("어떤 요리인가요?")) == ["답에 레시피 없음"]


@pytest.fixture
def run(tmp_path, monkeypatch):
    from app.services.trends import examples

    def go(cands, chat):
        rows = {
            slot: [
                {"slot": slot, "category": slot, "keyword": k, "question": f"{k} 추천해 줘", "kind": "product"}
                for k in ks
            ]
            for slot, ks in cands.items()
        }
        today = dt.date.today().isoformat()
        (tmp_path / f"trend_examples_candidates_{today}.json").write_text(
            json.dumps(rows, ensure_ascii=False), encoding="utf-8"
        )
        for name, val in (("ROOT", tmp_path), ("PAUSE", 0), ("_bind", lambda: None), ("ai_review", lambda item, got: None), ("ask_chat", chat),
                          ("search", lambda q: _got(q.split()[0], [f"국산 {q.split()[0]} 1kg", f"{q.split()[0]} 선물"]))):  # fmt: skip
            monkeypatch.setattr(v, name, val)
        monkeypatch.setattr(examples, "folder", lambda: tmp_path)
        assert v.main([]) == 0
        return [
            r["keyword"] for r in json.loads((tmp_path / f"trend_examples_{today}.json").read_text(encoding="utf-8"))
        ]

    return go


FINE = {"stage": "shopping", "blocks": [GOODS]}


def test_card_with_a_photo_comes_first_and_refused_card_is_replaced(run):
    cands = {
        "지금 오르는": ["쪽파", "참송이버섯"],
        "때·행사": ["족발", "보쌈"],
        "오늘의 생활": ["호빵"],
        "알뜰·발견": ["복숭아사과", "귤"],
    }

    def chat(q):
        return {"stage": "fr_unknown_fact", "blocks": [B.text(fr.UNKNOWN)]} if "복숭아사과" in q else FINE

    # 쪽파는 사진이 없어 참송이버섯, 족발·보쌈은 둘 다 없어 앞의 것, 복숭아사과는 거절이라 귤
    assert run(cands, chat) == ["참송이버섯", "족발", "호빵", "귤"]


def test_same_photo_is_not_used_twice(run):
    assert run({"가": ["사과"], "나": ["복숭아사과", "유자"], "다": ["귤"]}, lambda q: FINE) == ["사과", "유자", "귤"]


def test_broken_chat_does_not_empty_the_page(run):
    def chat(q):
        raise TimeoutError

    assert run({"가": ["사과"], "나": ["유자"], "다": ["귤"]}, chat) == ["사과", "유자", "귤"]
