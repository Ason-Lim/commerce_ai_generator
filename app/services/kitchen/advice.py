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
    "dilute": "물·육수로 묽히기",
    "split": "덜어서 따로 조절하기",
    "season": "간 조금 더하기",
    "reduce": "뚜껑 열고 졸이기",
    "slice_thin": "결 반대로 얇게 썰기",
    "spread": "넓게 펴서 수분 날리기",
    "unsalted_add": "간하지 않은 재료 더하기",
    "aroma": "향 재료 더하기",
    "sauce_simmer": "양념에 잠깐 데우기",
}
RESULT = {
    "thin": "너무 묽어졌",
    "salty_now": "오히려 짜졌",
    "tough_now": "더 질겨졌",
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
    ("water_more", "thin"): "물로 짠맛을 줄이면 국물 맛과 농도도 함께 옅어져요.",
    ("dilute", "thin"): "물로 짠맛을 줄이면 국물 맛과 농도도 함께 옅어져요.",
    ("salt_more", "salty_now"): "간은 끓이는 동안 더 진해져서, 조금씩 넣어도 넘치기 쉬워요.",
    ("recook", "tough_now"): "이미 익은 고기는 더 익힐수록 수분이 빠져 단단해져요.",
}
# 요리 계열·증상별 '지금 해 볼 수 있는 방법' — 첫째는 첫 안내에서 권한 조치 ('그 방법도 해 봤는데'를 풀 때 쓴다)
# (조치 이름, 문장, 재료를 더하는가). 일반 조리 지식 범위 — 숫자·효능을 지어내지 않는다.
FAMILY_OPTIONS: dict[tuple[str, str], list[tuple[str, str, bool]]] = {
    ("soup", "salty"): [
        ("dilute", "물이나 간하지 않은 육수를 **조금씩** 넣고 맛을 보세요.", False),
        ("split", "냄비의 일부를 **덜어 내** 따로 조절하면 전체 농도를 덜 해쳐요.", False),
        ("unsalted_add", "두부·무·채소처럼 **간하지 않은 재료**를 더해 전체 양을 늘려 간을 맞춰 보세요.", True),
    ],
    ("soup", "thin"): [
        (
            "reduce",
            "뚜껑을 열고 **조금 졸여** 농도를 올려 보세요. 졸이면 간도 다시 진해지니 맛을 보며 멈추세요.",
            False,
        ),
        ("unsalted_add", "건더기(두부·채소)를 조금 더하면 국물이 덜 묽게 느껴져요.", True),
    ],
    ("soup", "bland"): [
        ("season", "국물을 조금 덜어 **간을 아주 조금** 더해 맛을 비교한 뒤 전체에 조금씩 더해 주세요.", False),
        ("reduce", "뚜껑을 열고 조금 더 끓여 **맛을 모아** 보세요.", False),
        ("aroma", "다진 마늘·대파 같은 **향 재료**를 조금 더해 보세요.", True),
    ],
    ("soup", "flat"): [
        ("reduce", "소금은 더 넣지 말고 뚜껑을 열고 조금 더 끓여 **맛을 모아** 보세요.", False),
        ("aroma", "다진 마늘·대파 같은 **향 재료**를 조금 더해 보세요.", True),
    ],
    ("stirfry", "soggy"): [
        ("split", "팬에 너무 많이 담았다면 **나눠서** 볶아 수분이 빠질 자리를 만들어 주세요.", False),
        ("spread", "팬에 **넓게 펴고** 잠깐씩 두었다가 뒤집어 물기를 날려 주세요.", False),
    ],
    ("stirfry", "burning"): [
        ("heat_down", "**불부터 낮추고**, 타지 않은 윗부분은 다른 팬으로 옮겨 조금씩 볶아 주세요.", False),
    ],
    ("meat", "tough"): [
        ("slice_thin", "이미 익힌 고기는 **결을 가로질러 얇게** 썰어 드세요.", False),
        ("sauce_simmer", "양념이나 국물에 **잠깐만 데워** 곁들이면 덜 질기게 먹을 수 있어요.", True),
    ],
}
_LIMIT = {
    "soup": "이미 간이 밴 국물은 한 번에 처음처럼 되돌리기는 어려워요. 조금씩 고치며 맛을 보는 게 안전해요.",
    "meat": "이미 질겨진 고기를 다시 부드럽게 되돌리기는 어려워요. 다음에 익힐 때 요령은 따로 알려 드릴게요.",
}


# 손님이 해 본 조치 ↔ 같은 뜻의 권하는 조치 ('물을 더 넣어 봤다' = '물·육수로 묽히기'를 해 봤다)
EQUIV = {"water_more": "dilute", "salt_more": "season", "boil_more": "reduce", "heat_up": "heat_up"}
# 결과가 곧 지금 증상 ('묽어졌다' → 묽음 · '탔다' → 바닥이 탐)
RESULT_SYMPTOM = {"thin": "thin", "salty_now": "salty", "tough_now": "tough", "burnt": "burning"}


def avoid_set(actions: list[str]) -> set[str]:
    """해 봤는데 안 된 조치 → 다시 권하지 않을 조치 이름 (같은 뜻 포함)."""
    return set(actions) | {EQUIV[a] for a in actions if a in EQUIV}


def first_key(family: str | None, symptom: str | None) -> str | None:
    """첫 안내에서 권한 조치 이름 — '그 방법'이 가리키는 것."""
    opts = FAMILY_OPTIONS.get((family or "", symptom or ""))
    return opts[0][0] if opts else None


def family_after_try(
    tried: dict, *, family: str, symptom: str | None, avoid: set[str], no_add: bool
) -> tuple[str, list[str]]:
    """국·볶음·고기 — after_try 와 같은 순서(받기 → 다시 권하지 않는 이유 → 다른 방법 → 한계)."""
    act, res = tried["action"], tried.get("result") or "no_change"
    name = ACTION.get(act, "그 방법")
    if res == "better":
        return f"{name}{_eul(name)} 해 보니 나아졌군요. 다행이에요 — 그대로 드시면 돼요.", []
    head = (
        f"앞서 말씀드린 방법(**{name}**)을 해 보셨는데 {RESULT.get(res, '잘 되지 않았')}군요."
        if tried.get("advised")
        else f"**{name}**{_eul(name)} 해 보셨는데 {RESULT.get(res, '잘 되지 않았')}군요."
    )
    head += " 그러면 같은 방법을 또 권하지는 않을게요."
    why = WHY.get((act, res), "")
    sym = RESULT_SYMPTOM.get(res, symptom or "")
    pool = FAMILY_OPTIONS.get((family, sym)) or FAMILY_OPTIONS.get((family, symptom or "")) or []
    picked = [(k, line) for k, line, adds in pool if k not in avoid and not (no_add and adds)][:2]
    lines = [head + (f" {why}" if why else "")]
    if picked:
        lines.append("지금 해 볼 수 있는 다른 방법이에요.\n" + "\n".join(f"- {line}" for _, line in picked))
    else:
        lines.append("말씀하신 조건 안에서 더 권할 만한 방법은 마땅치 않아요.")
    if family in _LIMIT:
        lines.append(_LIMIT[family])
    return "\n\n".join(lines), [k for k, _ in picked]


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
