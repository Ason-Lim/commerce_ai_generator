"""2026-12-08 GPT 검토(단감): '추천해 주신 단감 당도는 어떤가요?' 에 가격 목록을 다시 보여 줬다 — 보여 준 상품의 당도 표기로 답한다.
같이: 남은 후보가 모두 중량 미확인이면 대용량을 뒤로 빼지 않음 · 중량 모르는 '상품가 최저'는 구성 확인 안내."""

from __future__ import annotations

from app.services.chat.service import ChatService, _sweet_line
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

ITEMS = [
    ("[100박스한정] 고당도 햇 단감", 9900),
    ("[최고17brix] 쫀득달콤 국내산 단감 산지직송", 10900),
    ("[타임특가] 최대16brix 고당도 꿀 단감", 14900),
    ("농가직송 진영 햇 단감, 1박스, 10kg (혼합)", 15000),
    ("경남 단감 가정용, 단감 10kg 랜덤, 1박스", 17900),
]


def _svc(sqlite_db):
    items = [
        {"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
        for i, (t, p) in enumerate(ITEMS)
    ]
    shop = FakeShopping(items=items)
    return ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str)), shop


def _md(res):
    return "\n".join(str((b.get("data") or {}).get("md", "")) for b in res["blocks"] if isinstance(b.get("data"), dict))


def test_sweet_line_reads_what_the_number_is():
    assert "'최고 17brix' 표기 — 최고값이라 평균이나 최저 보장은 아니에요" in _sweet_line(ITEMS[1][0])
    assert "'고당도' 표현만 있어요" in _sweet_line(ITEMS[0][0])
    assert _sweet_line("경남 단감 10kg") == "상품명에 당도 표기가 없어요"


def test_sweetness_question_answers_from_shown_cards(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="단감 추천해 줘")["session_id"]
    calls = len(shop.calls)
    res = svc.handle(sid, message="추천해 주신 단감 당도는 어떤가요?")
    assert res["stage"] == "card_question" and len(shop.calls) == calls
    text = _md(res)
    assert "판매자 당도 표기" in text and "숫자끼리 순위를 매기지 않았어요" in text
    assert not [b for b in res["blocks"] if b["type"] == "product_list"]


def test_bulk_is_not_held_when_the_rest_have_no_weight(sqlite_db):
    svc, _ = _svc(sqlite_db)
    res = svc.handle(None, message="단감 추천해 줘")
    text = _md(res)
    assert "다른 후보 맨 뒤에 두었어요" not in text   # 2026-12-11 문구 바뀜(업소용 단정 삭제) — 뜻은 같게
    picks = [it["title"] for b in res["blocks"] if b["type"] == "product_list" for it in b["data"]["items"]][:4]
    assert any("10kg" in t for t in picks)


# ── 2026-12-08 오후 사용자(단감 PDF): '맛있는 감은 위의 추천 중 어느 것인가요?' 가 새 검색('맛있 감은 위의')으로 갔다 ──

def test_taste_question_is_a_card_question():
    from app.services.chat.ref_intent import card_question

    for q in ["맛있는 감은 위의 추천 중 어느 것인가요?", "어느 게 제일 맛있어?", "이 중에 뭐가 제일 맛있어요?",
              "추천한 것 중 맛있는 거 골라 줄래?"]:
        assert card_question(q) == {"kind": "taste", "n": None}, q
    assert card_question("3번이 더 맛있어?") == {"kind": "taste", "n": 3}
    for q in ["맛있는 단감 추천해줘", "맛있는 단감 뭐 있어?", "맛있는 단감 중 제일 싼 거", "맛있는 감 찾아줘",
              "단감 맛있게 먹는 법", "어떤 단감이 맛있어?"]:
        assert card_question(q) is None, q


def test_taste_question_answers_from_all_shown_cards(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="단감 추천해 줘")["session_id"]
    calls = len(shop.calls)
    res = svc.handle(sid, message="맛있는 감은 위의 추천 중 어느 것인가요?")
    assert res["stage"] == "card_question" and len(shop.calls) == calls          # 새 검색 없음
    text = _md(res)
    assert "어느 상품이 더 맛있다고 정할 수 없어요" in text and "맛있 감은" not in text
    # 당도 표기는 앞 3개가 아니라 보여 준 상품 전부에서 — 표기 없는 상품은 번호만 한 줄
    assert "'최고 17brix' 표기" in text and "'최대 16brix' 표기" in text and "'고당도' 표현만" in text
    # 2026-12-12 화면 개편 ②: 10kg 상자 2개는 '대용량 보기' 칸(④·⑤)으로 따로 접힌다 — 번호는 화면 순서
    assert "④·⑤ — 상품명에 당도 표기가 없어요" in text
    assert not [b for b in res["blocks"] if b["type"] == "product_list"]


# ── 2026-12-08 GPT 검토(단감 2차): 연속 질문 5개 · 화면 문구 ──────────────────────────────────────────────

