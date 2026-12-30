"""여러 요리의 장보기 체크리스트와 말로 고치기 (2026-12-30 사용자가 준 제미나이 버터 대화 참고)."""

from __future__ import annotations

import json

import pytest

from app.services.chat import shop_list as sl
from tests.services.chat.carbonara_world import service

COURSE = "4인 기준 집들이 4코스(버터 보드·카르파치오·루콜라 샐러드·버섯 라구 파스타·디저트) 장보기 체크리스트를 품목별로 정리해 줘."


def talk(db, *says, **kw):
    s, shop = service(db, **kw)
    sid, out = None, []
    for say in says:
        r = s.handle(sid, message=say)
        sid = r["session_id"]
        out.append(r)
    return out, shop


def card(r) -> dict:
    return next(b["data"] for b in r["blocks"] if b["type"] == "shop_list")


def rows(r) -> dict[str, dict]:
    return {i["name"]: dict(i, section=s["name"]) for s in card(r)["sections"] for i in s["items"]}


def md(r) -> str:
    return "\n".join(str(b["data"].get("md") or "") for b in r["blocks"])


def test_course_becomes_one_list_grouped_by_shelf_with_shared_items_summed(sqlite_db):
    out, shop = talk(sqlite_db, COURSE)
    got = rows(out[0])
    assert card(out[0])["title"] == "4인 집들이 장보기 체크리스트"
    assert got["버터"]["amount"] == "250g" and got["버터"]["use"] == ["버터 보드", "버섯 라구 파스타"]  # 200 + 50
    assert got["횟감용 연어"]["section"] == "고기·해산물" and got["횟감용 연어"]["fresh"]
    assert got["토마토 페이스트"]["section"] == "소스·병조림·견과" and got["소금"]["section"] == sl.PANTRY
    assert "어림한 값" in md(out[0]) and shop.calls == []


def test_the_three_edits_of_the_gemini_talk_keep_everything_else(sqlite_db):
    out, shop = talk(
        sqlite_db,
        COURSE,
        "기존 4인 집들이 4코스 장보기 체크리스트에서 바닐라 아이스크림을 레몬 셔벗과 민트 잎으로 교체해서 업데이트해 줘.",
        "기존 4인 집들이 4코스 장보기 체크리스트에 페퍼민트/레몬버베나 허브티와 디카페인 커피 항목을 추가해 줘.",
        "6명으로 바꿔줘",
    )
    first, swapped, added, six = map(rows, out)
    assert set(swapped) == set(first) - {"바닐라 아이스크림"} | {"레몬 셔벗", "민트 잎"}
    assert (
        swapped["레몬 셔벗"]["amount"] == "1통" and swapped["민트 잎"]["amount"] == ""
    )  # 같은 자리의 것만 양을 이어받는다
    assert swapped["민트 잎"]["section"] == "채소·과일·허브" and swapped["민트 잎"]["fresh_in"]
    tea = "페퍼민트/레몬버베나 허브티"
    assert set(added) - set(swapped) == {tea, "디카페인 커피"} and added[tea]["section"] == "차·음료"
    assert added[tea]["find"] == "페퍼민트 허브티" and not added[tea]["fresh"]
    assert six["파스타 면"]["amount"] == "600g" and six["배"]["amount"] == "1개"
    assert shop.calls == []


def test_home_party_menu_flows_into_the_list_with_the_picked_main(sqlite_db):
    out, _ = talk(
        sqlite_db, "홈파티 메뉴 짜줘. 새우는 빼고 6명", "소고기 스테이크 레시피 알려줘", "장보기 체크리스트 만들어줘"
    )
    assert "장보기 체크리스트 만들어줘" in out[0]["blocks"][-1]["data"]["items"]
    got = card(out[2])
    assert got["people"] == 6 and "카프레제" in got["dishes"] and "새우" not in rows(out[2])
    assert rows(out[2])["케이크"]["amount"] == "1개"  # 케이크는 인원대로 늘리지 않는다


def test_menu_without_a_picked_main_says_which_one_and_can_change_it(sqlite_db):
    out, _ = talk(sqlite_db, "크리스마스 홈파티 메뉴 짜줘", "장보기 체크리스트 만들어줘", "메인을 밀푀유나베로 바꿔줘")
    assert "메인은 **까르보나라**로" in md(out[1])
    assert card(out[2])["dishes"][0] == "밀푀유나베" and "스파게티 면" not in rows(out[2])


