"""해물파전 부침가루 · 바삭하게 굽는 팁 (2026-12-10 사용자 PDF · GPT 검토)."""

from __future__ import annotations

import json

from app.services.chat import cooking_tip as T, product_kind as pk

CTX = {"dish": "파전"}


def flat(x):
    return json.dumps(x, ensure_ascii=False)


def test_buchim_kinds():
    assert pk.classify_buchim("베트남 미코 봇반세오 부침가루 라이스 팬케이크 믹스 Bot Banh Xeo, 500g") == "other_dish"
    assert pk.classify_buchim("백설 부침가루") == "plain"
    assert pk.classify_buchim("찹쌀감자부침가루, 1개, 800g") == "variant"
    assert pk.classify_buchim("자연주의 메밀부침가루, 500g") == "variant"
    assert pk.classify_buchim("오뚜기 오코노미야끼 믹스") == "other_dish"
    assert pk.classify_buchim("냉동 해물파전 2장") == "finished"
    assert pk.buchim_request("부침가루, 비 오는 날 집에서 해물파전 부치려는데 괜찮은 거 추천해 줘")
    assert not pk.buchim_request("메밀 부침가루 추천")


def test_buchim_split_note():
    cards = [
        {"title": t}
        for t in (
            "봇반세오 부침가루 500g",
            "백설 부침가루 1kg",
            "찹쌀감자부침가루 800g",
            "메밀부침가루 500g",
            "오뚜기 부침가루 1kg",
        )
    ]
    g = pk.split_buchim(cards)
    assert [c["title"] for c in g["keep"]] == ["백설 부침가루 1kg", "오뚜기 부침가루 1kg"]
    n = pk.note_buchim(g)
    assert "일반 부침가루끼리만" in n and "파전용으로 확인된 상품이 아니라" in n and "다른 스타일로 만들어 보기" in n and "메밀 부침가루" in n


def test_tip_answers_short_without_search_or_purchase():
    d = T.detect("파전을 과자처럼 빠삭하게 구울 수 있는 팁을 주세요.")
    assert d["kind"] == "tip"
    blocks, cond = T.answer(d)
    s = flat(blocks)
    for w in ("얇게", "예열", "포개지 말고", "처음부터 눅눅한가요"):
        assert w in s
    assert "튀김가루" not in s and "product_list" not in s and cond == {}


def test_not_tip_when_buying():
    assert T.detect("해물파전용 부침가루 추천해 줘") is None
    assert T.detect("굴전 만드는 법") is None


def test_followups_need_previous_tip():
    assert T.detect("겉은 바삭한데 가운데가 축축해") is None  # 앞 차례가 조리 팁이 아니면 받지 않음
    assert T.detect("겉은 바삭한데 가운데가 축축해", CTX)["code"] == "soggy_center"
    assert T.detect("구울 때는 바삭한데 접시에 놓으면 눅눅해", CTX)["code"] == "soggy_after"
    assert T.detect("뒤집을 때 자꾸 찢어져", CTX)["code"] == "tear"
    assert T.detect("프라이팬이 작은데 큰 파전 만들 수 있어?")["kind"] == "small_pan"


def test_mix_question_no_ratio_no_state_change():
    d = T.detect("튀김가루 섞으면 돼?", CTX)
    blocks, cond = T.answer(d, {})
    s = flat(blocks)
    assert "비율을 정하지는 않을게요" in s and "바꾼 것으로 처리하지도 않았어요" in s and cond == {}
    blocks, cond = T.answer(T.detect("아니, 부침가루만으로 할래", CTX), cond)
    assert cond.get("flour_only")
    assert "넣지 않는 쪽" in flat(T.answer(T.detect("튀김가루 섞으면 돼?", CTX), cond)[0])


