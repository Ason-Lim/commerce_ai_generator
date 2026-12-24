"""2026-12-07 사용자 PDF·GPT 검토 — '위에 추천한 상품 고기 등급은? 추가로 1++ 9 등급 살치살 스테이크도'.

예전: '추천한 상품'의 '한 상'을 한 상 차림으로, '추가로'를 재료 '추가'로 읽어 '추가국·추가전' 레시피를 만들었다.
지금: 앞서 보여 준 상품의 등급 표기(저장소 고기 지식) + 등급·근내지방도·부위·예산을 지킨 추가 검색 + 조건별 나눔.
"""

from __future__ import annotations

import pytest

from app.services.chat import meat_grade as M
from app.services.chat.service import ChatService, shopping_terms
from app.services.recipe_chat import menu_plan
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp

ASK = "위에 추천한 상품 고기 등급은 어떻게 되나요? 추가로 1++ 9 등급 살치살 스테이크 고기도 추천해 주세요."
FIRST = [
    ("1등급 한우 보섭스테이크200g 소스 2종 증정, 1개, 200g", 13500),
    ("미트엔조이 시즈닝 부채살 스테이크", 13780),
    ("호주산 살치살 스테이크 (냉장)", 24600),
    ("최현석 한돈한우 직화 스테이크", 28870),
    ("미국산 초이스 부채살 스테이크 (냉장)", 36890),
    ("1++ 프리미엄 메가 스테이크 소고기", 45800),
]
MORE = [
    ("한우 1++(9) 살치살 구이용 300g", 89000),
    ("한우 1++ 살치살 200g", 42000),
    ("한우 1++ (7~9) 살치살 150g", 38000),
    ("호주산 와규 살치살 스테이크", 29000),
    ("1+ 한우 살치살", 33000),
]


def test_not_a_menu_request():
    assert menu_plan.parse(ASK) is None
    assert menu_plan.MENU_RE.search("저녁 한 상 차려 줘") and menu_plan.MENU_RE.search("생새우로 한상 메뉴")
    assert not menu_plan.MENU_RE.search("추천한 상품")


@pytest.mark.parametrize(
    "title,expect",
    [
        (FIRST[0][0], "**1등급** 표기"),
        (FIRST[1][0], "등급 표기 없음"),
        (FIRST[2][0], "부위 살치살"),
        (FIRST[3][0], "돼지고기와 소고기를 섞은"),
        (FIRST[4][0], "미국 USDA 등급 — 국내 등급과 같은 기준이 아니에요"),
        (FIRST[5][0], "근내지방도(7·8·9) 표기 없음"),
        ("한돈 1+등급 삼겹살 500g", "돼지 도체등급"),
        ("호주산 램 숄더랙", "연령 분류 램"),
        ("국내산 흑염소 고기 1kg", "흑염소 표기"),
    ],
)
def test_grade_line_reads_title_only(title, expect):
    assert expect in M.grade_line(1, title)


def test_free_sauce_is_not_processed():
    assert "양념·조리" not in M.grade_line(1, FIRST[0][0])


@pytest.mark.parametrize(
    "title,status",
    [
        ("한우 1++(9) 살치살 구이용 300g", "ok"),
        ("한우 1++ 넘버9 살치살", "ok"),
        ("한우 1++ 살치살 200g", "unknown"),
        ("한우 1++ (7~9) 살치살 150g", "range"),
        ("1+ 한우 살치살", "no"),
        ("한우 1++ No.8 살치살", "no"),
        ("한우 1++(9) 채끝", "no"),
        ("한우 1++ 900g 살치살", "unknown"),
    ],
)
def test_condition_check(title, status):
    assert M.check(title, {"grade": "1++", "marbling": "9", "cut": "살치살"}) == status


@pytest.mark.parametrize(
    "text,kind",
    [
        (ASK, "previous+more"),
        ("위 상품 등급만 알려줘.", "previous"),
        ("1++면 전부 9번이야?", "explain"),
        ("9번이 확인된 상품만 보여줘", "filter"),
        ("추가로 1++ 9 살치살도 보여줘.", "more"),
        ("한우 1++ 살치살 추천", None),
        ("스테이크 추천해 줘", None),
    ],
)
def test_parse(text, kind):
    got = M.parse(text, True)
    if kind is None:
        assert got is None
        return
    assert got is not None
    assert bool(got.get("previous")) is ("previous" in kind)
    assert bool(got.get("more")) is ("more" in kind)
    assert bool(got.get("filter")) is (kind == "filter")


def test_grade_word_joins_search_word():
    assert shopping_terms("1++ 살치살 스테이크 5만원 이하 추천해 줘")[0] == "1++ 살치살 스테이크"


