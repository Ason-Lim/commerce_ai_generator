"""빈 계기 칸의 추정 — 근거가 있을 때만, 관리자 화면에만 (2026-12-24 사용자 요청)."""

import datetime as dt
import json

from app.services.trends import cause_candidates, cause_guess
from app.services.trends import surge as S

XMAS = {"date": "2026-12-25", "event": "크리스마스", "type": "fixed", "note": "케이크·와인·치킨·스테이크"}
EVE = {**XMAS, "date": "2026-12-24", "event": "크리스마스이브"}
SOLSTICE = {"date": "2026-12-22", "event": "동지", "type": "solar_term", "note": "팥죽·팥·새알심"}
ROWS = [SOLSTICE, EVE, XMAS]


def item(kw, day="2026-12-21", kind=None, text="성탄 케이크 수요가 몰린 시기예요", rows=()):
    cause = {"cause": text, "kind": kind, "label": "AI 추정", "public": True} if kind else None
    return {"keyword": kw, "cause": cause, "cause_candidates": {"spikes": [day], "rows": list(rows), "status": "none"}}


def test_blank_cause_gets_a_guess_with_its_basis():
    row = {"kind": "news", "title": "생크림 케이크 기사", "url": "https://a.kr/1", "date": "2026-12-21"}
    items = [item("서울우유생크림"), item("생크림", kind="선물·시즌", rows=[row]), item("케이크시트", kind="선물·시즌"),
             item("안심스테이크", kind="할인·행사")]  # fmt: skip
    cause_guess.fill(items, ROWS)
    c = items[0]["cause"]
    assert c["cause"] == "크리스마스를 앞두고 찾는 사람이 늘어난 것으로 보여요"
    assert c["basis"] == [
        "'생크림'도 같은 날(12월 21일) 뛰었어요",
        "크리스마스가 12월 25일이에요",
        "케이크시트, 안심스테이크도 함께 뛰었어요",
    ]
    assert c["public"] is False and c["label"].startswith("추정") and not S._public(c)
    assert items[0]["cause_candidates"]["related"]["keyword"] == "생크림"
    assert items[1]["cause"]["label"] == "AI 추정"  # 이미 있는 계기는 그대로


def test_no_guess_without_a_link():
    items = [item("코앤삼백초lhf618"), item("박향희김", kind="불명", text="제목에서 계기를 찾지 못했어요"),
             item("케이크시트", kind="선물·시즌"), item("안심스테이크", kind="선물·시즌")]  # fmt: skip
    cause_guess.fill(items, ROWS)
    assert items[0]["cause"] is None and items[1]["cause"]["kind"] == "불명"


def test_same_name_but_another_day_is_not_a_link():
    items = [
        item("서울우유생크림", day="2026-12-10"),
        item("생크림", kind="선물·시즌"),
        item("케이크시트"),
        item("안심스테이크"),
    ]
    cause_guess.fill(items, ROWS)
    assert items[0]["cause"] is None and "related" not in items[0]["cause_candidates"]


def test_event_food_and_relative_reason():
    items = [item("팥죽"), item("할아버지김", kind="방송", text="방송에서 언급됐어요"), item("소문난할아버지김")]
    cause_guess.fill(items, ROWS)
    assert items[0]["cause"]["cause"] == "동지를 앞두고 찾는 사람이 늘어난 것으로 보여요"
    assert items[2]["cause"]["cause"] == "방송에서 언급됐어요" and items[2]["cause"]["public"] is False


def test_quiz_answers_are_not_candidates():
    series = [{"date": f"2026-12-{d:02d}", "value": 100.0 if d == 22 else 10.0} for d in range(10, 24)]
    news = lambda _q, _s: [{"title": t, "link": f"https://a.kr/{n}", "date": "2026-12-22", "source": "a"}  # noqa: E731
                           for n, t in enumerate(["12월 22일 카카오뱅크 낮 퀴즈 ‘생크림’", "생크림 케이크 예약 몰려"])]  # fmt: skip
    got = cause_candidates.find({"keyword": "생크림", "series": series}, news=news)
    assert [r["title"] for r in got["rows"]] == ["생크림 케이크 예약 몰려"]


def test_customer_sees_only_calendar_demand_marked_as_a_guess():
    items = [item("서울우유생크림"), item("생크림", kind="선물·시즌"), item("케이크시트", kind="선물·시즌"),
             item("안심스테이크", kind="할인·행사"), item("할아버지김", kind="방송", text="방송에서 언급됐어요"),
             item("소문난할아버지김"), item("와인안주", kind="방송", text="방송에서 언급됐어요")]  # fmt: skip
    cause_guess.fill(items, ROWS)
    text = "크리스마스를 앞두고 찾는 사람이 늘어난 것으로 보여요"
    assert [(it["season"] or {}).get("text") for it in items] == [text] * 4 + [None] * 3
    for it in items:
        it.update(status="surging", ratio_recent=5.0, onset="2026-12-21", rank_trend={}, blog={}, series=[],
                  cross={"n": 0, "of": 0, "parts": {}}, ask="x")  # fmt: skip
    rep = {"data_until": "2026-12-23", "generated_at": "2026-12-24T10:00:00+09:00", "items": items}
    seen = {x["keyword"]: S.customer_item(x) for x in S.public_view(rep)["items"]}
    assert "서울우유생크림" not in seen          # 2026-12-26: 함께 오른 '생크림' 카드에 관련 검색어로 들어간다
    assert seen["생크림"]["guess"] == text and seen["생크림"]["cause"] is None
    assert not any("방송에서" in str(v) for v in seen.values())


