"""첫 화면 카드의 짧은 제목과 보내는 질문 나누기 · 지키지 못할 말 빼기 (2026-12-28 사용자 '2번 시작해 주세요')."""

from __future__ import annotations

import datetime as dt
import importlib.util
import re
from pathlib import Path

import pytest

from app.services.chat import ask_first as af
from app.services.chat import blocks as B
from app.services.trends import card_fit, examples
from app.services.trends import card_plan as cp
from app.services.trends import home_cards as hc

ROOT = Path(__file__).resolve().parents[1]
JEON = [{"title": t, "price": 9900 + i * 9000, "weight_g": w} for i, (t, w) in enumerate([("활전복 구이용 1kg", 1000), ("손질 전복 500g", 500), ("전복 2kg", 2000)])]
KIT = [{"title": f"곰곰 상품 {i} 2~3인분 600g", "price": 9900 + i * 9000, "weight_g": 600} for i in range(4)]


def _load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_titles", ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


vte, ute = _load("verify_trend_examples"), _load("update_trend_examples")


def _titled():
    """(보이는 제목, 보내는 질문, 식품) — 제목이 있는 문장 전부."""
    for t in cp.TEMPLATES:
        if t.title and t.kind != "menu" and t.id != "f_pair":      # 곁들임은 상품 없이 되묻는다 (test_side_combo_2026_12_28)
            kw = "곶감" if t.id == "e_gift" else "잡채호떡" if t.id == "r_first" else "전복" if t.id == "r_use" else "곱창전골"
            yield cp.fill(t.title, kw), cp.fill(t.text, kw), kw
    for texts in cp.EVENT_TEXTS.values():
        for x in texts:
            if x.title:
                kw = "한우선물세트" if x.kinds else "만두"
                yield cp.fill(x.title, kw), cp.fill(x.text, kw), kw
    for (kind, kw), title in hc.WEATHER_TITLES.items():
        yield title, dict(hc.WEATHER_CARDS[kind])[kw], kw


@pytest.mark.parametrize("title, question, kw", list(_titled()))
def test_titled_question_gets_a_question_back(title, question, kw):
    """짧은 제목은 답이 되묻는 문장에만 — '누구께'는 받는 분을, '몇 인분'은 인원을 묻는다."""
    ask = af.start(question, kw, JEON if kw == "전복" else KIT, {})
    step = "who" if "누구께" in title else "people" if "몇 인분" in title else None
    assert ask and (ask["step"] == step or step is None and ask["kind"] == "first")
    assert kw in title and len(title) < len(question) + 6 and hc.copy_ok(title)


def test_every_question_that_asks_who_or_people_has_a_title():
    """되묻는 문장인데 제목이 빠진 행사 문장이 없다 (받는 분을 이미 적은 문장은 예산만 묻는다)."""
    for texts in cp.EVENT_TEXTS.values():
        for x in texts:
            kw = "한우선물세트" if x.kinds else "만두"
            ask = af.start(cp.fill(x.text, kw), kw, KIT, {})
            assert not (ask and ask["step"] in ("who", "people")) or x.title, x.text


def test_no_promise_we_cannot_check():
    """맛·당도·포장 모습은 상품명으로 알 수 없다 — 카드가 약속하지 않는다."""
    texts = [t.text for t in cp.TEMPLATES] + [x.text for xs in cp.EVENT_TEXTS.values() for x in xs] + [x.text for x in cp.SPORTS_TEXT]
    texts += [q for rows in hc.WEATHER_CARDS.values() for _kw, q in rows]
    assert not [q for q in texts if re.search(r"덜 단|당도|포장 (?:예쁜|깔끔)|데우기만 하면|사도 맛있", q)]


@pytest.mark.parametrize("kw", ["곱창전골", "밀푀유나베", "떡볶이", "만두"])
def test_ready_meals_are_not_compared_by_100g(kw):
    kinds = cp.kinds_of(kw)
    assert not cp.fits(cp.BY_ID["f_100g"], kinds) and cp.fits(cp.BY_ID["f_budget"], kinds)
    assert cp.fits(cp.BY_ID["f_100g"], cp.kinds_of("감자"))


def _answer(*blocks, stage="shopping"):
    return {"stage": stage, "blocks": list(blocks)}


def test_title_stays_only_when_the_answer_asks():
    card = {"keyword": "곱창전골", "question": "주말 점심으로 온 가족이 먹을 곱창전골 추천해 줘", "title": "주말에 온 가족 곱창전골, 몇 인분 살까?"}
    ask = af.start(card["question"], "곱창전골", KIT, {})
    assert vte.keep_title(card, _answer(B.text(ask["q"]), B.chips(ask["chips"]))) is card
    plain = vte.keep_title(card, _answer(B.text("4개를 골랐어요"), B.chips(["더 보여줘"])))
    assert "title" not in plain and plain["question"] == card["question"]
    assert "title" not in vte.keep_title(card, None)                    # 답을 확인하지 못한 날


def test_menu_card_needs_menus_to_choose_from():
    q = cp.recipe_question("표고버섯", "l_menu")
    assert q == "표고버섯으로 만들 수 있는 메뉴 세 가지 추천해 줘" and cp.route_of(q) == "recipe"
    card = {"kind": "menu", "keyword": "표고버섯", "question": q, "title": "표고버섯으로 뭐 해 먹을까?"}
    good = _answer(B.text("골라 봤어요"), B.chips(["버섯전골 만드는 법", "버섯볶음 만드는 법"]), stage="recipe_menu_ideas")
    assert vte.answer_problems(card, good) == [] and vte.keep_title(card, good) is card
    assert vte.answer_problems(card, _answer(B.text("버섯은 이렇게 골라요")))