def _svc(sqlite_db):
    first = [_cp(t, p, i + 1) for i, (t, p) in enumerate(FIRST)]
    more = [_cp(t, p, i + 20) for i, (t, p) in enumerate(MORE)]
    shop = ByQuery({"크리스마스": first, "1++ 살치살 스테이크": more, "살치살": more})
    return ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str)), shop


def _md(res):
    return "\n".join((b.get("data") or {}).get("md", "") for b in res["blocks"] if isinstance(b.get("data"), dict))


def test_chat_answers_grades_then_searches_with_conditions(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="크리스마스 스테이크, 5만 원 안에서 추천해 줘")["session_id"]
    res = svc.handle(sid, message=ASK)
    text = _md(res)
    assert not res["stage"].startswith("recipe") and "추가국" not in text and "추가전" not in text
    assert "앞서 보여 드린 상품의 등급 표기" in text and "**1++** 표기 · 근내지방도(7·8·9) 표기 없음" in text
    assert "판매자 표기" in text and "근내지방도 7·8·9" in text
    assert "예산(**5만원 이하**)을 그대로" in text
    assert shop.calls[1] == "1++ 살치살 스테이크"
    assert "조건 확인: ⑤" in text and "접어 둔 목록에 있어요" in text  # 2026-12-24: 예산 밖이라 맨 뒤 칸
    assert "장어" not in text


def test_followups(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="크리스마스 스테이크, 5만 원 안에서 추천해 줘")["session_id"]
    svc.handle(sid, message=ASK)
    res = svc.handle(sid, message="9번이 확인된 상품만 보여줘")
    assert res["stage"] == "meat_grade" and "1++(9) 살치살" in _md(res)
    res = svc.handle(sid, message="아까 예산 그대로, 살치살로 바꿔줘.")
    assert shop.calls[-1].startswith("살치살") and "예산 5만원 이하" in _md(res)


# ── 돼지고기 등급 (registry_data/pork/grades.yaml — 사용자 제공 한국축산물처리협회·미트밸리 자료) ──
PORK = [("한돈 1+등급 삼겹살 구이용 500g", 18900), ("한돈 목살 600g", 15900), ("한돈 등외 앞다리살 1kg", 9900)]
PORK_MORE = [("한돈 1+등급 삼겹살 1kg", 32000), ("한돈 1등급 삼겹살 500g", 14000), ("한돈 삼겹살 500g", 13000)]


def test_pork_registry_matches_sources():
    d = M._pork()["data"]
    assert d["KR_PORK_1P"]["first_grading_scalded"] == {"carcass_weight_kg": [83, 93], "backfat_mm": [17, 25]}
    assert d["KR_PORK_1"]["first_grading_scalded"] == {"carcass_weight_kg": [80, 98], "backfat_mm": [15, 28]}
    assert [v["canonical_grade"] for v in d.values()] == ["1+", "1", "2", "등외"]
    assert "낮은 등급" in M._pork()["final_rule"]


@pytest.mark.parametrize(
    "title,expect",
    [
        ("한돈 1+등급 삼겹살 500g", "최상위"),
        ("한돈 등외 앞다리살", "**등외**"),
        ("한돈 1++ 목살", "1++ 등급이 없어요"),
        ("국내산 돼지 목살 600g", "부위 목살"),
    ],
)
def test_pork_grade_line(title, expect):
    assert expect in M.grade_line(1, title)


def test_pork_note_and_conditions():
    note = M.pork_note()
    assert "1+·1·2·등외" in note and "83~93kg·17~25mm" in note and "이력번호" in note
    want = M.request_conditions("한돈 1+ 삼겹살 추천해 줘")
    assert want["query"] == "한돈 1+ 삼겹살"
    assert [M.check(t, want) for t, _ in PORK_MORE] == ["ok", "no", "unknown"]


def test_chat_pork_grades(sqlite_db):
    first = [_cp(t, p, i + 1) for i, (t, p) in enumerate(PORK)]
    more = [_cp(t, p, i + 20) for i, (t, p) in enumerate(PORK_MORE)]
    shop = ByQuery({"구이용 삼겹살": first, "한돈 1+ 삼겹살": more})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    sid = svc.handle(None, message="구이용 삼겹살 3만 원 안에서 추천해 줘")["session_id"]
    res = svc.handle(sid, message="위에 추천한 고기 등급은 어떻게 돼요? 추가로 한돈 1+ 삼겹살도 추천해 주세요.")
    text = _md(res)
    assert not res["stage"].startswith("recipe")
    assert "**1+** 표기" in text and "83~93kg·17~25mm" in text and "이력번호" in text
    assert shop.calls[-1] == "한돈 1+ 삼겹살"
