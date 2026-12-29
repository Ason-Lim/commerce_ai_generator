"""식품에 대해 묻는 말에 알차게 답하고 다음 이야기로 잇는다 (2026-12-29 사용자, 샌드위치 야채 대화)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.chat import first_read as fr
from app.services.chat import food_talk as ft
from app.services.commerce import coupang_gaps
from app.services.recipe_chat.discover import Hit, SearchError
from tests.services.chat.carbonara_world import service

ROOT = Path(__file__).resolve().parents[3]
FOOD = ROOT / "frontend/src/assets/food"

LEAF = {
    "topic": "샌드위치 잎채소",
    "foods": ["로메인", "양상추", "오이"],
    "answer": "샌드위치에는 양상추나 로메인 같은 잎채소를 가장 많이 넣어요.",
    "points": [
        {"name": "양상추", "text": "물기가 많고 아삭해서 가볍게 먹기 좋아요."},
        {"name": "로메인", "text": "잎이 도톰해서 소스가 닿아도 쉽게 숨이 죽지 않아요. 100g에 3,000원이에요."},
        {"name": "오이", "text": "혈압에 좋은 효과가 있어요."},
    ],
    "steps": [],
    "tip": "물기를 잘 닦아야 빵이 눅눅해지지 않아요.",
    "next": ["양상추 갈변 막는 법", "로메인 상추 고르는 법", "로메인 효능 종류", "로메인 차이", "사 먹기"],
}
HOW = dict(
    LEAF,
    topic="샌드위치 양상추 로메인 넣는 법",
    answer="물기를 닦고 빵 크기에 맞춰 접어 넣으면 돼요.",
    points=[],
    steps=[
        {"name": "물기 닦기", "text": "씻은 잎을 마른 천으로 눌러 닦아요."},
        {"name": "로메인 깔기", "text": "굵은 줄기를 눌러 펴고 빵 위에 먼저 깔아요."},
        {"name": "양상추 올리기", "text": "큰 잎을 접어 속재료 위에 올려요."},
    ],
    next=["샌드위치 포장하는 법"],
)


def world(db, *reads, talk=None, media=(None, None)):
    s, shop = service(db)
    rows, asked = iter(reads), []

    def reader(text):
        asked.append(json.loads(text))
        got = (talk or {}).get(asked[-1]["물음"], LEAF)
        if isinstance(got, Exception):
            raise got
        return got

    s.first_reader = lambda _t: next(rows)
    s.talk_reader, s.media_search = reader, media
    sid = None

    def say(text):
        nonlocal sid
        r = s.handle(sid, message=text)
        sid = r["session_id"]
        return r

    say.asked, say.shop = asked, shop
    return say


def md(r) -> str:
    return "\n".join(str(b["data"].get("md") or "") for b in r["blocks"])


def of(r, kind) -> list[dict]:
    return [b["data"] for b in r["blocks"] if b["type"] == kind]


def chips(r) -> list[str]:
    return [c for b in of(r, "chips") for c in b["items"]]


EXPLAIN = {"act": "explain", "confidence": "high", "say": "보통은 양상추나 로메인 같은 잎채소를 말해요."}
FIND = {"act": "find", "confidence": "high", "kinds": ["상추"], "named": True}


class Blog:
    def __init__(self, *titles, fail=False):
        self.titles, self.fail, self.asked = titles, fail, []

    def search(self, q, **_kw):
        self.asked.append(q)
        if self.fail:
            raise SearchError("down")
        return [
            Hit(t, f"https://blog.naver.com/a/{n}", "살림 블로그", "2026-05-01", "blog")
            for n, t in enumerate(self.titles)
        ]


class Video(Blog):
    def search(self, q, **_kw):
        return [
            Hit(h.title, f"https://www.youtube.com/watch?v=abcdef{n}", "채널", h.date, "video")
            for n, h in enumerate(super().search(q))
        ], 9


# 샌드위치·샐러드의 야채 목록은 저장한 보고서가 먼저 답한다 (test_veg_talk_2026_12_29.py). 여기는 AI 가 답하는 길을 본다.
# ── 처음부터 끝까지 ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_sandwich_talk(sqlite_db):
    blog = Blog(
        "샌드위치 양상추 로메인 예쁘게 넣는 법",
        "[협찬] 양상추 로메인 샌드위치",
        "55세도 놀란 양상추 다이어트",
        "오늘 다녀온 카페",
    )
    video = Video("양상추 샌드위치 안 무너지게 쌓는 법", "자동차 세차")
    how = "샌드위치에 양상추와 로메인 상추를 넣는 방법을 보여주세요."
    say = world(sqlite_db, EXPLAIN, FIND, talk={how: HOW}, media=(blog, video))

    r = say("월남쌈에 싸 먹는 잎은 무언가요?")
    assert r["stage"] == ft.STAGE and "가장 많이 넣어요" in md(r) and "**양상추**" in md(r)
    assert "3,000원" not in md(r) and "혈압" not in md(r)
    assert "이어서 **양상추 갈변 막는 법**도 알려 드릴까요?" in md(r)
    assert not any("효능" in c or "사 먹기" in c for c in chips(r))

    r = say("로메인 이미지를 보여주세요")
    assert r["stage"] == ft.PHOTO_STAGE and not of(r, "product_list")
    r = say("양상추 이미지를 보여주세요")
    assert r["stage"] == ft.PHOTO_STAGE and "알아듣지 못했어요" not in md(r)

    r = say(how)
    assert r["stage"] == ft.STAGE and not of(r, "product_list")
    assert "1. **물기 닦기**" in md(r) and "3. **양상추 올리기**" in md(r)

    r = say("블로그나 유튜브 영상을 찾아 주세요")
    got = of(r, "media_links")[0]
    assert [v["title"] for v in got["videos"]] == ["양상추 샌드위치 안 무너지게 쌓는 법"]
    assert [p["title"] for p in got["posts"]] == ["샌드위치 양상추 로메인 예쁘게 넣는 법"]
    assert blog.asked[0] == "샌드위치 양상추 로메인 넣는 법" and len(got["more"]) == 2
    assert say.shop.calls == []
    assert "이어서 **샌드위치 포장하는 법**도 알려 드릴까요?" in md(r)
    r = say("네")
    assert r["stage"] == ft.STAGE and say.asked[-1]["물음"] == "샌드위치 포장하는 법 알려줘"


def test_yes_takes_up_the_offer(sqlite_db):
    say = world(sqlite_db, EXPLAIN, EXPLAIN, EXPLAIN)
    say("월남쌈에 싸 먹는 잎은 무언가요?")
    r = say("네")
    assert say.asked[-1]["물음"] == "양상추 갈변 막는 법 알려줘" and r["stage"] == ft.STAGE
    r = say("아니요 괜찮아요")
    assert "알겠어요" in md(r) and len(say.asked) == 2


def test_a_button_and_typed_words_both_get_an_answer(sqlite_db):
    say = world(sqlite_db, EXPLAIN, EXPLAIN)
    r = say("월남쌈에 싸 먹는 잎은 무언가요?")
    r = say(chips(r)[1])
    assert r["stage"] == ft.STAGE and say.asked[-1]["물음"] == "로메인 상추 고르는 법 알려줘"
    say("상추 추천해줘")
    assert say("양상추 갈변 막는 법 알려줘")["stage"] == ft.STAGE


def test_yes_after_small_talk_goes_back_to_the_food(sqlite_db):
    chat = {"act": "chat", "confidence": "high"}
    say = world(sqlite_db, chat)
    say("상추 추천해줘")
    assert "이어서 볼까요?" in md(say("오늘 날씨가 참 좋네요 그쵸"))
    n = len(say.shop.calls)
    r = say("네")
    assert of(r, "product_list") and "찾을 식품을 알 수 없어서" not in md(r) and len(say.shop.calls) >= n


def test_an_old_offer_is_not_taken_up(sqlite_db):
    say = world(sqlite_db, EXPLAIN)
    say("월남쌈에 싸 먹는 잎은 무언가요?")
    say("상추 추천해줘")
    n = len(say.asked)
    say("네")
    assert len(say.asked) == n


@pytest.mark.parametrize("bad", [RuntimeError("down"), {}, {"answer": "100g에 3,000원이에요."}])
def test_short_answer_stays_when_ai_fails(sqlite_db, bad):
    q = "월남쌈에 싸 먹는 잎은 무언가요?"
    r = world(sqlite_db, EXPLAIN, talk={q: bad})(q)
    assert r["stage"] == "fr_explain" and EXPLAIN["say"] in md(r)


def test_photo_with_a_match_and_without(sqlite_db):
    say = world(sqlite_db)
    r = say("딸기 사진 보여줘")
    assert [p["name"] for p in of(r, "food_photos")[0]["items"]] == ["딸기"]
    r = say("아티초크 어떻게 생겼어?")
    assert not of(r, "food_photos") and "사진이 아직 없어요" in md(r) and of(r, "search_links")


def test_three_different_videos_are_kept():
    video = Video(
        "김밥 안 터지게 마는 법",
        "김밥 안 터지게 마는 법!",
        "옆구리 안 터지는 김밥 말기",
        "김밥 예쁘게 썰기",
        "세차 요령",
    )
    got = ft.find_media("김밥 안 터지게 마는 법", ["김밥"], ["video"], None, video)["video"]
    assert [h.title for h in got] == ["김밥 안 터지게 마는 법", "옆구리 안 터지는 김밥 말기", "김밥 예쁘게 썰기"]


def test_recipe_posts_are_about_the_dish():
    blog = Blog("멸치 육수 끓이는 법", "구수한 된장찌개 끓이는 법", "떡국 멸치육수 레시피")
    got = ft.find_media("멸치 육수 된장찌개 만들기", ["된장찌개"], ["blog"], blog, None)["blog"]
    assert [h.title for h in got] == ["구수한 된장찌개 끓이는 법"] and blog.asked[-1] == "된장찌개"


def test_tags_after_a_title_are_dropped():
    assert ft.bare_title("양상추 세척 보관법 #클래스101 #여성창업") == "양상추 세척 보관법"
    assert ft.bare_title("#김밥") == "#김밥"


def test_videos_after_a_photo_are_about_eating(sqlite_db):
    video = Video("88일차 로메인 상추키우기", "로메인 샐러드 맛있게 먹는 법", "꽃대가 올라온 로메인")
    say = world(sqlite_db, media=(None, video))
    say("로메인 이미지를 보여주세요")
    got = of(say("유튜브 영상 찾아줘"), "media_links")[0]
    assert video.asked[0] == "로메인 먹는 법" and [v["title"] for v in got["videos"]] == [
        "로메인 샐러드 맛있게 먹는 법"
    ]
    assert ft.find_media("상추 키우는 법", ["상추"], ["video"], None, Video("베란다 상추 키우기"))["video"]


def test_what_was_asked_is_not_offered_again():
    state = {"turns": [{"text": "샌드위치에 양상추와 로메인 상추를 넣는 방법을 보여주세요."}]}
    assert ft.fresh(["양상추 샌드위치 넣는 법", "양상추 고르는 법"], state) == ["양상추 고르는 법"]


def test_media_down_or_unset_still_gives_search_pages(sqlite_db):
    for media in ((None, None), (Blog(fail=True), Video(fail=True))):
        r = world(sqlite_db, media=media)("양상추 손질하는 법 영상 찾아줘")
        got = of(r, "media_links")[0]
        assert (
            not got["videos"]
            and got["more"][0]["url"].startswith("https://www.youtube.com/results?")
            and got["note"] is None
        )
        assert "바로 찾지 못했어요" in md(r)


def test_only_short_words_leave_as_a_search():
    got = ft.media_ask("양상추 손질하는 법 010-1234-5678 로 연락 주시면 고맙겠고 영상 찾아줘")
    assert not any(c.isdigit() for c in got["topic"]) and len(got["topic"].split()) <= 6


def test_media_without_a_topic_asks(sqlite_db):
    assert "어떤 음식의 글이나 영상" in md(world(sqlite_db)("유튜브 영상 찾아줘"))


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "say,names",
    [
        ("로메인 이미지를 보여주세요", ["로메인"]),
        ("양상추 사진", ["양상추"]),
        ("양상추랑 로메인 사진 좀 보여줘", ["양상추", "로메인"]),
        ("사과 사진 볼 수 있어?", ["사과"]),
        ("그럼 브리치즈는 어떻게 생겼어요?", ["브리치즈"]),
        ("사진 보여줘", []),
        ("이거 사진 있어?", []),
    ],
)
def test_photo_is_read(say, names):
    assert ft.photo_ask(say) == names


@pytest.mark.parametrize(
    "say",
    ["사진에 있는 딸기도 오는 거야?", "2번 상품 사진 보여줘", "후기 사진 있어?", "사진 찍기 좋은 케이크", "떡국 레시피 사진으로 보여줘", "상추 추천해줘",
     "모양 예쁜 케이크 추천해줘", "사진 올려도 돼?", "우리 강아지 사진 보여줄게", "사과랑 배 모양 차이"],
)  # fmt: skip
def test_photo_is_not_read(say):
    assert ft.photo_ask(say) is None


@pytest.mark.parametrize(
    "say,topic,kinds",
    [
        ("블로그나 유튜브 영상을 찾아 주세요", "", ["blog", "video"]),
        ("관련 영상 있어?", "", ["video"]),
        ("양상추 손질하는 법 영상 찾아줘", "양상추 손질하는 법", ["video"]),
        ("샌드위치 포장에 대한 블로그 글 보여줘", "샌드위치 포장", ["blog"]),
        ("그럼 유튜브는?", "", ["video"]),
    ],
)
def test_media_is_read(say, topic, kinds):
    assert ft.media_ask(say) == {"topic": topic, "kinds": kinds}


@pytest.mark.parametrize(
    "say",
    ["유튜브에서 난리난 간식 추천해줘", "블로그에 올릴 글 써줘", "https://youtu.be/abc 이 영상 레시피", "된장찌개 유튜브 레시피 찾아줘", "요즘 유튜브에 나오는 과자",
     "블로그에서 본 떡 찾아줘", "상추 추천해줘", "영상 보면서 먹을 과자"],
)  # fmt: skip
def test_media_is_not_read(say):
    assert ft.media_ask(say) is None


@pytest.mark.parametrize("say", ["네", "네 알려주세요", "응 보여줘", "좋아요", "그래 부탁해", "알려줘", "네네!"])
def test_yes(say):
    state = {"offer": {"say": "가", "stage": "food_talk", "at": 1}, "turns": [{"stage": "food_talk"}]}
    assert ft.answered(say, state) == "yes"
    assert ft.answered(say, dict(state, turns=[*state["turns"], {"stage": "shopping"}])) is None
    assert ft.answered(say, {}) is None


@pytest.mark.parametrize("say", ["네 그런데 상추 가격은?", "상추 알려줘", "좋아요 누르는 법", "어묵"])
def test_not_yes(say):
    state = {"offer": {"say": "가", "stage": "food_talk", "at": 1}, "turns": [{"stage": "food_talk"}]}
    assert ft.answered(say, state) is None


@pytest.mark.parametrize(
    "say,on",
    [
        ("샌드위치에 들어가는 파란 야채는 무언가요?", True),
        ("김밥 안 터지게 마는 법 알려줘", True),
        ("상추랑 깻잎 차이가 뭐야?", True),
        ("오늘 저녁 뭐 먹지?", False),
        ("간식 뭐가 좋아? 추천해줘", False),
        ("상추 추천해줘", False),
    ],
)
def test_answer_starts_early_only_for_questions(say, on):
    assert ft.ahead(say) is on


def test_asking_how_is_not_shopping():
    got, _ = fr.validate(FIND, "샌드위치에 양상추와 로메인 상추를 넣는 방법을 보여주세요.")
    assert got["act"] == "explain"
    got, _ = fr.validate(FIND, "쌈 싸 먹는 방법에 맞는 상추 상품 찾아줘")
    assert got["act"] == "find"


def test_refused_food_is_not_suggested():
    got = ft.checked(LEAF, "샌드위치 야채 뭐 넣어?", ["오이", "로메인"])
    assert got is None  # 바로 하는 답에 빼 달라는 식품이 들어 있다
    got = ft.checked(LEAF, "샌드위치 야채 뭐 넣어?", ["오이"])
    assert got["foods"] == ["로메인", "양상추"] and "오이" not in ft.answer_md(got)


def test_a_gap_in_the_order_is_not_shown_as_an_order():
    broken = dict(HOW, steps=[*HOW["steps"], {"name": "두기", "text": "10분 두세요."}])
    got = ft.checked(broken, "넣는 법")
    assert not got["steps"] and len(got["points"]) == 3


# ── 사진 표 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_photo_table_has_files_and_credits():
    credits = (FOOD / "CREDITS.md").read_text(encoding="utf-8")
    assert len(ft._table()) > 100
    for name, v in ft._table().items():
        p = v["photo"]
        file = p[1:] if p.startswith("/") else p if "/" in p else f"cheese/{p}"
        assert (FOOD / f"{file}.jpg").exists() and f"{file}.jpg" in credits, name
        assert v["by"] and v["license"] and v["url"].startswith("https://"), name


# ── 붙여 쓴 별명 ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_glued_nickname_falls_back_to_the_food():
    titles = ["그릴보이 보일링 씨푸드 1.45kg", "바다자리 보일링씨푸드 3~4인분", "훈훈수산 해물플레터"]
    assert coupang_gaps.tail_query("용암보일링시푸드", titles) == "보일링시푸드"
    assert coupang_gaps.tail_query("용암보일링시푸드", titles[1:]) is None
    assert coupang_gaps.tail_query("유기농블루베리", ["냉동 블루베리", "생 블루베리"]) is None
    assert coupang_gaps.tail_query("새우볶음우동", ["볶음우동 2인분", "해물 볶음우동"]) is None


def test_glued_nickname_when_only_strangers_come_back():
    """실제 쿠팡은 '용암보일링시푸드'에 스네일 크림과 칫솔 거치대를 줬다."""
    from app.domain.commerce.requests import SearchRequest
    from app.services.commerce.search import collect
    from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

    asked = []

    def shop(q, *_a):
        asked.append(q)
        if q == "보일링시푸드":
            return {
                "items": [
                    _cp("바다자리 보일링씨푸드 3~4인분", 32900, 1),
                    _cp("배타고 보일링씨푸드 해물 플레터", 29800, 2),
                ]
            }
        return {"items": [_cp("달팽이 스네일 크림 50ml", 9900, 3), _cp("칫솔 거치대", 5900, 4)]}

    got = collect(SearchRequest(text="용암보일링시푸드", limit=10), shopping=shop, annotate_prices=False)
    assert got["found"] == 2 and got["searched_as"] == "보일링시푸드" and asked[-1] == "보일링시푸드"
    n = len(asked)
    assert collect(SearchRequest(text="가나다라마바사", limit=10), shopping=shop, annotate_prices=False)["found"] == 0
    assert len(asked) - n <= 4
    assert coupang_gaps.tail_guesses("유기농블루베리") == [] and coupang_gaps.tail_guesses("새우볶음우동") == []


def test_glued_nickname_search_says_so():
    from app.domain.commerce.requests import SearchRequest
    from app.services.commerce.search import collect
    from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

    items = [_cp("그릴보이 보일링 씨푸드 1.45kg", 32900, 1), _cp("바다자리 보일링씨푸드 1.5kg", 29800, 2)]
    got = collect(
        SearchRequest(text="용암보일링시푸드", limit=10), shopping=lambda *_a: {"items": items}, annotate_prices=False
    )
    assert got["found"] == 2 and got["searched_as"] == "보일링시푸드"
    assert "'용암보일링시푸드'**라고 적힌 상품은 찾지 못해서" in got["search_note"]