def test_oil_constraint_conflict_and_relax():
    blocks, cond = T.answer(T.detect("기름은 거의 안 쓰고 엄청 바삭했으면 좋겠어", CTX), {})
    assert cond == {"low_oil": True} and "약속드리지는 못해요" in flat(blocks)
    blocks, cond = T.answer(T.detect("기름 조금 더 써도 돼", CTX), cond)
    assert cond == {} and "다른 조건은 그대로" in flat(blocks)


def test_keep_flour_no_purchase():
    blocks, cond = T.answer(T.detect("가루는 지금 있는 걸 쓸 거야", CTX), {})
    assert cond == {"keep_flour": True} and "사지 않고" in flat(blocks)


def test_service_route_keeps_items_and_no_search():
    from app.services.chat import service as S

    svc = S.ChatService.__new__(S.ChatService)
    got = {}
    svc._try_commit = lambda sid, state, rev, persist: got.update(state=state)
    items = [{"rank": 1, "title": "백설 부침가루", "mall": "쿠팡", "key": "k1"}]
    state = {"mode": "shopping", "last_items": items, "turns": [{"text": "부침가루", "stage": "shopping"}]}
    d = T.detect("파전을 과자처럼 빠삭하게 구울 수 있는 팁을 주세요.")
    out = svc._cooking_tip_turn("sid", "파전 팁", d, state, 0, True)
    assert out["stage"] == "cooking_tip"
    st = got["state"]
    assert st["last_items"] == items and st["mode"] == "shopping" and st["cook_tip"]["dish"] == "파전"
    assert st["turns"][-1]["stage"] == "cooking_tip"


# ── 대화 (PDF 그대로) ────────────────────────────────────────────────────────
PDF = [
    "베트남 미코 봇반세오 부침가루 라이스 팬케이크 믹스 Bot Banh Xeo Huong Xua MIKKO worldfood, 1개, 500g",
    "백설 부침가루, 1kg",
    "찹쌀감자부침가루, 1개, 800g",
    "자연주의 메밀부침가루, 500g, 1개",
    "오뚜기 부침가루, 1kg",
    "청정원 부침가루, 1kg",
]


def _items():
    return [
        {
            "product_name": t,
            "price": 4870 + i * 900,
            "product_url": f"https://shop.example.com/{i}",
            "platform_name": "coupang",
            "category": "부침가루",
        }
        for i, t in enumerate(PDF)
    ]


def test_chat_buchim_then_tip(make_service, shopping):
    shopping.items = _items()
    svc = make_service()
    res = svc.handle(None, message="부침가루, 비 오는 날 집에서 해물파전 부치려는데 괜찮은 거 추천해 줘")
    lists = flat([b for b in res["blocks"] if b.get("type") == "product_list" and not (b["data"].get("title") or "").startswith("다른 스타일")])
    body = flat(res["blocks"])
    assert "반세오" not in lists and "메밀" not in lists and "찹쌀감자" not in lists
    assert "일반 부침가루끼리만" in body
    n = len(shopping.calls)
    res2 = svc.handle(res["session_id"], message="파전을 과자처럼 빠삭하게 구울 수 있는 팁을 주세요.")
    assert res2["stage"] == "cooking_tip" and len(shopping.calls) == n  # 상품 검색 다시 안 함
    res3 = svc.handle(res["session_id"], message="겉은 바삭한데 가운데가 축축해")
    assert res3["stage"] == "cooking_tip" and "작고 얇게" in flat(res3["blocks"])
    res4 = svc.handle(res["session_id"], message="2번 살래")  # 보여 준 상품은 그대로 짚힌다
    assert res4["stage"] == "product_ref"


