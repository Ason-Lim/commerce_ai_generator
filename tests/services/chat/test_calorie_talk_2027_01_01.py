"""2027-01-01 사용자: 음식별 칼로리와, 손님에게 맞춘 칼로리 낮은 음식 추천 (calorie_talk.py)."""

import re

import pytest

from app.services import food_report
from app.services.chat import calorie_talk as ct
from tests.dialog_eval.world import World


@pytest.fixture(params=[False, True], ids=["규칙", "AI 먼저"])
def w(sqlite_db, request):
    w = World(sqlite_db)
    w.read = []

    def reader(*a):
        w.read.append(a)
        return {"act": "find", "confidence": "high"}

    w.s.first_reader = reader if request.param else None
    return w


def names(text: str) -> list[str]:
    return re.findall(r"^\d\. \*\*(.+?)\*\*", text, re.M)


def totals(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"^\d\. .+?\*\*약 (\d+)kcal\*\*", text, re.M)]


# ── 자료 ──────────────────────────────────────────────────────────────────────────────────────────────────────────


def test_every_value_is_per100_times_weight():
    for name, v in ct.items().items():
        assert v["code"] and v["per100"] >= 0, name
        if "kcal" in v:
            assert abs(v["kcal"] - v["per100"] * v["g"] / 100) <= 0.51, name
        else:
            assert v["form"] == "재" and not v["meals"], name


def test_own_name_is_read_as_itself():
    for name in ct.items():
        if "(" in name:  # '삼겹살(생것)'은 표에서 구분하려고 붙인 이름이다
            continue
        assert [f["name"] for f in ct.foods(f"{name} 칼로리")[0]] == [name], name


def test_rows_fit_the_food_report_table():
    rows = food_report.rows_of(ct.TOPIC)
    assert len({(r["kind"], r["name"]) for r in rows}) == len(rows)
    assert food_report.assemble(rows)["items"] == ct.items()


# ── 칼로리 물음 ────────────────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("say", "has"),
    [
        ("비빔밥 몇 칼로리야?", "약 639kcal"),
        ("김치찌개 칼로리", "약 576kcal"),  # 밥까지
        ("떡볶이 2인분 칼로리", "약 518kcal"),
        ("두부 300g 칼로리", "약 291kcal"),
        ("밥 한 공기 칼로리", "약 332kcal"),
        ("바나나 칼로리", "100g에 **약 77kcal**"),
        ("김밥 한 줄이랑 라면 합치면 몇 칼로리?", "약 773kcal"),
        ("사과랑 바나나 중에 칼로리 낮은 건?", "**사과** 쪽이 더 낮아요"),
        ("참치김밥 열량 알려줘", "**참치김밥은**"),
    ],
)
def test_amount(w, say, has):
    r = w.ask(say)
    assert r["stage"] == ct.STAGE and has in r["text"] and "식약처" in r["text"]
    assert not r["queries"] and not w.read


@pytest.mark.parametrize("say", ["마라샹궈 칼로리", "신라면 칼로리", "아이스크림 칼로리"])
def test_unknown_food_gets_no_number(w, say):
    r = w.ask(say)
    assert r["stage"] == ct.STAGE and "숫자로 말씀드리지 않을게요" in r["text"]
    assert not re.search(r"\d+\s*kcal", r["text"])


# ── 추천 ──────────────────────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("say", "cap"),
    [
        ("칼로리 낮은 저녁 추천", 500),
        ("저칼로리 음식 추천해줘", 500),
        ("다이어트 중인데 뭐 먹지", 500),
        ("남편이 다이어트 중인데 저녁 뭐 해줄까", 500),
        ("400칼로리 이하 점심", 400),
        ("살 안 찌는 야식", 350),
        ("밤에 먹어도 살 안 찌는 음식", 350),
    ],
)
def test_pick_stays_under_the_line(w, say, cap):
    r = w.ask(say)
    assert r["stage"] == ct.STAGE and len(names(r["text"])) == 3
    assert all(n <= cap for n in totals(r["text"])) and f"{cap}kcal 이하" in r["text"]
    assert not r["queries"] and not w.read


def test_soup_is_never_offered_as_a_meal_by_itself(w):
    w.ask("칼로리 낮은 저녁 추천")
    text = w.ask("국물 있는 걸로")["text"]
    for line in re.findall(r"^\d\. .+$", text, re.M):
        name = re.search(r"\*\*(.+?)\*\*", line)[1]
        assert ct.items()[name]["form"] not in ("국", "반") or "+ 밥" in line
    assert all(n >= ct.MEAL_FLOOR for n in totals(text))


def test_follow_ups_keep_and_add_conditions(w):
    w.ask("칼로리 낮은 저녁 추천")
    w.ask("국물 있는 걸로")
    r = w.ask("매운 거 빼고")
    got = [ct.items()[n] for n in names(r["text"])]
    assert all("국물" in v["traits"] and "매운" not in v["traits"] for v in got) and len(got) == 3
    low = min(totals(r["text"]))
    lower = w.ask("더 낮은 건?")
    assert totals(lower["text"]) and max(totals(lower["text"])) < low
    other = w.ask("다른 거 보여줘")
    assert names(other["text"]) and not set(names(other["text"])) & (set(names(r["text"])) | set(names(lower["text"])))
    assert "맵지 않은 것" in other["text"]


