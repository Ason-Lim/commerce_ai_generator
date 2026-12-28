"""홈 카드 큐레이션 (2026-12-28) — 카드 주제에 맞는 식품과 문장만 짝짓고, 네 장이 서로 다르게.

열네 달치 카드를 만들어 보니 '퇴근하고 데우기만 하면 되는 미역', '과일선물세트 제철이 언제야?', '도시락 반찬으로 고춧가루',
'설 명절에 가족이 함께 먹을 한우선물세트'처럼 주제와 식품이 어긋난 문장이 나왔고, 12-28 카드는 네 장 중 세 장이 수산물이었다.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
from pathlib import Path

import pytest

from app.services.trends import card_fit
from app.services.trends import card_plan as cp
from app.services.trends import home_cards as hc

ROOT = Path(__file__).resolve().parents[1]
MON, SAT = dt.date(2027, 3, 8), dt.date(2027, 3, 6)


def _load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_curation", ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ute = _load("update_trend_examples")


def _fitting(kw, day=MON):
    kinds = cp.kinds_of(kw, day=day)
    return {t.id for t in cp.TEMPLATES if t.kind != "recipe" and cp.fits(t, kinds)}


@pytest.mark.parametrize("kw, form", [
    ("과일선물세트", "giftset"), ("고춧가루", "seasoning"), ("올리브유", "seasoning"), ("곱창전골", "ready"), ("간장게장", "side"),
    ("총각김치", "side"), ("미역", "dried"), ("과메기", "dried"), ("홍삼", "health"), ("대게", "special"), ("양파", "common"),
    ("유자차", "drink"), ("쌀", "grain"), ("냉동블루베리", "frozen"),
])
def test_forms(kw, form):
    assert form in card_fit.forms(kw)


@pytest.mark.parametrize("kw, wrong", [
    ("미역", {"d_easy", "d_family", "s_season", "s_frozen"}),
    ("고춧가루", {"d_dinner", "d_lunchbox", "r_first", "r_trial", "s_season"}),
    ("과일선물세트", {"s_season", "f_first", "f_pick", "f_store", "f_mochi", "f_budget", "r_howto", "r_first"}),
    ("한우선물세트", {"d_dinner", "f_cut", "f_freeze", "f_origin", "s_chilled"}),
    ("간장게장", {"f_usage", "s_season", "f_origin"}),
    ("과메기", {"s_frozen", "d_easy"}),
    ("삼겹살", {"s_frozen", "f_cut", "r_first", "f_first"}),
    ("라면", {"d_family", "d_dinner"}),
    ("대게", {"r_trial", "d_dinner"}),
    ("양파", {"r_first", "f_first", "r_trial"}),
])
def test_food_does_not_get_a_sentence_from_another_theme(kw, wrong):
    assert not _fitting(kw) & wrong
    assert _fitting(kw)                                   # 그래도 물어볼 문장은 남는다


@pytest.mark.parametrize("kw, right", [("곱창전골", "d_easy"), ("멸치", "d_lunchbox"), ("고등어", "d_dinner"), ("대게", "d_special"),
                                       ("올리브유", "f_usage"), ("등갈비", "s_chilled"), ("과일선물세트", "e_gift")])
def test_food_gets_the_sentence_of_its_theme(kw, right):
    assert right in _fitting(kw)


def test_event_texts_split_gifts_and_meals():
    gift, meal = cp.texts_for("설날", cp.kinds_of("한우선물세트")), cp.texts_for("설날", cp.kinds_of("떡국떡"))
    assert gift and all("드릴" in x.text for x in gift)
    assert meal and not any("드릴" in x.text for x in meal)


def test_every_calendar_event_with_food_has_its_own_text():
    from app.services.trends import tags

    events = [e for i in range(400) for e in tags.season_events(dt.date(2026, 12, 1) + dt.timedelta(days=i))]
    names = {e["event"] for e in events if any(cp.event_item_ok(k, e["event"]) for k in e["items"])}
    assert len(names) > 15 and [n for n in sorted(names) if not cp.event_texts(n)] == []     # 스승의날처럼 살 식품이 없는 날은 빼고


def test_food_events_wait_until_close_but_gifts_come_early():
    assert not cp.event_due("블랙데이", 20) and cp.event_due("블랙데이", 10)
    assert cp.event_due("설날", 25) and cp.event_due("김장 시즌", 25)
    assert cp.event_due("매실 시즌", -3)                    # 진행 중인 기간 행사


def test_weekday_and_weekend_tables():
    kinds = cp.kinds_of("곱창전골")
    for day, wrong in ((MON, "주말"), (SAT, "평일")):
        for n in range(6):
            t = cp.choose(cp.SLOT_EVENT, kinds, day, set(), n, cp.context(day), set())
            assert wrong not in cp.fill(t.text, "곱창전골", wd="") + t.badge


def test_season_comes_from_data_only():
    assert card_fit.in_season("딸기", dt.date(2027, 1, 5)) is True
    assert card_fit.in_season("딸기", dt.date(2027, 8, 5)) is False
    assert card_fit.in_season("두바이초콜릿", MON) is None      # 자료에 없으면 철을 말하지 않는다


def test_recipe_card_only_for_ingredients():
    assert not any(card_fit.cookable(cp.kinds_of(k)) for k in ("고춧가루", "총각김치", "한우선물세트", "곱창전골", "홍삼", "새우젓"))
    assert all(card_fit.cookable(cp.kinds_of(k)) for k in ("굴", "표고버섯", "고등어"))


def test_overlap_counts_phrase_family_and_purpose():
    a = {"keyword": "매생이", "question": "요즘 뜨는 매생이, 처음 사 보는데 어떤 걸 추천해?", "family": "수산", "purpose": "첫 구매"}
    b = {"keyword": "전복", "question": "전복 처음 사 보는데 뭘 보고 골라야 해?", "family": "수산", "purpose": "고르기"}
    c = {"keyword": "배", "question": "맛있는 배 고르는 법 알려줘", "family": "과일", "purpose": "고르기"}
    assert card_fit.overlap(b, [a]) == 6 and card_fit.overlap(c, [a]) == 0 and card_fit.overlap(c, [b]) == 1


def _c(kw, rise):
    return (rise / 5, kw, 20, 20 + rise, rise, False)


BY_CAT = {
    "선물용": [_c("과일선물세트", 20), _c("홍삼", 9)],
    "간식/디저트": [_c("약과", 30), _c("땅콩버터", 10), _c("그릭요거트", 25)],
    "제철요리": [_c("매생이", 90), _c("전복", 80), _c("문어", 70), _c("고춧가루", 60), _c("총각김치", 50), _c("표고버섯", 20)],
    "제철과일": [_c("딸기", 45), _c("배", 15), _c("레몬", 12)],
    "고기/식재료": [_c("등갈비", 40), _c("올리브유", 30), _c("감자", 10)],
}


def test_first_cards_differ_over_a_month():
    """후보 첫 장들 — 날마다 음식 묶음이 거의 겹치지 않고, 양념·김치 레시피가 없다."""
    same_family = 0
    for i in range(30):
        day = MON + dt.timedelta(days=i)
        slots = ute.build_slots(BY_CAT, set(), day, today=day, surge=[], weather={})
        firsts = [rows[0] for rows in slots.values() if rows]
        assert len(firsts) == 4
        fams = [r["family"] for r in firsts if r["family"] != "기타"]
        same_family += len(set(fams)) < len(fams)
        for r in slots[hc.SLOT_LIFE]:
            assert r["keyword"] not in ("고춧가루", "총각김치", "올리브유")
    assert same_family <= 6


def test_final_pick_avoids_the_same_family_and_phrase(tmp_path, monkeypatch):
    """12-28 실제 카드: 매생이 '처음 사 보는데' 다음에 전복·냉동블루베리 '처음 사 보는데'가 또 나왔다."""
    from app.services.trends import examples

    vte = _load("verify_trend_examples")

    def row(slot, kw, q, fam, purpose):
        return {"slot": slot, "category": slot, "icon": "X", "keyword": kw, "question": q, "note": "n", "kind": "product", "tpl": kw,
                "material": kw, "family": fam, "purpose": purpose, "relaxed": []}

    today = dt.date.today().isoformat()
    cands = {
        "지금 오르는": [row("지금 오르는", "매생이", "요즘 뜨는 매생이, 처음 사 보는데 어떤 걸 추천해?", "수산", "첫 구매")],
        "때·행사": [row("때·행사", "훈제연어", "연말 모임 훈제연어, 5만 원 안에서 추천해 줘", "수산", "예산")],
        "알뜰·발견": [row("고르는 법", "전복", "전복 처음 사 보는데 뭘 보고 골라야 해?", "수산", "고르기"),
                   row("고르는 법", "배", "맛있는 배 고르는 법 알려줘", "과일", "고르기")],
    }
    monkeypatch.setattr(vte, "ROOT", tmp_path)
    monkeypatch.setattr(vte, "_bind", lambda: None)
    monkeypatch.setattr(vte, "PAUSE", 0)
    monkeypatch.setattr(vte, "search", lambda q: {"query": q, "picked": {"picks": []}})
    monkeypatch.setattr(vte, "check", lambda item, got: [])
    monkeypatch.setattr(vte, "ai_review", lambda item, got: None)
    monkeypatch.setattr(vte, "ask_chat", lambda q: {})
    monkeypatch.setattr(vte, "answer_problems", lambda card, ans: [])
    monkeypatch.setattr(vte, "photo_of", lambda card: "?")
    monkeypatch.setattr(examples, "folder", lambda: tmp_path)
    folder = tmp_path
    (folder / f"trend_examples_candidates_{today}.json").write_text(json.dumps(cands, ensure_ascii=False), encoding="utf-8")
    assert vte.main([]) == 0
    out = json.loads((folder / f"trend_examples_{today}.json").read_text(encoding="utf-8"))
    assert [r["keyword"] for r in out] == ["매생이", "훈제연어", "배"]     # 행사 카드는 순서 그대로, 마지막은 겹치지 않는 배


# ── 12-28 사이트 기록: '지금 오르는' 후보 여섯 개가 모두 떨어져 칸이 비었다 ─────────────────
@pytest.mark.parametrize("kw", ["마른오징어", "굴비", "코다리", "황가오리회", "아귀찜", "한라참치액"])
def test_dried_or_prepared_seafood_is_not_asked_fresh_or_frozen(kw):
    assert not _fitting(kw) & {"s_frozen", "s_season"}
    assert _fitting(kw) & {"r_show", "r_first"}          # 그래도 '지금 오르는' 문장은 있다


def test_fresh_seafood_and_meat_keep_the_question_but_eggs_do_not():
    assert "s_frozen" in _fitting("전복") and "s_frozen" in _fitting("오징어")
    assert "s_chilled" in _fitting("목살") and "s_chilled" not in _fitting("계란")


def test_shop_names_seen_on_the_site_are_not_candidates():
    assert all(ute.is_shop_name(k) for k in ("정성곳간나물밥", "전주찬방총각김치"))
    assert not any(ute.is_shop_name(k) for k in ("나물밥", "총각김치", "전복", "마른오징어"))


def test_food_question_is_checked_with_the_food_name_only():
    vte = _load("verify_trend_examples")
    ask = "전복 생물이랑 냉동 중에 뭘 살까? 냉동은 어떻게 해동해?"
    assert vte.search_text({"keyword": "전복", "question": ask, "tpl": "s_frozen"}) == "전복 추천해 줘"
    shop = "요즘 뜨는 전복, 처음 사 보는데 어떤 걸 추천해?"
    assert vte.search_text({"keyword": "전복", "question": shop, "tpl": "r_first"}) == shop
    event = {"keyword": "보쌈", "question": "연말 모임 보쌈, 5만 원 안에서 추천해 줘", "tpl": "ev_연말_0"}
    assert vte.search_text(event) == event["question"]