def test_correction_sentence_excludes_shown_kind(make_service, shopping):
    from app.services.chat import followup as fu

    assert fu.parse("이건 반쎄오 가루잖아. 파전용 찾았는데.") == {
        "kind": "exclude",
        "word": "반쎄오",
        "correction": True,
    }
    assert fu.parse("이건 국산인데") is None
    assert fu.parse("메밀도 빼줘") == {"kind": "exclude", "word": "메밀"}
    assert fu.exclude_view([{"title": "봇반세오 부침가루"}, {"title": "백설 부침가루"}], "반쎄오") == [
        {"title": "백설 부침가루"}
    ]
    shopping.items = _items()
    svc = make_service()
    res = svc.handle(
        None, message="부침가루 추천해 줘"
    )  # 거르지 않는 말(해물파전 없음)로도 일반 부침가루 거르기는 그대로
    res2 = svc.handle(res["session_id"], message="이건 반쎄오 가루잖아. 파전용 찾았는데.")
    body = flat(res2["blocks"])
    assert "맞아요" in body and "새로 찾지는 않았어요" in body
    assert "반세오" not in flat([b for b in res2["blocks"] if b.get("type") == "product_list"])


def test_dish_then_powder_searches_powder_not_dish(make_service, shopping):
    """15:22 사용자 화면: '집에서 해물파전 만들려고 해. 부침가루 추천해 줘.' → '해물파전'으로 검색하던 것을 부침가루로."""
    from app.services.chat import dish_ingredient as di

    f = di.detect("집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")
    assert f["kind"] == "powder" and di.query(f) == "부침가루" and f["dish"] == "해물파전"
    assert di.detect("돈가스 하려는데 빵가루 추천")["ingredient"] == "빵가루"
    assert di.detect("튀김가루 추천해 줘") is None and di.detect("해물파전 부침가루 종류만 궁금해") is None
    shopping.items = _items()
    svc = make_service()
    res = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")
    assert shopping.calls and shopping.calls[0][0].startswith("부침가루")
    body = flat(res["blocks"])
    assert "해물파전" in body and "일반 부침가루끼리만" in body and "해물파전 바삭하게 굽는 팁" in body
    assert "반세오" not in flat([b for b in res["blocks"] if b.get("type") == "product_list" and not (b["data"].get("title") or "").startswith("다른 스타일")])
    res2 = svc.handle(res["session_id"], chip="해물파전 바삭하게 굽는 팁")
    assert res2["stage"] == "cooking_tip"


def test_style_mix_shown_apart_collapsed(make_service, shopping):
    """2026-12-12 GPT 검토(화면 개편 ②): 반쎄오 믹스는 비교에서 빼되 '다른 스타일로 만들어 보기'로 따로 접어 보여 준다."""
    shopping.items = _items()
    res = make_service().handle(None, message="부침가루, 비 오는 날 집에서 해물파전 부치려는데 괜찮은 거 추천해 줘")
    style = [b for b in res["blocks"] if b.get("type") == "product_list"
             and (b["data"].get("title") or "").startswith("다른 스타일")]
    assert len(style) == 1 and style[0]["data"].get("collapsed")
    items = style[0]["data"]["items"]
    assert items and all("반세오" in i["title"] or "오코노미" in i["title"] for i in items)
    assert all(not i.get("role") for i in items) and "같은 양으로 바로 바꿔 쓰는 상품이 아니에요" in style[0]["data"]["note"]


def test_style_mix_shown_apart_collapsed(make_service, shopping):
    """2026-12-12 GPT 검토(화면 개편 ②): 반쎄오 믹스는 비교에서 빼되 '다른 스타일로 만들어 보기'로 따로 접어 보여 준다."""
    shopping.items = _items()
    res = make_service().handle(None, message="부침가루, 비 오는 날 집에서 해물파전 부치려는데 괜찮은 거 추천해 줘")
    style = [
        b
        for b in res["blocks"]
        if b.get("type") == "product_list" and (b["data"].get("title") or "").startswith("다른 스타일")
    ]
    assert len(style) == 1 and style[0]["data"].get("collapsed")
    items = style[0]["data"]["items"]
    assert items and all("반세오" in i["title"] or "오코노미" in i["title"] for i in items)
    assert all(not i.get("role") for i in items)
    assert "같은 양으로 바로 바꿔 쓰는 상품이 아니에요" in style[0]["data"]["note"]
