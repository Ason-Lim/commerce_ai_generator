"""홈 카드 틀·하루 상황 (2026-12-01) — '비슷한 문구가 계속 반복'.

① 칸마다 틀을 늘리고 키워드 종류에 맞는 틀만 (가공품에 '제철·산지' 틀 금지).
② 최근 7일 같은 틀은 쉰다. '귤'·'감귤'은 같은 식품으로 본다.
③ 그날 상황: 대표팀 경기 날 → ②칸 '오늘 경기', D-3 안쪽 행사 먼저, 긴 행사(김장)는 하루걸러, 주말 → ③칸 주말 틀, 눈·비 → 날씨 카드.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
from pathlib import Path

import pytest

from app.services.trends import card_plan as cp
from app.services.trends import home_cards as hc

ROOT = Path(__file__).resolve().parents[1]


def _ute():
    spec = importlib.util.spec_from_file_location("ute_plan", ROOT / "scripts" / "update_trend_examples.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ute = _ute()


def _c(kw, rise=10, now=20):
    return (rise / now ** 0.5, kw, now, now + rise, rise, False)


BY_CAT = {
    "선물용": [_c("한우선물세트", 20)],
    "간식/디저트": [_c("약과", 30), _c("땅콩버터", 10), _c("다크초콜릿", 25)],
    "제철요리": [_c("굴", 60), _c("절임배추20kg", 70), _c("고등어", 5), _c("해각포", 90), _c("대게", 30)],
    "제철과일": [_c("귤10kg", 55), _c("딸기", 45), _c("단감", 15), _c("사과", 12)],
}


def _slots(day, **kw):
    return ute.build_slots(BY_CAT, set(), day, today=day, surge=[], weather=kw.pop("weather", {}), **kw)


def test_template_set_covers_review_and_copy_rules():
    assert len(cp.TEMPLATES) >= 24 and len({t.id for t in cp.TEMPLATES}) == len(cp.TEMPLATES)
    for t in cp.TEMPLATES:
        q = cp.fill(t.text, "딸기")
        assert hc.copy_ok(q) and hc.copy_ok(t.note), t.id          # 긴급성·가격 단정·구매 강요 없음
        assert not ute.ALCOHOL.search(q)
    for texts in cp.EVENT_TEXTS.values():
        for x in texts:
            assert hc.copy_ok(cp.fill(x.text, "초콜릿"))


def test_kinds_and_processed_foods():
    assert "fruit" in cp.kinds_of("딸기") and "variety" in cp.kinds_of("딸기")
    k = cp.kinds_of("해각포")
    assert "processed" in k and not k & {"fruit", "seafood", "meat"}       # 말린 가공품은 생물 아님
    t = cp.choose(cp.SLOT_RISING, k, dt.date(2026, 12, 2))
    assert t.id in ("r_show", "r_first", "r_howto", "r_trial")                               # '해각포 말고 지금 제철인 수산물' 없음
    assert "oil" in cp.kinds_of("엑스트라버진올리브유")


def test_canon_merges_aliases():
    assert cp.canon("귤10kg") == cp.canon("감귤") == "감귤"


def test_recent_templates_rest_for_seven_days():
    day = dt.date(2026, 12, 2)
    kinds = cp.kinds_of("딸기")
    first = cp.choose(cp.SLOT_FIND, kinds, day)
    second = cp.choose(cp.SLOT_FIND, kinds, day, recent={first.id})
    assert second.id != first.id
    every = {t.id for t in cp.TEMPLATES if t.slot == cp.SLOT_FIND and cp.fits(t, kinds)}
    assert cp.choose(cp.SLOT_FIND, kinds, day, recent=every) is not None     # 다 썼으면 쓴 틀이라도


def test_find_slot_uses_different_templates_per_candidate(monkeypatch):
    # 맥에는 KAMIS 시세 파일이 있어 귤·단감·사과는 '시세' 카드를 쓸 수 있다 (12-02 — 시세 있는 식품에만)
    monkeypatch.setattr(cp, "has_market", lambda kw: kw in ("귤", "단감", "사과"))
    rows = _slots(dt.date(2026, 12, 2))[hc.SLOT_FIND]
    assert len({r["tpl"] for r in rows}) == len(rows)


def test_weekend_recipe_template_and_recipe_question():
    sat = dt.date(2026, 12, 5)
    life = [r for r in _slots(sat)[hc.SLOT_LIFE] if r["kind"] == "recipe"]
    assert life[0]["tpl"] == "l_weekend" and life[0]["category"] == "주말 식탁"
    assert hc.recipe_question("굴전", "l_weekend").startswith("주말에 여유 있게 굴전")
    assert hc.recipe_question("굴전") == "굴전 레시피 알려줘"                  # 틀 없으면 예전 문장


def test_match_day_goes_first_in_event_slot():
    rows = [{"date": "2027-01-10", "time_kst": "19:30", "event": "아시안컵 조별리그 1차전", "match": "한국-예멘",
             "items": "치킨·족발·맥주"}]
    ev = _slots(dt.date(2027, 1, 10), sports=rows)[hc.SLOT_EVENT]
    assert ev[0]["category"] == "오늘 경기" and ev[0]["icon"] == "Trophy" and "한국-예멘" in ev[0]["question"]
    assert not any("맥주" in r["question"] for r in ev)                       # 술 품목은 뺌
    assert "19:30" in ev[0]["note"]
    assert _slots(dt.date(2027, 1, 11), sports=rows)[hc.SLOT_EVENT][0]["category"] != "오늘 경기"


def test_sports_file_is_tracked_and_parsable():
    rows = cp.load_sports()
    assert rows and all(dt.date.fromisoformat(r["date"]) for r in rows)
    assert cp.sports_on(dt.date(2027, 1, 15))[0]["match"] == "한국-베트남"


def test_valentine_window_and_icon():
    ev = _slots(dt.date(2027, 2, 13))[hc.SLOT_EVENT]
    top = ev[0]
    assert "발렌타인" in top["question"] and top["icon"] == "Heart"


def test_long_event_alternates_with_calendar_events():
    """김장 시즌(순위 근거 있음)과 연말·크리스마스(달력만)가 하루걸러 첫 카드."""
    firsts = []
    for d in range(2, 8):
        day = dt.date(2026, 12, d)
        firsts.append(_slots(day)[hc.SLOT_EVENT][0]["note"].split(" ")[0])
    assert "김장" in firsts and len(set(firsts)) >= 2


@pytest.mark.parametrize("w, kind", [({"today_snow_cm": 3.0, "today_min": -1, "today_max": 2}, "snow"),
                                     ({"today_precip_mm": 12.0, "today_precip_prob": 90, "today_min": 5}, "rain")])
def test_snow_and_rain_cards(w, kind):
    assert hc.notable_weather(w)["kind"] == kind
    life = _slots(dt.date(2026, 12, 8), weather=w)[hc.SLOT_LIFE]
    assert life and life[0]["icon"] == hc.ICON[kind] and life[0]["tpl"].startswith(f"w_{kind}")


def test_weather_cards_rotate_by_day():
    w = {"today_min": -10, "today_max": -2}
    a = hc.weather_cards(w, day=dt.date(2026, 12, 8))[0]["keyword"]
    b = hc.weather_cards(w, day=dt.date(2026, 12, 9))[0]["keyword"]
    assert a != b


def test_event_items_skip_generic_words_and_parentheses():
    assert not cp.event_item_ok("과일선물", "설날") and not cp.event_item_ok("홈파티", "연말 모임")
    assert cp.event_item_ok("팥죽", "동지")                                   # 틀 있는 행사는 식품 태그 없어도
    from app.services.trends import tags

    evs = tags.season_events(dt.date(2027, 2, 15))
    items = next(e["items"] for e in evs if e["event"] == "정월대보름")
    assert "호두" in items and not any(")" in i or "(" in i for i in items)


def test_recent_history_reads_tpl_and_foods(tmp_path):
    day = dt.date(2026, 12, 3)
    (tmp_path / "trend_examples_2026-12-02.json").write_text(
        '[{"category":"고르는 법","keyword":"귤","question":"q","tpl":"f_first"}]', encoding="utf-8")
    h = cp.recent_history(tmp_path, day)
    assert h["tpl"] == {"f_first": 1} and {"귤", "감귤", "감귤류"} <= h["food"]


# ── 검토 2차 (2026-12-01): 카드가 약속한 기능 · 질문 목적 · 소재 · 완화 순서 · 근거 유효기간 ──────────────
SAMPLE = {"combo": "호두", "makekit": "밀푀유나베", "season_now": "딸기", "fruit": "딸기", "seafood": "굴", "meat": "한우", "snack": "약과", "cook": "쪽파", "variety": "사과",
          "oil": "올리브유", "cut": "한우", "direct": "올리브유", "gift": "곶감", "processed": "어묵", "market": "냉동블루베리", "mochi": "딸기",
          "common": "양파", "side": "간장게장", "lunchbox": "멸치", "ready": "곱창전골", "special": "대게", "giftset": "한우선물세트"}


def _all_texts():
    for t in cp.TEMPLATES:
        kw = "굴전" if t.kind == "recipe" else SAMPLE[sorted(t.kinds)[0]] if t.kinds else "딸기"
        yield t.id, cp.fill(t.text, kw), t.route
    for stem, texts in cp.EVENT_TEXTS.items():
        for i, x in enumerate(texts):
            yield f"{stem}{i}", cp.fill(x.text, "한우선물세트" if x.kinds else "떡국떡"), x.route
    for i, x in enumerate(cp.SPORTS_TEXT):
        yield f"sports{i}", cp.fill(x.text, "치킨", match="한국-예멘"), x.route
    yield "generic", cp.fill(cp.EVENT_GENERIC.text, "치킨", ev="입학"), cp.EVENT_GENERIC.route


@pytest.mark.parametrize("name, text, route", list(_all_texts()))
def test_every_text_reaches_its_route(name, text, route):
    """카드 문장이 대화 서비스에서 약속한 기능(상품 비교·식품 상담·김장 계획·레시피)으로 간다."""
    assert cp.route_of(text) == route, (name, text)


def test_quantity_promise_only_where_kimchi_plan_answers():
    """'얼마나 사야 해?'는 김장 계획만 답한다 — 다른 문장은 필요량을 약속하지 않는다."""
    for name, text, route in _all_texts():
        if "얼마나 사" in text:
            assert route == "kimchi" or name.startswith("김장"), (name, text)


def test_material_groups():
    assert cp.material("한라봉") == cp.material("귤10kg") == "감귤류"
    assert cp.material("설향") == "딸기" and cp.material("대게") == cp.material("꽃게")


def test_purposes_avoid_today_then_yesterday_then_template_rest():
    day = dt.date(2026, 12, 2)
    kinds = cp.kinds_of("딸기")
    t = cp.choose(cp.SLOT_FIND, kinds, day, purposes_today={"고르기"})
    assert t.purpose != "고르기"
    t2 = cp.choose(cp.SLOT_FIND, kinds, day, purposes_today={"고르기"}, purposes_yesterday={t.purpose})
    assert t2.purpose not in ("고르기", t.purpose)
    every = {x.id for x in cp.TEMPLATES if x.slot == cp.SLOT_FIND and cp.fits(x, kinds)}
    t3 = cp.choose(cp.SLOT_FIND, kinds, day, recent=every, purposes_today={"고르기"})
    assert t3.purpose != "고르기"                                 # 틀 휴식은 먼저 풀고, 오늘 목적 겹침은 지킨다
    assert cp.relaxed(t3, every, {"고르기"}) == [cp.RELAX_TPL]


def test_day_cards_have_distinct_purposes_and_record_fields():
    slots = _slots(dt.date(2026, 12, 2))
    firsts = [rows[0] for rows in slots.values() if rows]
    assert len({r["purpose"] for r in firsts}) == len(firsts)
    for rows in slots.values():
        for r in rows:
            assert r["purpose"] and r["material"] and isinstance(r["relaxed"], list) and r["slot"]


def test_no_event_day_uses_daily_cards_on_weekdays():
    from app.services.trends import tags

    day = next(d for d in (dt.date(2027, 1, 1) + dt.timedelta(days=i) for i in range(400))
               if d.weekday() < 5 and not tags.season_events(d))      # 준비 기간 행사가 없는 평일
    ev = _slots(day)[hc.SLOT_EVENT]
    assert ev and ev[0]["tpl"].startswith("d_") and ev[0]["category"] == "평일 식탁"


def test_sports_rotates_items_and_purposes():
    rows = [{"date": "2027-01-15", "time_kst": "19:30", "event": "아시안컵", "match": "한국-베트남",
             "items": "치킨·족발·피자"}]
    day = dt.date(2027, 1, 15)
    ev = _slots(day, sports=rows, history={"food": {"치킨", "치킨"}, "tpl": set(),
                                           "purpose_yesterday": {}})[hc.SLOT_EVENT]
    assert ev[0]["keyword"] != "치킨"                              # 지난 경기에 나온 품목은 뒤로
    assert len({r["purpose"] for r in ev[:2]}) == 2


def test_stale_weather_is_ignored():
    w = {"date": "2026-12-07", "fetched_at": "2026-12-07T07:00:00", "today_snow_cm": 3.0, "place": "서울"}
    assert hc.weather_cards(w, day=dt.date(2026, 12, 7))
    assert hc.weather_cards(w, day=dt.date(2026, 12, 8)) == []          # 어제 파일
    assert hc.weather_cards(dict(w, fetched_at="2026-12-06T22:00:00"), day=dt.date(2026, 12, 7)) == []


def _ending(q):
    return " ".join(q.rstrip("?").split()[-2:])


def test_slots_ask_in_their_own_words():
    """2026-12-28 사용자: 네 장 중 세 장이 '2~3개 비교해서 추천해 줘'로 끝났다 — 칸마다 주제에 맞는 말, 끝말도 서로 다르게."""
    rising = [cp.fill(t.text, "곶감") for t in cp.TEMPLATES if t.id.startswith("r_")]
    events = [cp.fill(x.text, "곶감") for texts in cp.EVENT_TEXTS.values() for x in texts]
    weather = [q for rows in hc.WEATHER_CARDS.values() for _kw, q in rows]
    assert all(q.startswith("요즘 ") for q in rising)
    assert not [q for q in rising + events + weather if "비교해" in q]
    for a, b in ((rising, events), (rising, weather)):
        assert not {_ending(q) for q in a if "추천해 줘" in q} & {_ending(q) for q in b}
    # 날씨 카드는 '찾아줘' — '찾아줘'면 다른 답이 나오는 단팥죽만 예외
    assert [q.split(",")[0] for q in weather if q.endswith("추천해 줘")] == ["단팥죽"]


def test_rising_cards_only_use_rising_texts():
    """'곶감'·'귤'처럼 직접 적은 질문이 있어도 '지금 오르는' 칸에는 그 칸의 문장만."""
    for i in range(7):
        for r in _slots(dt.date(2026, 12, 21) + dt.timedelta(days=i))[hc.SLOT_RISING]:
            assert cp.BY_ID[r["tpl"]].slot == hc.SLOT_RISING


def test_josa_and_avoid_kinds():
    assert cp.fill("{kw}{rang} 같이", "레몬즙") == "레몬즙이랑 같이" and cp.fill("{kw}{rang} 같이", "치즈") == "치즈랑 같이"
    k = cp.kinds_of("그릭요거트")
    assert not cp.fits(cp.BY_ID["d_lunchbox"], k)                       # 간식은 도시락 반찬 카드에 안 씀
    assert not cp.fits(cp.BY_ID["s_season"], cp.kinds_of("고구마말랭이"))  # 가공 간식에 '제철이 언제야' 안 씀


def test_rest_window_shrinks_to_pool_size():
    """칸에 맞는 틀이 4개면 쉬는 기간은 3일 — 4일 전에 쓴 틀은 다시 쓸 수 있다 (완화로 세지 않음)."""
    assert cp.resting({"l_one": 4, "l_steps": 2}, 4) == {"l_steps"}
    assert cp.resting({"l_one": 4}, 20) == {"l_one"}                    # 틀이 많으면 7일 그대로
    assert cp.resting({"x"}, 3) == {"x"}                                # 예전 형식(set)


def test_build_slots_without_chat_service(monkeypatch):
    """맥 시스템 파이썬처럼 대화 서비스를 못 불러와도(route_of → None) 예시를 만들고, 애매한 질문은 쓰지 않는다 (12-02 10:00 멈춤)."""
    monkeypatch.setattr(cp, "route_of", lambda text: None)
    slots = _slots(dt.date(2026, 12, 2))
    assert all(slots[k] for k in slots)