def test_followup_questions_scenario(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="단감 추천해 줘")["session_id"]

    def ask(q):
        n = len(shop.calls)
        res = svc.handle(sid, message=q)
        return res, [c[0] for c in shop.calls[n:]]

    res, calls = ask("위에서 제일 맛있는 건?")                       # 기존 후보의 맛 관련 근거
    assert res["stage"] == "card_question" and not calls
    assert "맛을 우선한다면" in _md(res) and "맛이 확인된 상품이라는 뜻은 아니에요" in _md(res)
    res, calls = ask("다섯 번째는 당도가 얼마예요?")                  # ⑤번 정보(대용량 칸), 없으면 미확인
    assert res["stage"] == "card_question" and not calls and "⑤ " in _md(res) and "당도 표기가 없어요" in _md(res)
    res, calls = ask("아까 17브릭스짜리 보여줘")                      # 기존 해당 상품 다시 (새 검색 없음)
    items = [i["title"] for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    assert res["stage"] == "product_recall" and not calls and items == ["[최고17brix] 쫀득달콤 국내산 단감 산지직송"]
    res, calls = ask("아까 그거 보여줘")                              # 무엇인지 모름 → 되묻기 ('그거' 검색 안 함)
    assert res["stage"] == "product_recall" and not calls and "어느 상품인지" in _md(res)
    res, calls = ask("그럼 더 단 걸로 찾아줘")                        # 단맛 조건으로 다시 찾기 ('그럼' 검색 안 함)
    assert calls == ["고당도 단감"] and "판매자 표기" in _md(res)
    new = svc.handle(None, message="맛있는 감 추천해 줘")             # 새 대화는 새 추천
    assert new["stage"] != "card_question"


def test_recall_terms():
    from app.services.chat.ref_intent import card_question, recall, recall_matches

    assert recall("아까 17브릭스짜리 보여줘") == "17브릭스" and recall("아까 그거 보여줘") == ""
    assert recall("단감 보여줘") is None
    titles = [{"title": "[최고17brix] 쫀득"}, {"title": "단감 170g"}, {"title": "최대16brix"}, {"title": "117brix"},
              {"title": "단감 17 Brix"}]
    assert recall_matches("17브릭스", titles) == [0, 4]
    assert card_question("당도 높은 걸로") is None and card_question("더 단 걸로 찾아줘") is None


def test_same_unit_picks_show_their_differences():
    from app.services.chat.explain import same_unit_diffs

    picks = [{"key": "a", "per100g": 150, "title": "농가직송 진영 햇 단감, 1박스, 10kg (혼합)"},
             {"key": "b", "per100g": 179, "title": "맛있으면 단감 10kg(40-80과내외) 혼합"},
             {"key": "c", "per100g": 179, "title": "경남 단감 가정용, 단감 10kg 랜덤, 1박스"}]
    got = same_unit_diffs(picks)
    assert set(got) == {"b", "c"}
    assert got["b"]["text"] == "③ 상품과 같은 100g당 179원 — 이 상품 표기: 40-80과내외 · 혼합 (판매자 표기)"
    assert "가정용 · 랜덤" in got["c"]["text"]
    same = [dict(picks[1], title="단감 10kg"), dict(picks[2], key="d", title="단감 10kg 박스")]
    assert same_unit_diffs(same) == {}                 # 상품명으로 다른 점을 모르면 줄을 만들지 않는다


def test_other_candidates_reasons_are_split():
    from app.services.chat.service import _head_line

    picks = [{"key": k, "role": "value" if k == "a" else "alt", "per100g": p} for k, p in
             (("a", 150), ("b", 179), ("c", 179), ("d", 249))]
    others = [{"key": "e"}, {"key": "f"}, {"key": "g"}, {"key": "h", "per100g": 499}]
    line = _head_line("단감", 8, 4, {"picks": picks, "others": others})
    assert "**다른 후보 중 ⑤·⑥·⑦은** 중량 표기가 없어" in line
    assert "**⑧은** 중량은 확인됐지만 100g당 가격이 추천 상품보다 높아 뒤에 두었어요" in line


# ── 2026-12-08 GPT 검토(단감 3차): '그래도 상품 하나 추천해 주세요' 가 '그래' 검색(그래놀라) ───────────────────────

def test_pick_one_after_taste_question(sqlite_db):
    from app.services.chat.ref_intent import pick_one

    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="단감 추천해 줘")["session_id"]
    svc.handle(sid, message="이중 맛있는 감은?")
    calls = len(shop.calls)
    res = svc.handle(sid, message="그래도 상품 하나 추천해 주세요")
    text = _md(res)
    items = [i for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    assert res["stage"] == "product_pick_one" and len(shop.calls) == calls and len(items) == 1
    assert "하나만 고르면 **①" in text and "맛이 가장 좋다고 확인된 상품은 아니에요" in text and "당도 수치가 적힌" in text
    assert "그래" not in [c[0] for c in shop.calls]
    assert pick_one("하나만 골라줘") and not pick_one("사과 하나만 추천해줘") and not pick_one("그래놀라 하나 추천해줘")


def test_value_line_shows_weight_basis():
    from app.services.chat import explain

    cards = [explain.enrich({"key": k, "title": t, "price": p}, {"product_name": t, "price": p})
             for k, t, p in (("a", "켈로그 리얼 그래놀라 오리지널, 400g, 3개", 20830), ("b", "크놀라 그래놀라, 200g, 1개", 10500))]
    got = explain.choose(cards, ask="그래놀라")
    v = next(p for p in got["picks"] if p["role"] == "value")
    assert v["why"][0]["text"] == "후보 2개 중 100g당 가장 저렴해요 (1.2kg(400g×3) 기준 1,736원/100g)"
