"""2026-12-14 3단계 ⑦ 최종 검사를 답 내보내기 직전으로 — 계획의 금지를 어긴 문단은 빼고, 뺀 자리에 이유와 다른 방법."""

from app.services.kitchen import check
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def _md(r):
    return flat([b["data"].get("md") for b in r["blocks"] if b["type"] == "text"])


def test_failed_recook_not_repeated_by_old_route(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전 다 구웠는데 처음부터 눅눅해")["session_id"]
    svc.handle(sid, message="다시 구웠는데 겉만 딱딱해졌어")
    r = svc.handle(sid, message="해물파전 다 구웠는데 가운데가 축축해")  # 옛 경로가 '다시 구워'를 또 꺼내던 자리
    s = _md(r)
    assert "앞뒤로 다시 구워" not in s and "팬에 다시 굽기)은 빼고" in s and "단면이 위로" in s
    assert not shop.calls


def test_filter_keeps_other_blocks_and_explains():
    blocks = [
        {
            "type": "text",
            "data": {"md": "**지금 있는 전은** 팬을 다시 달궈 앞뒤로 다시 구워 보세요.\n\n포개지 마세요."},
        },
        {"type": "chips", "data": {"items": ["지금 조건 정리해 줘"]}},
    ]
    out, removed = check.filter_blocks(
        blocks, {"avoid_tries": ["recook"], "family": "pan", "stage": "done", "forbid": ["add_ingredient"]}
    )
    s = flat(out)
    assert removed == ["실패한 조치 되풀이: 팬에 다시 굽기"] and "포개지 마세요" in s and "다시 달궈" not in s
    assert "양념장" not in s and out[-1]["type"] == "chips"


def test_filter_passes_clean_answer():
    blocks = [
        {
            "type": "text",
            "data": {
                "md": "**팬에 다시 굽기**를 해 보셨는데 겉만 딱딱해졌군요. 그러면 같은 방법을 또 권하지는 않을게요."
            },
        }
    ]
    out, removed = check.filter_blocks(blocks, {"avoid_tries": ["recook"], "family": "pan"})
    assert out == blocks and removed == []
