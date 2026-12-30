"""2026-11-21 — 추천 이유 점검 반영 (고객이 말한 양 · 도매 시세 등급 경고 · '다른 선택' 문구).

* 고객이 말한 양('사과 5kg')에 맞는 추천은 '말씀하신 5kg에 맞는 양이에요'를 단다 (근거 종류 you).
* 추천 후보에 그 양이 없으면 amount_miss 로 알리고, 화면·MCP 안내 문구를 만든다.
* 범위('3~5kg')·곱한 양('5kg 2박스')은 말한 그대로 옮기기 어려워 쓰지 않는다.
* 고르는 상품은 말한 양 반영 전과 같다. 고른 것 안에 그 양이 있으면 맨 앞에 둔다 (2026-12-30).
"""
from app.services.chat import explain
from app.services.public_price import kamis


def _card(title, price, **kw):
    return explain.enrich(dict({"title": title, "price": price, "mall": "쿠팡", "shipping_fee": None, "total": None}, **kw), {})


def _apples():
    return [_card("못난이 사과 2.5kg", 10800, rocket=True), _card("사과 1.5kg", 8980, rocket=True),
            _card("고당도 부사사과", 11900), _card("청송 부사 사과", 16800)]


def _order(got):
    return [c["key"] for c in got["picks"] + got["others"]]


def test_asked_amount_reads_single_amounts_only():
    assert explain.asked_amount("4인 가족 사과 5kg")["text"] == "5kg"
    assert explain.asked_amount("우유 2L")["field"] == "volume_ml"
    for ask in ("귤 3~5kg", "사과 5kg 2박스", "사과"):
        assert explain.asked_amount(ask) is None, ask
    assert explain.asked_amount("사과 5키로")["text"] == "5kg"       # 2026-12-30: '키로'도 말한 양으로 읽는다


def test_missing_amount_is_said_and_order_is_unchanged():
    got = explain.choose(_apples(), ask="4인 가족 사과 5kg")
    assert _order(got) == _order(explain.choose(_apples(), ask="4인 가족 사과"))
    miss = got["amount_miss"]
    assert miss == {"asked": "5kg", "nearest": "2.5kg", "in_others": 0}
    note = explain.amount_miss_note(miss)
    assert note.startswith("말씀하신 5kg 상품은 추천 후보에 없어요") and "2.5kg" in note


def test_matching_amount_gets_a_you_reason():
    cards = _apples() + [_card("부사 사과 5kg", 26000)]
    got = explain.choose(cards, ask="사과 5kg")
    assert got["amount_miss"] is None
    hit = [p for p in got["picks"] if p.get("weight_g") == 5000]
    assert hit and {"text": "말씀하신 5kg에 맞는 양이에요 (상품명 표기 기준)", "basis": "you"} in hit[0]["why"]
    assert all(len(p["why"]) <= 3 for p in got["picks"])


def test_matching_amount_comes_first_among_picks():
    cards = [_card("포기김치 5kg", 29900), _card("포기김치 3kg", 22900), _card("포기김치 10kg", 52000)]
    got = explain.choose(cards, ask="포기김치 3키로")
    assert got["picks"][0]["weight_g"] == 3000


def test_no_amount_asked_means_no_note():
    got = explain.choose(_apples(), ask="사과")
    assert got["amount_miss"] is None and explain.amount_miss_note(None) is None


def test_alt_reason_says_why_it_is_shown():
    # 2026-12-06 사용자 결정: 1위를 100g당으로 골랐으면 중량 모르는 상품은 추천 자리에 넣지 않고 '다른 후보'로만
    got = explain.choose(_apples(), ask="사과")
    assert not [p for p in got["picks"] if not p.get("weight_g")]
    assert {"고당도 부사사과", "청송 부사 사과"} <= {c["title"] for c in got["others"]}
    # 모두 중량을 모르면(100g당으로 고르지 못함) 예전처럼 남은 자리를 검색 순서로 채우고 이유를 밝힌다
    got = explain.choose([_card("고당도 부사사과", 11900), _card("청송 부사 사과", 16800), _card("꿀사과 한박스", 19800)], ask="사과")
    alts = [p for p in got["picks"] if p["role"] == "alt"]
    assert alts and all(p["why"][0]["text"].startswith("추가 검색 결과 · 중량 미확인") for p in alts)
    assert "상품명에 중량·용량 표기가 없어" in alts[0]["why"][0]["text"]


def test_wholesale_line_warns_about_grade_when_not_graded():
    base = {"cls": "도매", "item": "사과", "kinds": ["후지"], "measure": "g", "step": 100,
            "ref": 545, "own": 432, "pct": -21, "day": "2026-11-20"}
    loose = kamis.line(dict(base, graded=False))
    # 2026-12-08 GPT 검토: 품종·등급이 같다고 확인되지 않으면 할인율(21% 낮아요)을 쓰지 않고 값만 나란히
    assert "할인율로 견주지 않았어요" in loose and "21%" not in loose and "545원" in loose and "432원" in loose
    graded = kamis.line(dict(base, graded=True))
    assert "도매 시세" in graded and "품종·등급" not in graded and "소매가보다 낮게" not in graded   # 2026-12-08 단정 뺌
    short = kamis.line(dict(base, graded=False), compact=True)       # 대화 카드: 값만, 설명은 답에 한 번(UNGRADED_NOTE)
    assert short.endswith("432원") and "할인율" not in short and "할인율로 견주지 않고" in kamis.UNGRADED_NOTE