def test_excluded_foods_stay_out(w):
    r = w.ask("땅콩이랑 새우 빼고 칼로리 낮은 저녁 추천해줘")
    assert (
        r["stage"] == ct.STAGE
        and "새우 뺌" in r["text"]
        and "한 번 더 확인" in r["text"]
        or "만들 때 빼 주세요" in r["text"]
    )
    for _ in range(3):
        assert all("새우" not in ct.items()[n]["has"] for n in names(r["text"]))
        r = w.ask("다른 거 보여줘")


def test_exclusion_said_earlier_in_the_talk_is_kept():
    _, _, rows = ct.pick_md(ct.read("단백질 많고 칼로리 낮은 저녁 추천"), ["소고기", "해물"])
    assert rows and not any({"소고기", "해물", "새우", "생선"} & set(r["v"]["has"]) for r in rows)


def test_excluded_word_keeps_its_last_letter():
    assert ct.read("오이 빼고 칼로리 낮은 점심")["out"] == ["오이"]
    assert ct.read("새우가 들어간 거 빼고 칼로리 낮은 점심")["out"] == ["새우"]


def test_instead_of_a_food(w):
    r = w.ask("라면 대신 칼로리 낮은 거")
    assert "**라면**은 약 451kcal" in r["text"] and all(n < 451 for n in totals(r["text"]))
    assert "라면" not in names(r["text"])


def test_no_promise_about_weight(w):
    for say in ("살 안 찌는 야식", "다이어트에 좋은 음식"):
        text = w.ask(say)["text"]
        assert "빠지는지는" in text and not re.search(r"살이 (?:안 찌|빠져요)|효과", text)


def test_nth_pick_opens_its_recipe(w, monkeypatch):
    shown = names(w.ask("칼로리 낮은 저녁 추천")["text"])
    assert ct.read("2번 레시피 알려줘", {"shown": shown}) == {"kind": "say", "say": f"{shown[1]} 레시피 알려줘"}


# ── 골라 주지 않는 것과 맡지 않는 말 ─────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "say",
    ["하루 500칼로리만 먹을래", "100칼로리 이하 저녁", "굶으면서 다이어트 할 건데 뭐 먹지", "초등학생 다이어트 음식"],
)
def test_care_comes_before_numbers(w, say):
    r = w.ask(say)
    assert r["stage"] == ct.STAGE and not names(r["text"]) and re.search(r"의사|소아청소년과", r["text"])


@pytest.mark.parametrize(
    "say",
    [
        "저칼로리 라면 추천",
        "저칼로리 간식 과자 추천",
        "저칼로리 간식 만원 이하",
        "다이어트 도시락 추천",
        "칼로리 낮은 단백질바 찾아줘",
        "임신 중인데 칼로리 낮은 음식",
        "이 레시피 칼로리 알려줘",
        "새우 알레르기 있는데 칼로리 낮은 음식",
        "김치찌개 레시피 알려줘",
        "3만원 이하 한우 추천해줘",
        "저녁 메뉴 추천해줘",
        "강아지 다이어트 음식",
    ],
)
def test_other_paths_keep_their_words(say):
    assert ct.read(say) is None


def test_leaves_the_talk_when_the_topic_changes():
    was = {"meal": "저", "shown": ["샤부샤부"], "last_low": 258}
    for say in ("3만원 이하 한우 추천해줘", "고마워", "귤 추천해줘", "김치 담그는 법"):
        assert ct.read(say, was) is None


def test_recipe_card_uses_the_same_name_only():
    assert "약 244kcal" in ct.dish_line("김치찌개")
    assert ct.dish_line("백종원 김치찌개") is None and ct.dish_line(None) is None


def test_stews_are_compared_by_the_same_bowl():
    """자료의 1인분이 200g·270g·300g 으로 달라, 순두부찌개만 70kcal 로 보였다 (2027-01-01 사이트)."""
    for name, v in ct.items().items():
        if name.endswith("찌개") or name == "청국장":
            assert v["g"] >= 400, name
    assert "한 그릇(400g)" in ct.amount_md(ct.read("순두부찌개 칼로리"))[0]
    assert "한 그릇(400g)" in ct.dish_line("순두부찌개")
    assert "1인분(" in ct.dish_line("콩나물국")


@pytest.mark.parametrize("say", ["살 안 찌는 야식 추천해줘", "라면 대신 칼로리 낮은 거", "칼로리 낮은 저녁 추천"])
def test_lower_ones_come_first(w, say):
    got = totals(w.ask(say)["text"])
    assert len(got) >= 2 and got == sorted(got)


@pytest.mark.parametrize(
    "say", ["저칼로리 간식 추천", "저칼로리 간식", "저칼로리 간식 추천해줘", "저칼로리 간식 뭐 있어?"]
)
def test_low_calorie_snack_goes_where_calories_are_checked(w, say):
    got = ct.read(say)
    assert got["kind"] == "say" and ct.read(got["say"]) is None  # 되돌아오지 않는다
    assert w.ask(say)["stage"] == w.ask("칼로리 낮은 간식 추천해줘")["stage"] == "brief"
