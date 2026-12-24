"""2026-12-24 급상승 이유 후보 — 뛴 날 앞뒤의 뉴스·유튜브·인스타그램 (모의 시험, 실제 호출 없음).

지수는 2026-12-24 리포트의 실제 모양: 소문난할아버지김(12-20 급등) · 오설록해리포터(12-11·14·21) · 박향희김(서서히).
"""

from __future__ import annotations

import datetime as dt
import json

import pytest

from app.services.recipe_chat.discover import InstagramHashtags, SearchError
from app.services.trends import cause_candidates as C
from app.services.trends import surge as S


def series(values, end="2026-12-23"):
    e = dt.date.fromisoformat(end)
    return [
        {"date": (e - dt.timedelta(days=len(values) - 1 - i)).isoformat(), "value": v} for i, v in enumerate(values)
    ]


GIM = series([3.6, 6.4, 2.3, 2.5, 2.7, 2.8, 2.3, 2.6, 4.8, 2.2, 100, 66.8, 48.1, 32.4])
OSULLOC = series([6, 6, 6, 6, 8.8, 76.9, 37.6, 34.2, 100, 52.9, 42.5, 48.4, 51.3, 37.4, 78.5, 91.5, 74.1, 74.6])
SLOW = series([10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 22, 24, 26, 28])


def hit(title, date, link=None, desc=None, source="a.com"):
    return {
        "title": title,
        "date": date,
        "link": link or f"https://a.com/{abs(hash((title, date)))}",
        "source": source,
        "desc": desc,
    }


def test_spike_days_find_the_real_jump_not_the_early_wobble():
    assert C.spike_days(GIM)[-1] == "2026-12-20"  # 21일은 내려오는 중이라 뛴 날이 아니다
    assert C.spike_days(OSULLOC) == ["2026-12-11", "2026-12-14", "2026-12-21"]
    assert C.spike_days(SLOW) == [] and C.spike_days([]) == []


def test_only_dates_around_a_spike_fit():
    assert C.fit("2026-12-20", ["2026-12-20"]) == ("2026-12-20", 0)
    assert C.fit("2026-12-17", ["2026-12-20"]) == ("2026-12-20", -3)
    for day in ("2023-07-25", "2026-12-16", "2026-12-22", None, "?"):
        assert C.fit(day, ["2026-12-20"]) is None


@pytest.mark.parametrize(
    "keyword,form,text,want",
    [
        ("한효주김", "한효주 김", "'한효주 김' 또 품절", True),
        ("한효주김", "한효주 김", "한효주 김고은 재회", False),
        ("할아버지김", "할아버지김", "할아버지 김일성의 그림자", False),
        ("할아버지김", "할아버지김", "소문난 할아버지 김, 또 품절", True),
        ("할아버지김", "할아버지김", "한효주 할아버지김!", True),
        ("애슐리홈파티세트", "애슐리 홈파티세트", "애슐리 홈파티 세트 출시", True),
        ("치즈플래터", "치즈 플래터", "치즈볼이 인기였고 새로 나온 치킨과 감자튀김을 담은 플래터", False),
        ("팥", "팥", "국산 팥이 비싸졌다", True),
        ("팥", "팥", "동지 팥죽 나눔", False),
        ("팥", "팥", "통팥 앙금", False),
        ("오설록해리포터", "오설록 해리포터", "오설록, 해리포터와 협업", True),
        ("오설록해리포터", "오설록 해리포터", "해리포터 새 드라마", False),
        ("웨이파", "웨이파", "중화 조미료 웨이파로 볶음밥", True),
    ],
)
def test_name_match(keyword, form, text, want):
    assert C.matcher(keyword, form)(text) is want


def test_spacing_is_learned_from_titles():
    assert C.spaced("오설록해리포터", ["오설록 해리포터 개봉기", "[오설록] 해리포터"]) == "오설록 해리포터"
    assert C.spaced("이삐어묵탕", ["이삐어묵탕 후기"]) == "이삐어묵탕"