def test_have_drop_and_unknown_names(sqlite_db):
    out, _ = talk(
        sqlite_db,
        COURSE,
        "버터랑 우유는 집에 있어",
        "래디시 빼줘",
        "고수 빼줘",
        "장보기 목록 다시 보여줘",
        "우유 2개 추가해줘",
        "8명이야",
    )
    assert rows(out[1])["버터"]["have"] and "**우유**는 목록에 없는" in md(out[1])
    assert "래디시" not in rows(out[2])
    assert "찾지 못했어요" in md(out[3]) and not any(b["type"] == "shop_list" for b in out[3]["blocks"])
    assert rows(out[4])["버터"]["have"] and "래디시" not in rows(out[4])
    assert rows(out[6])["우유"]["amount"] == "2개"  # 손님이 말한 양은 인원을 바꿔도 그대로


def test_list_survives_looking_at_a_product(sqlite_db):
    out, shop = talk(
        sqlite_db,
        "까르보나라랑 카프레제 장볼 목록 뽑아줘",
        "베이컨 찾아줘",
        "베이컨 빼고 햄 넣어줘",
        "양파 찾아줘",
        "양파 빼줘",
    )
    assert shop.calls and "햄" in rows(out[2]) and "베이컨" not in rows(out[2])
    assert out[4]["stage"] != sl.STAGE  # 상품을 보다가 하는 '빼줘'는 상품 조건이다


def test_refused_food_stays_out_unless_the_customer_adds_it(sqlite_db):
    out, _ = talk(
        sqlite_db,
        "홈파티 메뉴 짜줘. 치즈는 빼고 4명",
        "까르보나라, 그린 샐러드 장보기 체크리스트 만들어줘",
        "모차렐라 치즈 추가해줘",
    )
    assert "페코리노 로마노" not in rows(out[1]) and "말씀대로 페코리노 로마노를 목록에서 뺐어요" in md(out[1])
    assert "모차렐라 치즈" in rows(out[2])


def test_unknown_dish_is_said_and_ai_fills_only_what_was_asked(sqlite_db):
    out, _ = talk(sqlite_db, "김치찌개랑 우주떡볶음 장볼 목록 뽑아줘")
    assert "**우주떡볶음**에 들어가는 재료는 확인하지 못해" in md(out[0])
    seen = []

    def reader(text):
        seen.append(json.loads(text))
        return {"dishes": [
            {"dish": "팟타이", "known": True, "items": [{"name": "쌀국수", "amount": "400g"}, {"name": "숙주", "amount": "한가득"},
                                                    {"name": "와인", "amount": "1병"}, {"name": "http://x", "amount": "1개"}]},
            {"dish": "묻지 않은 요리", "known": True, "items": [{"name": "양파", "amount": "1개"}, {"name": "마늘", "amount": "1알"}]},
        ]}  # fmt: skip

    out, _ = talk(sqlite_db, "김치찌개랑 팟타이 장보기 목록 만들어줘. 4명", list_reader=reader)
    got = rows(out[0])
    assert seen == [{"요리": ["팟타이"], "인원": 4}]  # 손님 문장은 보내지 않는다
    assert (
        got["쌀국수"]["amount"] == "400g"
        and got["숙주"]["amount"] == ""
        and "와인" not in got
        and "묻지 않은 요리" not in card(out[0])["dishes"]
    )


def test_without_a_menu_it_asks_and_takes_the_answer(sqlite_db):
    out, _ = talk(sqlite_db, "장보기 체크리스트 만들어줘", "불고기, 잡채요")
    assert out[0]["stage"] == sl.ASK_STAGE and card(out[1])["dishes"] == ["불고기", "잡채"]


@pytest.mark.parametrize(
    "say", ["장보기 귀찮아 반찬 추천해줘", "김치찌개 레시피랑 장보기", "체크리스트 상품 찾아줘", "장보기 목록 보여줘", "새우 장보기 어디가 좋아?",
            "5만 원으로 2주 버틸 장보기 리스트 짜줘", "일주일 식단이랑 장보기 목록 짜줘", "당뇨에 좋은 장보기 목록 만들어줘"]
)  # fmt: skip
def test_other_asks_are_not_taken(sqlite_db, say):
    out, _ = talk(sqlite_db, say)
    assert out[0]["stage"] not in (sl.STAGE, sl.ASK_STAGE)


