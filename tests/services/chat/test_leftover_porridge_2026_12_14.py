"""2026-12-14 사용자 자료(동지 팥죽 보관 글 3건) · GPT 검토 — 남은 팥죽·새알심 상담.
보관 글을 통째로 내지 않고 지금 상태(앞으로 보관 · 굳은 것 보완 · 가운데만 단단 · 다음 반죽 · 실온 방치)에 맞는 카드 하나.
GPT '핵심 회귀 테스트' 8개 + 대화 A·B·C. 검색 0회 · 최종 검사(leftover.violations) 통과를 함께 본다."""

import pytest

from app.services.kitchen import leftover
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def _talk(svc, msgs):
    sid, out = None, []
    for m in msgs:
        r = svc.handle(sid, message=m)
        sid = r["session_id"]
        out.append((r, flat([b["data"].get("md") for b in r["blocks"] if b["type"] == "text"])))
    return sid, out


def test_flow_a_store(recipe_svc):
    svc, shop = recipe_svc
    sid, out = _talk(svc, ["팥죽이 남았는데 새알심 안 딱딱해지게 보관하고 싶어", "이미 섞였어. 내일 먹을 거야."])
    (r1, s1), (r2, s2) = out
    assert (
        r1["stage"] == "cooking_tip" and "섞여 있나요" in s1 and "얕은 용기" not in s1
    )  # 묻기 전에 보관 글을 쏟지 않음
    assert "건져 내려고 오래 손대기보다" in s2 and "반드시" not in s2 and "내일 드실 거면 냉장" in s2  # 분리 강요 없음
    assert not shop.calls


def test_flow_b_recover(recipe_svc):
    svc, shop = recipe_svc
    sid, out = _talk(
        svc,
        [
            "어제 만든 팥죽을 냉장했는데 새알심도 딱딱하고 죽도 뻑뻑해",
            "응, 바로 소분해서 냉장했어",
            "물은 넣었는데 새알심 가운데만 딱딱해",
            "전자레인지로 데우고 있어",
        ],
    )
    (r1, s1), (r2, s2), (r3, s3), (r4, s4) = out
    assert "죽과 새알심이 함께 굳었군요" in s1 and "바로 냉장하셨나요" in s1
    assert "물을 조금씩" in s2 and "가운데까지" in s2 and "완전히 돌아오지 않을 수" in s2 and "냉장하셨나요" not in s2
    assert "물만 계속 더하기보다" in s3 and "전자레인지" in s3 and "물을 조금씩" not in s3  # 물 추가를 되풀이하지 않음
    assert "덮개" in s4 and "저어" in s4 and "냄비에서 데우고 계신가요" not in s4
    assert not shop.calls


def test_flow_c_dough(recipe_svc):
    svc, shop = recipe_svc
    sid, out = _talk(
        svc,
        [
            "다음에는 새알심이 덜 딱딱해지게 반죽하고 싶어. 익반죽 비율 알려줘.",
            "마트에서 산 마른 찹쌀가루야.",
            "정확한 제품은 모르고 가루는 200g이야.",
        ],
    )
    (_, s1), (_, s2), (_, s3) = out
    assert "마른(건식) 찹쌀가루인가요" in s1
    assert "포장에 적힌" in s2 and "숫자 하나로 맞추지 않을게요" in s2
    assert "200g은 확인했어요" in s3 and "보장하기는 어려워요" in s3
    for s in (s2, s3):
        assert not leftover.violations(s, {"card": "dough"}, {})  # 비율 숫자를 지어내지 않음
    assert not shop.calls


@pytest.mark.parametrize(
    "msgs,want,not_want",
    [
        (["팥죽이 남았는데 보관하고 싶어", "이미 섞여 있어", "내일 먹을 거야"], "건져 내려고", "반드시"),
        (["어제 팥죽 바로 냉장했어. 지금 먹을래"], "물을 조금씩", "냉장하셨나요"),
        (
            ["팥죽 새알심이 딱딱해", "응, 바로 소분해서 냉장했어", "물 넣었는데 여전히 가운데가 딱딱해"],
            "물만 계속",
            "물을 조금씩 섞",
        ),
        (["팥죽 새알심이 딱딱해. 기름은 쓰기 싫어"], "기름은 쓰지 않을게요", "기름을 바르"),
        (["어제 팥죽 냉장했는데 딱딱해", "냉장 아니고 냉동이야"], "냉동**이었군요", "냉장하셨나요"),
        (["새알심 익반죽 비율 알려줘", "습식 가루야"], "훨씬 적게", "포장에 적힌 익반죽 물 양"),
        (["팥죽 남은 거 밤새 실온에 뒀어. 새알심이 딱딱한데 어떻게 먹어?"], "권하지 않아요", "물을 조금씩"),
        (
            [
                "어제 팥죽 냉장했는데 새알심이 딱딱해",
                "응, 바로 소분해서 냉장했어",
                "지금 것은 해결됐고 다음 반죽 알려줘",
            ],
            "다음 반죽**으로 넘어갈게요",
            "물을 조금씩",
        ),
    ],
    ids=[
        "섞임→내일",
        "바로냉장→지금",
        "물추가→가운데",
        "기름싫어",
        "냉장→냉동정정",
        "습식가루",
        "밤새실온",
        "다음반죽전환",
    ],
)
def test_gpt_regressions(recipe_svc, msgs, want, not_want):
    svc, shop = recipe_svc
    _, out = _talk(svc, msgs)
    r, s = out[-1]
    assert r["stage"] == "cooking_tip" and want in s and not_want not in s, s
    assert not shop.calls


def test_product_request_still_shops(recipe_svc):
    svc, shop = recipe_svc
    r = svc.handle(None, message="팥죽 추천해 줘")
    assert r["stage"] != "cooking_tip" and shop.calls


def test_violation_checker():
    n = {"cond": ["no_oil"], "mixed": "mixed", "storage": "room_long", "symptoms": ["center_hard"], "tried": ["water"]}
    bad = leftover.violations(
        "새알심에 기름을 바르고 반드시 분리하세요. 다시 끓여 드세요. 물 종이컵 반 컵을 넣으면 "
        "처음처럼 돌아와요. 물을 조금씩 섞어 주세요.",
        n,
        {},
    )
    assert len(bad) == 6
