"""넓은 부탁(broad_ask.py)과 밀키트 견주기(kit_compare.py) — 판매량을 말하지 않고, 상품명에 적힌 것만 쓴다."""

from __future__ import annotations

import pytest

from app.services.chat import broad_ask, guess, kit_compare


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("전통 식품이나 한식 쪽으로 추천해줘", "traditional"),
        ("유행 말고 전통적인 거로 바꾸자", "traditional"),
        ("유행 타는 거 말고 계속 잘 팔리는 거로", "steady"),
        ("반짝 인기 말고 꾸준히 찾는 반찬 추천해 줘", "steady"),
        ("유과랑 약과 차이가 뭐야?", "diff"),
        ("한과나 전통 간식 쪽으로", None),  # 콕 집은 식품은 그 이름으로 찾는다
        ("전통시장 가는 길 알려줘", None),
        ("계란 추천해줘", None),
        ("오늘 뭐 먹지?", None),
    ],
)
def test_read(text, kind):
    assert broad_ask.read(text) == kind


def test_steady_never_claims_sales():
    md, chips, names = broad_ask.steady("꾸준히 잘 팔리는 거")
    assert "받지 않아서 말씀드릴 수 없어요" in md and "일상에서 쓰기 좋은 후보" in md
    assert "잘 팔려요" not in md and "인기" not in md.split("\n\n", 1)[1]
    assert names and chips[0].endswith("찾아줘")


def test_broad_ask_leaves_the_guess_game():
    assert guess.away("전통 식품이나 한식 쪽으로 추천해줘")


@pytest.mark.parametrize(
    ("text", "got"),
    [
        ("그중 세 가지 활용법이 있는 걸로 좁혀줘", "uses"),
        ("검색이 많은 거랑 많이 팔리는 건 다른 거지?", "same"),
        ("오래 인기라고 하지 마", "no_claim"),
        ("짜지 않은 걸로", None),  # 일상 후보 뒤에서는 받지 않는다
        ("두부 찾아줘", None),
    ],
)
def test_follow_steady(text, got):
    assert broad_ask.follow(text, "steady") == got


def test_follow_traditional():
    assert broad_ask.follow("짜지 않은 걸로", "traditional") == "soft"
    assert broad_ask.follow("반찬 위주로", "traditional") == "group"


KITS = [
    {"title": "소고기 버섯전골 밀키트 4인분", "price": 32900},
    {"title": "밀푀유나베 밀키트 2인분 15분 완성", "price": 17900, "shipping_fee": 3000},
    {"title": "전골 육수 소스 500g", "price": 5000},
]


def test_kit_read():
    assert kit_compare.read("조리 시간 20분 안쪽, 2인분", "밀키트") == {"people": 2, "minutes": 20, "kind": "fit"}
    assert kit_compare.read("2인분 두 팩과 4인분 한 팩 둘 다 봐줘", "전골 키트") == {"people": 4, "kind": "packs"}
    assert kit_compare.read("2인분으로", "사과") is None
    assert kit_compare.read("2인분 밀키트 다른 거 찾아줘", "밀키트") is None


def test_kit_fit_uses_title_only():
    md = kit_compare.answer({"kind": "fit", "people": 3, "minutes": 20}, KITS, {}, None)
    assert "4인분 표기 ✓" in md and "(인분 부족)" in md and "조리 15분 표기 ✓" in md
    assert "인분 표기 없음 → 확인 필요" in md


def test_kit_packs_total_and_unknown_ship():
    md = kit_compare.answer({"kind": "packs"}, KITS, {"budget": "4만원 이하", "with_ship": True}, 4)
    assert "4인분 × **1팩** = 상품가 32,900원 (배송비 미확인) · 예산 안인지 확정 못 함" in md
    assert "2인분 × **2팩** = 상품가 35,800원 + 배송비 3,000원 = **38,800원** · 예산 안" in md
    assert "몇 팩이 필요한지 확인 필요" in md


# ── 2026-12-23 사용자 의견: 앞의 이야기를 이어받고, 할 수 있는 답부터, 적게 보여 주고 좁히기를 묻는다 ──
def _md(r):
    return "\n".join(b["data"]["md"] for b in r["blocks"] if b.get("type") == "text")


def _chips(r):
    return [c for b in r["blocks"] if b.get("type") == "chips" for c in b["data"]["items"]]


@pytest.fixture
def talk(sqlite_db):
    from tests.dialog_eval.world import World

    w = World(sqlite_db)

    def ask(text):
        r = w.s.handle(w.sid, message=text)
        w.sid = r["session_id"]
        return r

    return ask


def test_steady_stays_inside_traditional(talk):
    talk("전통 식품 쪽으로 보여줘")
    r = talk("꾸준히 잘 팔리는 거 추천해줘")
    md = _md(r)
    assert md.startswith("보시던 **전통 식품** 안에서") and "**된장**" in md and "**계란**" not in md
    assert md.index("**약과**") < md.index("말씀드릴 수 없어요")
    assert "평소 장보기용으로 보여줘" in _chips(r)
    assert "**계란**" in _md(talk("평소 장보기용으로 보여줘"))


def test_steady_keeps_the_chosen_group(talk):
    talk("전통 식품 쪽으로 보여줘")
    assert "**젓갈**" in _md(talk("반찬만 보여줘"))
    md = _md(talk("꾸준히 잘 나가는 걸로 추천해줘"))
    assert "**장아찌**" in md and "**약과**" not in md


def test_steady_leaves_traditional_when_the_use_is_named(talk):
    talk("전통 식품 쪽으로 보여줘")
    assert "**오트밀**" in _md(talk("아침에 먹기 좋은 꾸준한 식품 추천해줘"))


def test_every_shown_name_has_a_button_and_lists_are_short():
    for text, most in (("전통 식품 쪽으로 보여줘", 9), ("꾸준히 잘 팔리는 거 추천해줘", 6)):
        md, chips, names = (broad_ask.traditional if "전통" in text else broad_ask.steady)(text)
        assert len(names) <= most and [f"{n} 찾아줘" for n in names] == chips[: len(names)]
        assert md.rstrip().endswith("고르셔도 돼요.") and "?**" in md
        assert not md.split("\n")[0].endswith("없어요.")


@pytest.mark.parametrize("chip", ["간식만 보여줘", "반찬만 보여줘"])
def test_traditional_chips_are_answered(talk, chip):
    talk("전통 식품 쪽으로 보여줘")
    assert talk(chip)["stage"] == "broad_follow"


@pytest.mark.parametrize("chip", ["아침에 먹을 거야", "저녁 반찬으로 쓸 거야", "다른 종류 보여줘"])
def test_steady_chips_are_answered(talk, chip):
    talk("꾸준히 잘 팔리는 거 추천해줘")
    assert talk(chip)["stage"] in ("broad_follow", "broad_other")