def test_old_story_is_dropped_and_clue_articles_are_marked():
    blogs = [hit(f"한효주도 반한 김, 핑계고 그 김 {n}", "2026-12-23") for n in range(6)]
    asked = []

    def news(q, sort):
        asked.append(q)
        if set(q.split()) == {"한효주", "핑계고"}:
            return [hit("한효주, '핑계고' 시상식 참석", "2026-12-21"), hit("한효주 '핑계고' 출연", "2023-07-25")]
        return [hit("소문난 할아버지김 주문 폭주", "2023-07-25")]

    got = C.find({"keyword": "소문난할아버지김", "series": GIM, "blog": {}}, news=news, blog=lambda _k: blogs)
    assert got["status"] == "ok" and [r["date"] for r in got["rows"]] == ["2026-12-21"]
    assert got["rows"][0]["match"] == "clue" and got["rows"][0]["lag"] == 1
    assert "desc" not in got["rows"][0]  # 기사 요약은 남기지 않는다


def test_enough_named_articles_skip_the_small_quota_searches_and_copies_are_merged():
    news = [
        hit("오설록 해리포터 컬렉션 출시", "2026-12-14"),
        hit("오설록, 해리포터 컬렉션 출시", "2026-12-14"),
        hit("연말 선물 고르기", "2026-12-20", desc="오설록 해리포터 티 박스"),
    ]

    def video(*_a):
        raise AssertionError("유튜브를 부르지 않아야 한다")

    got = C.find(
        {"keyword": "오설록해리포터", "series": OSULLOC, "blog": {"latest": [{"title": "오설록 해리포터 후기"}]}},
        news=lambda _q, _s: news,
        video=video,
    )
    assert [(r["same"], r["in_title"]) for r in got["rows"]] == [(2, True), (1, False)]


def test_failed_search_is_not_reported_as_nothing_found():
    def broken(*_a):
        raise SearchError("HTTP 500")

    item = {"keyword": "웨이파", "series": GIM, "blog": {}}
    assert C.find(item, news=broken)["status"] == "failed"
    assert C.find(item, news=broken, video=lambda *_a: [])["status"] == "none"
    assert C.find(item, news=lambda *_a: [])["status"] == "none"
    assert C.find({**item, "series": SLOW}, news=broken)["status"] == "gradual"


class FakeInstagram:
    def __init__(self, used):
        self.used, self.asked = used, []

    def searched_tags(self):
        return self.used

    def top(self, tag):
        self.asked.append(tag)
        return [
            {"link": "https://www.instagram.com/p/old/", "date": "2025-01-01", "likes": 9999},
            {"link": "https://www.instagram.com/p/x/", "date": "2026-12-20", "likes": 5},
        ]


def _items(n):
    return [
        {
            "keyword": f"식품{i}",
            "cause_candidates": {
                "spikes": ["2026-12-20"],
                "rows": [],
                "checked": ["news"],
                "failed": [],
                "status": "none",
            },
        }
        for i in range(n)
    ]


def test_instagram_keeps_inside_the_weekly_hashtag_limit():
    ig, items = FakeInstagram([f"t{i}" for i in range(22)] + ["식품4"]), _items(5)
    C.add_instagram(items, ig, new_tags=3)
    assert ig.asked == ["식품0", "식품4"]  # 30 - 6(레시피 몫) - 23 = 새 태그 1개 + 이미 본 태그
    row = items[0]["cause_candidates"]["rows"]
    assert [r["url"] for r in row] == ["https://www.instagram.com/p/x/"] and items[0]["cause_candidates"][
        "status"
    ] == "ok"
    full = FakeInstagram([f"t{i}" for i in range(30)])
    C.add_instagram(_items(3), full)
    assert full.asked == []


def test_instagram_is_not_used_when_the_limit_is_unknown():
    ig = FakeInstagram([])
    ig.searched_tags = lambda: (_ for _ in ()).throw(SearchError("HTTP 400"))
    items = _items(2)
    C.add_instagram(items, ig)
    assert ig.asked == [] and items[0]["cause_candidates"]["failed"] == ["instagram"]


