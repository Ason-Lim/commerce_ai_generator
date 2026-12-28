"""좁혀 생각하기 (시험판, 2026-12-21 사용자 승인) — 넓혀 온 대화를 한 번 정리하고, 고른 쪽으로 조건을 지켜 다시 찾는다.

고객이 질문을 넓혀 가다가(여러 가지를 찾아봄) 마무리할 때, 앞에서 이야기한 것으로 돌아가 상품을 더 깊이 찾도록 돕는다.
- 정리 칩: 서로 다른 검색이 3번째, 5번째 … 나왔을 때 상품 목록 아래에 '지금까지 이야기 정리해서 좁혀 보기'를 보탠다.
- 정리: 지금까지 찾아본 것 · 정해 둔 조건(cond_state) · 뺀 것을 한 번에 보여 주고, 어느 쪽으로 좁힐지 묻는다.
- 좁혀 찾기: 고른 검색어를 정해 둔 조건 그대로 다시 찾는다 (조건 읽기는 쇼핑 처리기가 이미 한다). 후보가 적으면 적다고 말한다.
규칙으로만 읽는다 (AI 호출 없음). 켜고 끄기: CHAT_NARROW=on|off (기본 off).
순위 점수는 만들지 않는다. 확인하지 못한 조건을 지킨 척하지 않는다 — 기존 원칙(brief.py)과 같다.
"""

from __future__ import annotations

import os
import re

LABEL = "지금까지 이야기 정리해서 좁혀 보기"
PICK_SUFFIX = " 좁혀서 찾기"
OFFER_FROM = 3  # 서로 다른 검색이 이만큼 쌓인 뒤부터 칩을 보인다
OFFER_EVERY = 2  # 그 뒤로는 새 검색이 이만큼 늘 때마다 (3 · 5 · 7 …)
LIST_MAX = 6  # 정리에 적을 검색 수
PICK_MAX = 4  # 고르기 칩 수
FEW = 3  # 후보가 이보다 적으면 적다고 말한다

# 칩 글 그대로, 또는 '좁혀' 라고 직접 말한 경우만 — 다른 처리기가 쓰는 '정리해 줘'는 건드리지 않는다
_ASK = re.compile(
    r"좁혀\s*(?:서\s*)?(?:생각|보|볼|봐|줘|주세요|찾)|지금까지\s*(?:이야기|얘기|본|찾은|찾아본)\S*\s*(?:좁혀|정리해서\s*좁)"
)
_ASK_TAIL = re.compile(
    r"\s*(추천\s*(해\s*(줘|주세요|주실래요|줄래)|좀|부탁(해요|드려요)?)?|검색\s*(해\s*(줘|주세요))?|"
    r"알려\s*줘|찾아\s*줘|보여\s*줘)\s*[.!?~]*$"
)


def enabled(env=None) -> bool:
    raw = (os.environ if env is None else env).get("CHAT_NARROW", "off")
    return str(raw).strip().lower() in ("1", "on", "true", "yes")


def label_of(query: str) -> str:
    """'소고기 등심 추천해 줘' → '소고기 등심' (서비스의 _label 과 같은 규칙)."""
    out = _ASK_TAIL.sub("", query or "").strip()
    return out or (query or "").strip()


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", s or "").lower()


def labels(state: dict) -> list[str]:
    """지금까지 찾아본 검색 이름 — 서로 다른 것만, 오래된 순서."""
    out: list[str] = []
    seen_flat: set[str] = set()
    for s in (state or {}).get("seen") or []:
        lab = label_of((s or {}).get("query") or "")
        if lab and _flat(lab) not in seen_flat:
            seen_flat.add(_flat(lab))
            out.append(lab)
    return out


def _last_stage(state: dict) -> str:
    return str((((state or {}).get("turns") or [{}])[-1] or {}).get("stage") or "")


def should_offer(state: dict, response: dict) -> bool:
    """이번 답 아래에 '좁혀 보기' 칩을 보탤까 — 상품 목록이 나온 답에서, 검색이 새로 늘어난 3·5·7번째에만."""
    if not any(b.get("type") == "product_list" for b in (response or {}).get("blocks") or []):
        return False
    stage = str((response or {}).get("stage") or "")
    if stage.startswith("narrow") or _last_stage(state).startswith("narrow"):
        return False
    n = len(labels(state))
    return n >= OFFER_FROM and (n - OFFER_FROM) % OFFER_EVERY == 0