@pytest.mark.parametrize(
    "say", ["버터 어떻게 보관해?", "루콜라 상품 추천해줘", "라구 파스타 레시피 알려줘", "고마워", "연어는 왜 횟감용이야?", "비 오는 날 간식 있어?"]
)  # fmt: skip
def test_questions_beside_the_list_are_not_edits(say):
    box = sl.put_dish({"people": 4, "dishes": [], "items": []}, "감바스", sl.from_table("감바스")[1], 4)
    assert sl.edit(say, box, True) is None


def test_every_table_item_has_a_shelf_and_a_readable_amount():
    data = sl.table()
    for dish, row in data["dishes"].items():
        for name, amount in row["items"].items():
            assert sl.section(name) != sl.OTHER, (dish, name)
            assert sl.total([{"dish": dish, "amount": str(amount), "base": 4}], 4), (dish, name)


@pytest.mark.parametrize(
    "say, dishes",
    [("팟타이랑 라자냐", ["팟타이", "라자냐"]), ("떡볶이랑 김밥이랑 어묵탕", ["떡볶이", "김밥", "어묵탕"]), ("계란말이랑 된장국", ["계란말이", "된장국"]),
     ("오징어구이랑 라면", ["오징어구이", "라면"]), ("애플파이랑 커피", ["애플파이", "커피"])],
)  # fmt: skip
def test_a_name_ending_in_i_keeps_it(say, dishes):
    """실제 사이트에서 '팟타이랑'을 '팟타'로 읽고 모르는 요리라고 답했다."""
    assert sl.start(f"{say} 4인분 장보기 체크리스트 만들어줘")["dishes"] == dishes


def test_item_names_ending_like_a_particle_are_read_whole():
    box = {
        "people": 4,
        "dishes": [],
        "items": [{"name": n, "parts": []} for n in ("오이", "포도", "아보카도", "마늘", "냉이")],
    }

    def gone(say):
        return sl.edit(say, box, True)["gone"]

    assert (
        gone("오이 있어") == ["오이"]
        and gone("오이가 있어") == ["오이"]
        and gone("마늘이 있어") == ["마늘"]
        and gone("냉이 샀어") == ["냉이"]
    )
    assert gone("포도 있어") == ["포도"] and gone("포도도 있어") == ["포도"] and gone("마늘도 있어") == ["마늘"]
    assert gone("오이랑 아보카도 빼줘") == ["오이", "아보카도"] and gone("오이 집에 있어") == ["오이"]


def test_ai_garlic_cloves_and_chinese_sauces():
    out = sl.from_ai(lambda _t: {"dishes": [{"dish": "마라샹궈", "known": True, "items": [
        {"name": "마늘", "amount": "6쪽"}, {"name": "대파", "amount": "2줄기"}]}]}, ["마라샹궈"], 2)  # fmt: skip
    assert [i["amount"] for i in out["마라샹궈"]] == ["6쪽", "2줄기"]
    assert {sl.section(n) for n in ("두반장", "고추기름", "춘장", "마라 소스", "액젓")} == {"소스·병조림·견과"}
    assert (
        sl.section("떡볶이떡") == "빵·면·곡물"
        and sl.section("건고추") == "채소·과일·허브"
        and sl.section("고추") == "채소·과일·허브"
    )


def test_cabbage_is_sold_in_halves_and_quarters():
    """실제 사이트에서 마라샹궈 2인분에 양배추 1통이 나왔다 — 1/4통을 1통으로 올렸다."""

    def say(name, amount, people=4):
        return sl.total([{"dish": "x", "amount": amount, "base": 4}], people, name)

    assert say("양배추", "1/4통") == "1/4통" and say("알배추", "1/2통") == "1/2통" and say("무", "1/3개") == "1/2개"
    assert say("배추", "1/2통", 6) == "3/4통" and say("배추", "1/2통", 8) == "1통" and say("배추", "1/2통", 10) == "2통"
    assert say("바닐라 아이스크림", "1/2통") == "1통" and say("레몬", "1/2개") == "1개"
    box = sl.put_dish({"people": 4, "dishes": [], "items": []}, "밀푀유나베", sl.from_table("밀푀유나베")[1], 4)
    assert any(i["name"] == "배추" and i["amount"] == "1/2통" for s in sl.view(box)[0]["sections"] for i in s["items"])