def test_candidates_carry_titles_and_the_screen_gets_them():
    def c(kw, rise):
        return (rise / 5, kw, 20, 20 + rise, rise, False)

    by_cat = {"선물용": [c("과일선물세트", 20)], "간식/디저트": [c("약과", 30)], "제철과일": [c("딸기", 45)],
              "제철요리": [c("매생이", 90), c("전복", 80), c("표고버섯", 20), c("굴", 40)], "고기/식재료": [c("감자", 10)]}
    seen = set()
    for i in range(12):
        day = dt.date(2027, 3, 6) + dt.timedelta(days=i)
        for rows in ute.build_slots(by_cat, set(), day, today=day, surge=[], weather={}).values():
            for r in rows:
                if r.get("title"):
                    seen.add(r["tpl"])
                    assert r["title"] != r["question"] and "{" not in r["title"]
                assert (r["kind"] == "menu") == (r["tpl"] == "l_menu")
    assert {"r_use", "e_gift", "l_menu"} <= seen
    rows = [{"category": "가", "keyword": k, "question": f"{k} 추천해 줘", "title": f"{k} 제목", "x": 1} for k in "가나다"]
    assert [r["title"] for r in examples._usable(rows)] == ["가 제목", "나 제목", "다 제목"]


def test_overlap_also_reads_titles():
    a = {"keyword": "만두", "question": "설 명절에 가족이 함께 먹을 만두 추천해 줘", "title": "설에 온 가족 만두, 몇 인분 살까?"}
    b = {"keyword": "우동", "question": "주말 점심으로 온 가족이 먹을 우동 추천해 줘", "title": "주말에 온 가족 우동, 몇 인분 살까?"}
    assert card_fit.overlap(b, [a]) >= 4


def test_100g_card_needs_a_100g_answer():
    """맥 확인: '100g당 가격으로 비교해서'의 답이 '가격 · 로켓배송 표시'로 골랐는데 통과했다."""
    card = {"keyword": "김치", "question": "김치 용량이 제각각인데 100g당 가격으로 비교해서 추천해 줘"}
    goods = B.product_list([{"title": "김치 1kg"}])
    assert vte.answer_problems(card, _answer(B.criteria("가격 · 로켓배송 표시"), goods)) == ["답이 100g당 가격으로 견주지 않음"]
    assert vte.answer_problems(card, _answer(B.criteria("100g당 가격 · 로켓배송 표시"), goods)) == []


def test_season_card_only_with_season_data():
    winter = dt.date(2026, 12, 28)
    season = cp.BY_ID["s_season"]
    assert cp.fits(season, cp.kinds_of("딸기", day=winter)) and not cp.fits(season, cp.kinds_of("전복", day=winter))


def test_brand_dropped_in_one_slot_is_dropped_everywhere(tmp_path, monkeypatch):
    import json

    def row(cat, kw, q):
        return {"category": cat, "icon": "Gift", "keyword": kw, "question": q, "note": "", "kind": "product", "tpl": "x"}

    cands = {"지금 오르는": [row("지금 오르는", "도미솔김치", "요즘 뜨는 도미솔김치, 처음 사 보는데 어떤 걸 추천해?")],
             "때·행사": [row("때·행사", "보쌈", "보쌈 추천해 줘")], "오늘의 생활": [row("오늘의 생활", "감자", "감자 추천해 줘")],
             "알뜰·발견": [row("알뜰·발견", "도미솔김치", "도미솔김치 추천해 줘"), row("알뜰·발견", "사과", "사과 추천해 줘")]}
    today = dt.date.today().isoformat()
    (tmp_path / f"trend_examples_candidates_{today}.json").write_text(json.dumps(cands), encoding="utf-8")
    monkeypatch.setenv("TREND_EXAMPLES_DIR", str(tmp_path))
    monkeypatch.setattr(vte, "ROOT", tmp_path)
    monkeypatch.setattr(vte, "PAUSE", 0)
    monkeypatch.setattr(vte, "_bind", lambda: None)
    monkeypatch.setattr(vte, "photo_of", lambda item: item["keyword"])
    monkeypatch.setattr(vte, "check", lambda item, got: [])
    monkeypatch.setattr(vte, "search", lambda q: {"query": q, "picked": {"picks": []}})
    monkeypatch.setattr(vte, "ask_chat", lambda q: _answer(B.text("골랐어요"), B.product_list([{"title": "가"}])))
    monkeypatch.setattr(vte, "ai_review", lambda item, got: "AI 검수: 특정 상호 홍보" if item["question"].startswith("요즘 뜨는 도미솔") else None)
    assert vte.main([]) == 0
    got = json.loads((tmp_path / f"trend_examples_{today}.json").read_text(encoding="utf-8"))
    assert [r["keyword"] for r in got] == ["보쌈", "감자", "사과"]


def test_foods_bought_again_and_again_are_not_asked_as_a_first_time():
    """2026-12-28 사용자: 전복을 여러 번 사 본 고객 — 신선식품은 '처음이라면?'이 아니라 쓰임을 묻는다."""
    first, use = cp.BY_ID["r_first"], cp.BY_ID["r_use"]
    for kw in ("전복", "문어", "등갈비"):
        assert cp.fits(use, cp.kinds_of(kw)) and not cp.fits(first, cp.kinds_of(kw)), kw
    assert cp.fits(first, cp.kinds_of("잡채호떡")) and not cp.fits(use, cp.kinds_of("잡채호떡"))