_NEW_FOR = re.compile(r"선물|가족|식구|처음|받는\s*분|예산|추천")
_WORD_JOSA = re.compile(r"(?:으로|로|을|를|은|는|이|가)$")


def new_ask(t: str, state: dict) -> bool:
    """아직 찾아보지 않은 식품을 처음 부탁하는 말인가 — '한우를 선물하려고 해. 받는 분과 예산을 확인해서 좁혀 줘'."""
    from app.services.chat.search_gate import known_food

    if not _NEW_FOR.search(t):
        return False
    said = " ".join(labels(state)).replace(" ", "")
    words = [x for w in re.split(r"[\s,.!?~]+", t) for x in (w, _WORD_JOSA.sub("", w)) if len(x) >= 2]
    foods = [w for w in words if known_food(w) and not _NEW_FOR.search(w)]
    return bool(foods) and not any(w in said for w in foods)


def detect(text: str, state: dict) -> dict | None:
    """{'kind': 'recap'} · {'kind': 'pick', 'label': 검색 이름} · None."""
    t = " ".join((text or "").split())
    if not t:
        return None
    if t.endswith(PICK_SUFFIX):  # 고르기 칩이 먼저 — '… 좁혀서 찾기'는 정리 요청처럼 보이기도 해서
        want = t[: -len(PICK_SUFFIX)].strip()
        for lab in labels(state):
            if _flat(lab) == _flat(want):
                return {"kind": "pick", "label": lab}
    if t == LABEL or (len(t) <= 40 and _ASK.search(t) and not new_ask(t, state)):
        return {"kind": "recap"}
    return None


def recap(state: dict) -> tuple[str, list[str]]:
    """정리 글과 고르기 칩."""
    from app.services.chat import cond_state

    labs = labels(state)
    if len(labs) < 2:
        return (
            "아직 비교해서 좁힐 만큼 찾아보지 않았어요. 먼저 궁금한 것을 한두 가지 더 찾아보신 뒤에 정리해 드릴게요.",
            [],
        )
    shown = labs[-LIST_MAX:]
    lines = [f"지금까지 **{len(labs)}가지**를 찾아보셨어요."] + [f"- {x}" for x in shown]
    if len(labs) > len(shown):
        lines.insert(1, f"(앞의 {len(labs) - len(shown)}가지는 줄이고 최근 것만 적었어요)")
    conds = cond_state.lines(state, with_food=False)
    if conds:
        lines += ["", "**정해 두신 조건**"] + [f"- {c}" for c in conds]
    if outs := cond_state.excludes(state):
        lines.append("- 빼기: " + "·".join(outs))
    lines += ["", "어느 쪽으로 좁혀 볼까요? 고르시면 위 조건을 그대로 두고 다시 찾아 드려요."]
    picks = [f"{x}{PICK_SUFFIX}" for x in reversed(shown)][:PICK_MAX]  # 최근 것부터
    return "\n".join(lines), picks


def pick_note(state: dict, label: str) -> str:
    from app.services.chat import cond_state

    conds = cond_state.lines(state, with_food=False)
    outs = cond_state.excludes(state)
    kept = list(conds) + ([f"빼기: {'·'.join(outs)}"] if outs else [])
    head = f"**{label}** 쪽으로 좁혀서 다시 찾았어요."
    return head + (
        f" 지킨 조건: {' · '.join(kept)}."
        if kept
        else " 정해 두신 조건은 아직 없어요 — 예산이나 양을 말씀해 주시면 더 좁혀요."
    )


def count_items(blocks: list[dict]) -> int:
    return sum(len((b.get("data") or {}).get("items") or []) for b in blocks or [] if b.get("type") == "product_list")


def few_note(n: int) -> str | None:
    """후보가 적을 때 사실대로 — 많은 척하지 않고, 조건을 마음대로 풀지 않는다 (푸는 것은 손님만)."""
    if n >= FEW:
        return None
    if n == 0:
        return "이 조건에 맞는 상품을 찾지 못했어요. 조건을 마음대로 풀지는 않았어요 — 풀어도 될 조건을 말씀해 주세요."
    return f"이 조건에 맞는 상품이 **{n}개**뿐이에요. 후보가 적어 비교보다는 확인용으로 봐 주세요."