def test_rice_cake_is_told_by_weight():
    """실제 사이트에서 만들어 둔 레시피를 쓴 떡볶이 4인분에 떡이 '80개'로 나왔다."""
    items = [
        {"name": "떡볶이 떡", "amount": "40개"},
        {"name": "가래떡", "amount": "2개"},
        {"name": "어묵", "amount": "4장"},
    ]
    box = sl.put_dish({"people": 4, "dishes": [], "items": []}, "떡볶이", items, 2)
    got = {i["name"]: i["amount"] for s in sl.view(box)[0]["sections"] for i in s["items"]}
    assert got == {"떡볶이 떡": "800g", "가래떡": "4개", "어묵": "8장"}


@pytest.mark.parametrize(
    "name, shelf",
    [("배춧잎", "채소·과일·허브"), ("쌈무", "소스·병조림·견과"), ("무순", "채소·과일·허브"), ("콩나물", "채소·과일·허브"), ("콩", "빵·면·곡물"),
     ("참치회", "고기·해산물"), ("참치", "소스·병조림·견과"), ("고추기름", "소스·병조림·견과"), ("참기름", "집에 있는지 먼저 볼 것"),
     ("바닐라 아이스크림", "냉동·디저트"), ("소고기 스테이크", "고기·해산물"), ("스테이크 소스", "소스·병조림·견과"), ("송이버섯", "채소·과일·허브")],
)  # fmt: skip
def test_shelves_seen_missing(name, shelf):
    assert sl.section(name) == shelf


def test_mixed_units_become_one():
    """실제 사이트에서 5일 식단의 대파가 '120g + 3대'로 나왔다."""

    def say(name, *amounts):
        return sl.total([{"dish": "x", "amount": a, "base": 4} for a in amounts], 4, name)

    assert (
        say("대파", "120g", "3대") == "5대"
        and say("두부", "150g", "1모") == "2모"
        and say("마늘", "4알", "1큰술") == "7알"
    )
    assert say("양배추", "500g", "1/4통") == "1/2통" and say("고추장", "50g", "2큰술") == "80g"
    assert say("대파", "120g") == "120g" and say("새우", "200g", "5마리") == "200g + 5마리"  # 한 마리의 무게는 모른다
    items = [{"name": "진간장", "amount": "3큰술"}, {"name": "간장", "amount": "1큰술"}]
    box = sl.put_dish({"people": 4, "dishes": [], "items": []}, "잡채", items, 4)
    assert [i["name"] for i in box["items"]] == ["간장"] and sl.section("김가루") == "소스·병조림·견과"


def test_kimchi_rice_and_roots_keep_their_amount():
    """실제 사이트에서 김치찜 6인분의 묵은지, 삼계탕의 인삼 양이 비어 있었다."""
    items = [("묵은지", "1포기"), ("밥", "4공기"), ("인삼", "4뿌리"), ("김밥용 김", "4줄"), ("마늘", "12톨")]
    out = sl.from_ai(lambda _t: {"dishes": [{"dish": "김치찜", "known": True, "items": [
        {"name": n, "amount": a} for n, a in items]}]}, ["김치찜"], 4)["김치찜"]  # fmt: skip
    assert [(i["name"], i["amount"]) for i in out] == items
    box = sl.put_dish({"people": 6, "dishes": [], "items": []}, "김치찜", out, 4)
    got = {i["name"]: i["amount"] for s in sl.view(box)[0]["sections"] for i in s["items"]}
    assert got["묵은지"] == "2포기" and got["밥"] == "6공기" and got["인삼"] == "6뿌리" and got["마늘"] == "18알"
    assert sl.total([{"dish": "x", "amount": "1/4포기", "base": 4}], 4, "묵은지") == "1/4포기"
    assert [sl.section(n) for n in ("묵은지", "영계", "찹쌀")] == ["소스·병조림·견과", "고기·해산물", "빵·면·곡물"]


def test_totals_add_units_and_round_up():
    def add(*amounts, people=4, base=4):
        return sl.total([{"dish": "x", "amount": a, "base": base} for a in amounts], people)

    assert add("1kg", "300g") == "1.3kg" and add("1/2개", "1/2개") == "1개" and add("1/2개") == "1개"
    assert add("8큰술", "300ml") == "420ml" and add("1작은술") == "1작은술" and add("약간", "2큰술") == "2큰술"
    assert add("250g", people=6) == "380g" and add("취향껏") == "약간"