def test_instagram_client_asks_for_no_caption():
    seen = []

    def get(url, params, headers):
        seen.append(params)
        if url.endswith("ig_hashtag_search"):
            return 200, {"data": [{"id": "1"}]}
        return 200, {
            "data": [
                {
                    "timestamp": "2026-12-19T23:30:00+0000",
                    "permalink": "https://www.instagram.com/p/x/",
                    "like_count": 3,
                }
            ]
        }

    assert InstagramHashtags("t", "u", http_get=get).top("팥죽") == [
        {"link": "https://www.instagram.com/p/x/", "date": "2026-12-20", "likes": 3}
    ]  # 한국 날짜
    assert "caption" not in seen[1]["fields"] and "username" not in seen[1]["fields"]


def test_ai_guess_sees_articles_near_the_jump():
    items, sent = [{"keyword": "오설록해리포터", "series": OSULLOC, "blog": {"status": "none"}}], []

    def ask(text):
        sent.append(json.loads(text))
        return {"cause": "협업 제품 출시로 보여요", "kind": "출시·한정", "confidence": "mid"}

    S.fill_causes(items, ask, {"news": lambda _q, _s: [hit("오설록해리포터 출시", "2026-12-14")]})
    assert sent[0]["그 무렵 기사·영상"] == ["2026-12-14 오설록해리포터 출시"] and "기사" in items[0]["cause"]["label"]


def _report():
    return {
        "generated_at": "2026-12-24T10:00:00+09:00",
        "data_until": "2026-12-23",
        "items": [
            {
                "keyword": "황새치뱃살",
                "status": "surging",
                "ratio_recent": 3.0,
                "onset": None,
                "ask": "",
                "rank_trend": {},
                "blog": {},
                "series": [],
                "cross": {"n": 0, "of": 2, "parts": {}},
                "cause": None,
                "cause_candidates": {"spikes": [], "rows": [{"title": "비밀 후보"}]},
            }
        ],
    }


@pytest.mark.parametrize(
    "kinds,shown", [(["youtube"], None), (["press", "youtube"], "press 문장"), (["broadcast"], "broadcast 문장")]
)
def test_customers_see_only_press_and_broadcast_and_never_candidates(kinds, shown):
    events = [
        {"label": f"{k} 문장", "url": f"https://a.com/{k}", "date": f"2026-12-0{n + 1}", "kind": k}
        for n, k in enumerate(kinds)
    ]
    rep = S.with_confirmed_causes(_report(), lambda _k: events)
    view = S.public_view(rep)
    assert view["items"][0]["cause"] == shown and "비밀 후보" not in json.dumps(view, ensure_ascii=False)


def test_clue_words_must_be_in_the_title_and_body_only_articles_are_capped():
    blogs = [hit(f"지리델피아 교회 요한계시록 {n}", "2026-12-20") for n in range(5)]
    church = hit("중학생부터 88세까지 암송시험 도전", "2026-12-20", desc="교회에서 요한계시록을")
    body = [
        hit(t, "2026-12-20", desc="지리델피아 소식") for t in ("가을 산행", "새 도로 개통", "겨울 축제", "장터 소개")
    ]
    item = {"keyword": "지리델피아", "series": GIM, "blog": {}}
    assert C.find(item, news=lambda _q, _s: [church], blog=lambda _k: blogs)["status"] == "none"
    assert len(C.find(item, news=lambda _q, _s: body, blog=lambda _k: blogs)["rows"]) == C.MAX_BODY_ROWS


def test_photo_captions_of_one_event_become_one_row():
    titles = ["액운 막는 동지 팥죽", "동지 팥죽 만들어요", "동지 팥죽 쑤는 풍경", "대전 신흥사 동지 팥죽"]
    got = C.find(
        {"keyword": "팥죽", "series": GIM, "blog": {}}, news=lambda _q, _s: [hit(t, "2026-12-20") for t in titles]
    )
    assert [r["same"] for r in got["rows"]] == [4]