def test_confirmed_cause_wins_over_the_guess():
    it = item("케이크시트", kind="선물·시즌")
    it.update(status="surging", ratio_recent=5.0, onset="2026-12-21", rank_trend={}, blog={}, series=[], ask="x",
              cross={"n": 0, "of": 0, "parts": {}}, season={"text": "추정 문장", "event": "크리스마스", "with": []},
              cause={"cause": "보도에 나왔어요", "kind": "보도", "label": S.CONFIRMED_LABEL, "url": "https://a.kr/1"})  # fmt: skip
    [got] = S.public_view({"data_until": "2026-12-23", "generated_at": "x", "items": [it]})["items"]
    assert got["cause"] == "보도에 나왔어요" and got["guess"] is None


def test_why_answer_says_it_is_a_guess():
    from app.services.chat import trend_facts, trend_why

    it = {**item("케이크시트"), "status": "surging", "ratio_recent": 3.4,
          "season": {"text": "크리스마스를 앞두고 찾는 사람이 늘어난 것으로 보여요", "event": "크리스마스", "with": ["생크림"]}}  # fmt: skip
    f = {"kw": "케이크시트", "asked": None, "item": it, "until": "2026-12-23", "report": True, "rank": None,
         "rank_date": None, "near": None, "src": ""}  # fmt: skip
    md = trend_facts.why_md(f)
    assert (
        "**추정**: 크리스마스를 앞두고" in md and "생크림 검색도 함께 늘었어요" in md and "확인된 이유는 아니에요" in md
    )
    assert "짐작해서 말하지 않을게요" not in md
    for kind in ("cause", "split", "sum"):
        assert "**추정**" in trend_why.answer(kind, "케이크시트", "왜?", f)[0]
    f["item"] = {**it, "season": None}
    assert (
        trend_facts.NO_CAUSE in trend_facts.why_md(f)
        and "추정" not in trend_why.answer("cause", "케이크시트", "왜?", f)[0]
    )
    assert trend_facts.guess_line({**f, "item": it, "src": "출처 있음"}) is None


def test_each_food_gets_its_own_event():
    """12-24 실제 목록: 팥죽에 '크리스마스를 앞두고', 케이크시트에 '동지를 앞두고'가 붙었다."""
    items = [item("팥죽", kind="선물·시즌", text="동짓날 팥죽 기사가 많았어요"), item("팥", kind="선물·시즌", text="동짓날 기사가 많았어요"),
             item("케이크시트", kind="선물·시즌"), item("크리스마스과자선물세트", kind="선물·시즌"), item("안심스테이크", kind="할인·행사"),
             item("랍스터테일", kind="선물·시즌", text="특별한 날 음식을 찾는 때예요")]  # fmt: skip
    cause_guess.fill(items, ROWS)
    assert [(it["season"] or {}).get("event") for it in items] == ["동지"] * 2 + ["크리스마스"] * 3 + [None]


def test_past_event_is_told_as_around_that_time(tmp_path, monkeypatch):
    """12-24: 동지(12-22)가 지났는데 팥죽에 '동지를 앞두고'가 나왔다. 리포트를 만든 뒤 날이 바뀌어도 맞아야 한다."""
    items = [item("팥죽"), item("케이크시트"), item("크리스마스과자선물세트")]
    cause_guess.fill(items, ROWS)
    rep = {"status": "ok", "data_until": "2026-12-23", "generated_at": "x", "items": items}
    monkeypatch.setattr(S, "failed", lambda _r: False)
    monkeypatch.setattr(S, "report_dir", lambda _env=None: tmp_path)
    (tmp_path / "surge_2026-12-24.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")

    def told(day):
        monkeypatch.setattr(S, "now_kst", lambda: dt.datetime.fromisoformat(f"{day}T09:00:00+09:00"))
        got = S.load()["items"]
        assert [it["season"]["text"] for it in got] == [it["cause"]["cause"] for it in got]
        return [it["season"]["text"].split(" 찾는")[0] for it in got[:2]]

    assert told("2026-12-22") == ["동지를 앞두고", "크리스마스를 앞두고"]
    assert told("2026-12-24") == ["동지 무렵에", "크리스마스를 앞두고"]
    assert told("2026-12-26") == ["동지 무렵에", "크리스마스 무렵에"]


def test_old_report_without_event_date_keeps_its_text():
    it = {"season": {"text": "동지를 앞두고", "event": "동지", "with": []}, "cause": None}
    cause_guess.retell([it, {}], dt.date(2026, 12, 26))
    assert it["season"]["text"] == "동지를 앞두고"
