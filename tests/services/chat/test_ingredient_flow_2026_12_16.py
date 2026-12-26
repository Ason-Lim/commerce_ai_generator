"""2026-12-16 사용자 승인: 재료 줄 — 있어요/없어요 → 충분해요/양 입력 → 상품 보기. 양은 어림('종이컵 반'·'한 줌')으로도 받는다."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.recipe_chat import approx
from tests.services.chat.test_kitchen_gate_2026_12_11 import _open_recipe, recipe_svc  # noqa: F401
from tests.services.chat.test_readd_ingredient_2026_12_16 import SID, _svc

NEED = {"문어": "300g", "무": "300g", "국간장": "1큰술", "다진 마늘": "1큰술", "굵은소금": "약간"}
ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def svc(sqlite_db):
    s = _svc(sqlite_db)
    st, rev, p = s._load(SID)
    s._try_commit(SID, dict(st, dish_ctx=dict(st["dish_ctx"], need=NEED)), rev, p)
    return s


def _row(card, name):
    return next(r for r in card["rows"] if r["name"] == name)


def _press(s, sid, card, name, label, value=""):
    """화면과 같은 방식으로 버튼을 누른다 (기록만)."""
    a = next(a for a in _row(card, name)["actions"] if a["label"] == label)
    for say in filter(None, [a.get("before"), a["send"].replace("{양}", value)]):
        res = s.handle(sid, message=say, record_only=True)
    return res["ingredient_card"]


def _main(card, name):
    return [a["label"] for a in _row(card, name)["actions"] if not a.get("more")]


def test_flow_of_one_row(svc):
    card = svc.handle(SID, message="대파는 빼 줘", record_only=True)["ingredient_card"]
    assert _main(card, "무") == ["있어요", "없어요"] and _row(card, "무")["need"] == "300g"
    card = _press(svc, SID, card, "무", "있어요")
    assert _main(card, "무") == ["충분해요", "양 입력"] and _row(card, "무")["label"] == "있음 · 양 미확인"
    card = _press(svc, SID, card, "무", "양 입력", "100g")
    assert _main(card, "무") == ["상품 보기"] and _row(card, "무")["label"].startswith("200g 부족")
    card = _press(svc, SID, card, "무", "충분해요")
    assert _row(card, "무")["state"] == "enough"
    card = _press(svc, SID, card, "무", "양 입력", "100g")  # 충분하다고 한 뒤 양을 적으면 나중에 한 말이 기준
    assert _row(card, "무")["label"].startswith("200g 부족")
    card = _press(svc, SID, card, "문어", "없어요")
    assert _row(card, "문어")["state"] == "none" and _main(card, "문어") == ["상품 보기"]
    card = _press(svc, SID, _press(svc, SID, card, "굵은소금", "있어요"), "굵은소금", "충분해요")
    assert _row(card, "굵은소금")["state"] == "enough"


def test_vague_need_does_not_push_amount(svc):
    card = svc.handle(SID, message="굵은소금은 집에 있어", record_only=True)["ingredient_card"]
    assert _main(card, "굵은소금") == ["충분해요"]


@pytest.mark.parametrize(
    "name,say,want",
    [
        ("국간장", "밥숟가락 하나", "충분 · 밥숟가락 하나쯤 있음"),
        ("국간장", "작은 한큰술", "약 반 큰술 부족 · 작은 한큰술쯤 있음"),
        ("국간장", "종이컵 반", "충분 · 종이컵 반쯤 있음"),
        ("무", "주먹 하나 크기", "약 200g 부족 · 주먹 하나쯤 있음"),
        ("무", "필요한 양의 절반쯤", "약 150g 부족 · 필요한 양의 절반쯤 있음"),
        ("문어", "손바닥 셋 크기", "필요량과 비슷 · 손바닥 셋쯤 있음"),
        ("다진 마늘", "3쪽", "충분 · 3쪽쯤 있음"),
    ],
)
def test_rough_amounts(svc, name, say, want):
    card = svc.handle(SID, message="대파는 빼 줘", record_only=True)["ingredient_card"]
    card = _press(svc, SID, _press(svc, SID, card, name, "있어요"), name, "양 입력", say)
    assert _row(card, name)["label"] == want
    if "비슷" in want:
        assert _main(card, name) == ["충분해요", "상품 보기"]  # 손님이 정한다


def test_exact_amount_after_rough_wins(svc):
    svc.handle(SID, message="무는 주먹 하나 크기 있어", record_only=True)
    card = svc.handle(SID, message="무는 400g 있어", record_only=True)["ingredient_card"]
    assert _row(card, "무")["label"] == "충분 · 400g 있음"


def test_unread_amount_records_nothing(svc):
    r = svc.handle(SID, message="무는 요만큼 있어", record_only=True)
    assert r["stage"] == "dish_unread" and _row(r["ingredient_card"], "무")["state"] == "open"


def test_a_little_is_kept_as_said(svc):
    """2026-12-26 사용자 '고쳐 주세요': '조금'도 말한 대로 적는다 — 견줄 수 없으니 부족·충분은 말하지 않는다."""
    r = svc.handle(SID, message="무는 조금 있어", record_only=True)
    row = _row(r["ingredient_card"], "무")
    assert row["state"] == "have" and row["label"] == "있음 · 조금"


def test_shortage_uses_rough_amount(svc):
    svc.handle(SID, message="무는 주먹 하나 크기 있어")
    md = svc.handle(SID, message="부족한 재료만 보여줘")["blocks"][0]["data"]["md"]
    assert "무 약 200g 더" in md and "주먹 하나쯤" in md


def test_with_recipe_open_row_changes_and_nothing_is_searched(recipe_svc):  # noqa: F811
    """레시피가 열려 있으면 기록이 레시피 쪽에 남아 카드가 바뀌지 않던 것 · [없어요]에 상품을 찾지 않는다."""
    s, shop = recipe_svc
    sid, _ = _open_recipe(s)
    n = len(shop.calls)
    card = s.handle(sid, message="새우는 빼 줘", record_only=True)["ingredient_card"]
    card = _press(s, sid, card, "부침가루", "있어요")
    assert _main(card, "부침가루") == ["충분해요", "양 입력"] and _row(card, "부침가루")["need"] == "150g"
    card = _press(s, sid, card, "부침가루", "양 입력", "100g")
    assert _row(card, "부침가루")["label"] == "50g 부족 · 100g 있음"
    card = _press(s, sid, card, "식용유", "있어요")
    card = _press(s, sid, card, "식용유", "양 입력", "종이컵 반")
    assert _row(card, "식용유")["label"] == "충분 · 종이컵 반쯤 있음"
    card = _press(s, sid, card, "오징어", "없어요")
    assert _row(card, "오징어")["state"] == "none" and len(shop.calls) == n


def test_powder_weight_is_not_guessed():
    """가루는 담는 방식에 따라 무게가 달라 컵 → g 으로 바꾸지 않는다."""
    assert approx.compare(approx.read("종이컵 하나", "부침가루"), "부침가루", "150g") == ("unknown", None)
    assert approx.options("부침가루", "150g") == [approx.HALF]


def test_every_option_is_readable_and_comparable():
    for name, need in {
        **NEED,
        "대파": "1대",
        "시금치": "200g",
        "식용유": "4큰술",
        "고추장": "50g",
        "달걀": "2개",
    }.items():
        for o in approx.options(name, need):
            assert (a := approx.read(o, name)), (name, o)
            if any(ch.isdigit() for ch in need):
                assert approx.compare(a, name, need)[0] != "unknown", (name, o)


def test_data_has_source_for_each_measure():
    rows = approx._rows()
    assert rows and all(r["source"] and r["lo"] <= r["hi"] for r in rows)
    assert "!data/approx_measures.csv" in (ROOT / ".gitignore").read_text(encoding="utf-8")


@pytest.mark.parametrize("say,name", [("굵은소금은 충분해", "굵은소금"), ("굵은 소금은 충분해", "굵은 소금"),
                                      ("묵은지는 이번에 만들 만큼 충분해", "묵은지"), ("무는 충분해", "무")])
def test_enough_reads_whole_name(say, name):
    from app.services.chat import dish_ctx

    assert dish_ctx._ENOUGH.match(say)["items"].strip() == name
