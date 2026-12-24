"""알레르기를 말한 부분은 어디에도 남기지 않는다 · '새우랑 게는 빼줘'의 게도 뺀다 (2026-12-24 사용자 요청)."""

from __future__ import annotations

import json

import pytest

from app.services.ai import dataset
from app.services.chat import miss_signals, out_say
from app.services.cs import review
from app.services.privacy import allergy


SAY = "견과 알레르기 있는 동료 선물로 과자 세트 3만 원 이하 찾아줘"


@pytest.mark.parametrize(
    "text, left",
    [
        (SAY, "동료 선물로 과자 세트 3만 원 이하 찾아줘"),
        ("갑각류 알레르기 있어, 새우랑 게는 빼줘", "새우랑 게는 빼줘"),
        ("우리 애가 우유 알레르기인데 간식 뭐 사줄까", "우리 애가 간식 뭐 사줄까"),
        ("반에 우유랑 견과류 알레르기 있는 아이가 있어", "반에 아이가 있어"),
        ("예산 2만 원, 새우 알러지 있어", "예산 2만 원"),
        # 건강 정보를 말한 것이 아니면 그대로
        ("알레르기 표시 있는 것만 보여줘", "알레르기 표시 있는 것만 보여줘"),
        ("친구는 알레르기 없어. 선물 추천해줘", "친구는 알레르기 없어. 선물 추천해줘"),
        ("새우 알레르기는 아니야", "새우 알레르기는 아니야"),
        ("새우랑 게는 빼줘", "새우랑 게는 빼줘"),
    ],
)
def test_only_the_allergy_part_is_dropped(text, left):
    assert allergy.scrub(text) == left


def test_product_notes_in_the_state_are_left_alone():
    note = "견과 알레르기 있는 분은 드시지 마세요. 이 제품은 땅콩과 아몬드를 쓰는 시설에서 만들었어요. 원재료명을 확인해 주세요."
    got = allergy.clean({"seen": [{"cards": [{"note": note}]}], "buy_conds": {"said": [SAY]}}, SAY)
    assert got["seen"][0]["cards"][0]["note"] == note
    assert got["buy_conds"]["said"] == ["동료 선물로 과자 세트 3만 원 이하 찾아줘"]


@pytest.mark.parametrize(
    "says",
    [
        [SAY],
        ["밀키트 찾아줘", "새우 알레르기가 있어서 새우는 빼고 3만 원 이하로"],
        ["갑각류 알레르기 있어, 새우랑 게는 빼줘", "3만 원 이하 국물 밀키트 찾아줘"],
        ["우리 애가 우유 알레르기인데 만 원 이하 간식 뭐 사줄까"],
    ],
)
def test_the_saved_conversation_has_no_allergy_words(make_service, says):
    service = make_service()
    sid = None
    for say in says:
        sid = service.handle(sid, say)["session_id"]
    state = service._load(sid)[0]
    saved = json.dumps(state, ensure_ascii=False)
    assert not [w for w in ("알레르기", "알러지") if w in saved], saved
    assert state.get("check_label")  # 성분 표시 확인 안내는 계속 붙는다
    if "3만" in " ".join(says):
        assert state["buy_conds"]["budget"] == "3만원 이하"


def test_signals_and_review_samples_hide_it(tmp_path, monkeypatch):
    monkeypatch.setenv("MISS_SIGNALS", "on")
    monkeypatch.setenv("MISS_SIGNALS_DIR", str(tmp_path / "signals"))
    miss_signals.record("requery", text=SAY, sid="s", before="새우 알레르기 있어. 과자 추천해줘")
    row = json.loads(next((tmp_path / "signals").iterdir()).read_text())
    assert row["text"].startswith(allergy.HIDDEN) and "견과" not in row["text"] and "새우" not in row["before"]

    monkeypatch.setattr(review, "_dir", lambda: tmp_path / "review")
    got = review.record("s", "땅콩 알레르기가 있는데 먹어도 돼?", "health", "rule")
    assert got["text"] == f"{allergy.HIDDEN} 먹어도 돼?"


def test_the_dataset_skips_the_sentence(tmp_path):
    store = dataset.DatasetStore(tmp_path / "d.sqlite")
    task = next(iter(dataset.tasks()))
    assert store.capture(task, "과자 세트 3만 원 이하 찾아줘", {"a": 1}, "t", "s")
    assert not store.capture(task, SAY, {"a": 1}, "t", "s")


@pytest.mark.parametrize(
    "text, want",
    [
        ("새우랑 게는 빼줘. 밀키트 찾아줘", ["새우", "게"]),
        ("새우·게 들어간 건 빼줘", ["새우", "게"]),
        ("새우, 게는 빼줘", ["새우", "게"]),
        ("게는 빼줘", ["게"]),
        ("굴이랑 게 빼고 골라줘", ["굴", "게"]),
        # '것'을 뜻하는 게
        ("매운 게는 빼줘", []),
        ("비싼 게 있으면 빼줘", []),
        ("이런 게 싫으니 빼줘", []),
        # 찾는 상품은 빼지 않는다
        ("밀키트, 새우는 빼고", []),
    ],
)
def test_one_letter_foods_are_heard(text, want):
    assert out_say.words(text) == want


def test_crab_is_filtered_by_title():
    rx = out_say._rx("게")
    assert all(rx.search(x) for x in ("꽃게탕 밀키트", "간장게장", "대게 다리살", "킹크랩"))
    assert not any(rx.search(x) for x in ("부대찌개 밀키트", "게토레이", "베이글", "집게", "무게 500g"))
    c = out_say.remember("새우랑 게는 빼줘. 밀키트 찾아줘", {})
    assert c["out"] == ["새우", "게"]


# ── 알레르기를 말하며 빼 달라고 한 식품은 그 대화 동안 뺀다 (2026-12-24 사용자 결정) ──
def test_what_was_asked_out_with_an_allergy_stays_out(make_service, shopping):
    shopping.items = [
        {"title": x, "product_name": x, "price": 9900, "link": f"https://example.com/{i}"}
        for i, x in enumerate(("새우 완탕 밀키트", "꽃게탕 밀키트", "부대찌개 밀키트"))
    ]
    service = make_service()
    first = service.handle(None, "갑각류 알레르기 있어, 새우랑 게는 빼줘")
    sid = first["session_id"]
    assert "**새우·게** 표기가 있는 상품을 빼고" in json.dumps(first, ensure_ascii=False)
    assert service._load(sid)[0]["buy_conds"]["out"] == ["새우", "게"]
    shown = json.dumps(service.handle(sid, "밀키트 찾아줘"), ensure_ascii=False)
    assert "부대찌개 밀키트" in shown
    assert "새우 완탕" not in shown and "꽃게탕" not in shown

    back = json.dumps(service.handle(sid, "새우 다시 넣어 줘"), ensure_ascii=False)
    assert "**새우** 빼기는 풀었어요" in back
    assert service._load(sid)[0]["buy_conds"]["out"] == ["게"]


def test_an_allergy_alone_excludes_nothing_by_guess(make_service):
    service = make_service()
    sid = service.handle(None, "친구가 견과 알레르기 있어")["session_id"]
    assert not (service._load(sid)[0].get("buy_conds") or {}).get("out")


def test_adding_an_ingredient_never_excluded_is_not_a_condition():
    assert out_say.not_yet_out("라면에 계란 다시 넣어도 돼?", ["새우"])
    assert not out_say.not_yet_out("새우 다시 넣어 줘", ["새우"])
