"""④ 지식 선택 — 계획(실패한 조치·조건·단계)에 맞는 조리 안내 문장 재료 (2026-12-14 2단계).

지금은 '해 본 조치와 결과' 뒤의 안내만. 같은 방법을 다시 권하지 않고, 손님 조건(재료 추가 없음 등)을 어기지 않는
다른 방법과 한계를 고른다. 일반 조리 지식 범위 — 새 숫자·효능을 지어내지 않는다.
"""

from __future__ import annotations

ACTION = {
    "recook": "팬에 다시 굽기",
    "heat_up": "불 세게 하기",
    "heat_down": "불 줄이기",
    "lid": "뚜껑 덮기",
    "oil_more": "기름 더 두르기",
    "microwave": "전자레인지에 데우기",
    "air_fryer": "에어프라이어에 데우기",
    "cook_more": "더 익히기",
    "water_more": "물 더 넣기",
    "salt_more": "간 더 하기",
    "boil_more": "더 끓이기",
    "rack": "잘라서 펼쳐 두기",
    "sauce": "양념장 곁들이기",
    "press": "눌러 얇게 펴기",
    "heat_mid": "중불로 익히기",
}
RESULT = {
    "hard_outside": "겉만 딱딱해졌",
    "worse": "오히려 더 나빠졌",
    "burnt": "타 버렸",
    "no_change": "달라지지 않았",
    "better": "나아졌",
}
WHY = {
    ("recook", "hard_outside"): "겉은 이미 수분이 빠졌는데 속 물기는 그대로라, 더 구울수록 겉만 단단해지기 쉬워요.",
    ("recook", "no_change"): "가운데 물기가 많으면 겉에서 열을 더 줘도 속까지 잘 빠지지 않아요.",
    ("heat_up", "burnt"): "센 불은 겉부터 먼저 타서 속 물기를 날리기 전에 색이 짙어져요.",
}
# 다 구운 전에 지금 할 수 있는 다른 방법 — (조치 이름, 문장, 재료를 더하는가)
_DONE_OPTIONS = [
    (
        "rack",
        "한입 크기로 잘라 **단면이 위로 오게** 철망이나 키친타월 위에 잠시 두세요. 속 김이 빠져 덜 축축해져요.",
        False,
    ),
    ("air_fryer", "에어프라이어나 오븐이 있다면 **낮은 온도에서 짧게** 데워 보세요. 팬보다 겉이 덜 단단해져요.", False),
    ("sauce", "겉이 단단해진 부분은 양념장을 곁들이면 한결 부드럽게 먹을 수 있어요.", True),
]
_COOKING_OPTIONS = [
    ("press", "뒤집개로 살짝 눌러 **얇게 펴고** 한 번 더 뒤집어 가운데 김을 빼 주세요.", False),
    ("heat_mid", "불은 **중불**로 두고, 뚜껑 없이 익혀 수분이 날아가게 해 주세요.", False),
]
_LIMIT_DONE = (
    "이미 다 구운 전은 속까지 처음처럼 바삭하게 되돌리기는 어려워요. 다음에 부칠 때 요령은 따로 알려 드릴게요."
)


def _eul(word: str) -> str:
    c = word[-1]
    return "을" if "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 else "를"


def after_try(tried: dict, *, stage: str | None, avoid: set[str], no_add: bool) -> tuple[str, list[str]]:
    """(안내 문장, 이번에 권한 조치 이름들) — 권한 조치는 다음 말 '그 방법도 해 봤는데'를 풀 때 쓴다."""
    act, res = tried["action"], tried.get("result") or "no_change"
    name = ACTION.get(act, "그 방법")
    if res == "better":
        return (
            f"{name}{_eul(name)} 해 보니 나아졌군요. 다행이에요 — 그 상태로 드시면 돼요. "
            "포개 두면 다시 눅눅해지니 펼쳐 두세요."
        ), []
    head = (
        f"앞서 말씀드린 방법(**{name}**)을 해 보셨는데 {RESULT.get(res, '잘 되지 않았')}군요."
        if tried.get("advised")
        else f"**{name}**{_eul(name)} 해 보셨는데 {RESULT.get(res, '잘 되지 않았')}군요."
    )
    head += " 그러면 같은 방법을 또 권하지는 않을게요."
    why = WHY.get((act, res), "")
    pool = _DONE_OPTIONS if stage in (None, "done") else _COOKING_OPTIONS
    picked = [(key, line) for key, line, adds in pool if key not in avoid and not (no_add and adds)][:2]
    opts = [line for _, line in picked]
    lines = [head + (f" {why}" if why else "")]
    if opts:
        lines.append("지금 해 볼 수 있는 다른 방법이에요.\n" + "\n".join(f"- {o}" for o in opts))
    else:
        lines.append("말씀하신 조건 안에서 더 권할 만한 방법은 마땅치 않아요.")
    if stage in (None, "done"):
        lines.append(_LIMIT_DONE)
    return "\n\n".join(lines), [k for k, _ in picked]
