"""종류 목록을 누르는 카드로 — 이름과 버튼이 맞을 때만, 안전 안내는 작게 하지 않는다."""

from __future__ import annotations

from app.services.chat import blocks as B
from app.services.chat import broad_ask, pick_cards, wide_say


def test_every_row_becomes_a_card_even_without_its_own_chip():
    md, chips, names = broad_ask.traditional("전통 식품 쪽으로 보여줘")
    got = pick_cards.read(md, chips, "broad_traditional")
    assert [r["name"] for r in got["items"]] == names
    assert [r["say"] for r in got["items"]] == [f"{n} 찾아줘" for n in names]
    assert {r["group"] for r in got["items"]} == {"간식", "음료", "반찬", "장"}
    assert "- **" not in got["head"] + got["tail"] and not got["head"].endswith("**간식**")
    assert "원재료·영양정보" in got["note"]


def test_gift_rows_send_the_search_words_of_their_chip():
    md, chips, _ = wide_say.gift({}, first=True)
    got = pick_cards.read(md, chips, "wide_gift")
    assert got["items"][0]["name"] == "전통 간식 세트" and got["items"][0]["say"] == "한과 선물세트 찾아줘"
    assert "예산은 얼마쯤" in got["tail"]


def test_mismatch_or_text_between_rows_is_left_alone():
    rows = "- **과일 잼** — 달아요\n- **땅콩버터** — 고소해요"
    assert pick_cards.read(rows, ["딸기잼 찾아줘", "땅콩버터 찾아줘"], "kinds_compare") is None
    assert pick_cards.read("- **약과** — 가\n그리고\n- **유과** — 나", ["약과 찾아줘"]) is None
    assert pick_cards.read("- **약과** — 가\n- **유과** — 나", ["간식으로"]) is None


def test_safety_words_stay_in_body():
    md, chips, _ = broad_ask.traditional("전통 간식인데 딱딱한 건 빼줘")
    got = pick_cards.read(md, chips)
    assert "작게 잘라" in got["tail"] and "작게 잘라" not in got["note"]


def test_attach_keeps_text_and_chips():
    md, chips, _ = broad_ask.steady("꾸준히 잘 팔리는 거 추천해줘")
    src = [B.text(md), B.chips(chips)]
    out = pick_cards.attach(src, "broad_steady")
    assert out[0]["data"]["md"] == md and out[1] == src[1] and "picks" not in src[0]["data"]
    assert any(r["name"] == "김" for r in out[0]["data"]["picks"]["items"])
