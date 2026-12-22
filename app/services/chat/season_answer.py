"""제철 질문의 결론 먼저 (2026-12-22 UI/UX 의견 반영).

'랍스터 제철이 언제야? 지금 사도 맛있어?'(12월)에 '보통 5월부터 8월'이라고만 답해, 지금이 어떤 때인지는 손님이 셈해야 했다.
→ 이미 답에 싣는 제철 한 줄(food_tips·verified_facts)에서 달을 읽어, 오늘 달이 그 안인지만 견준다.
  새 사실은 만들지 않는다 — '1년 내내 살 수 있다'·'많이 찾는다' 같은 말은 확인한 자료가 없어 쓰지 않는다.
  달을 분명히 읽지 못하면(계절 이름만 · 연중 · 저장·금어기 이야기 섞임) 결론을 내지 않고 예전 답 그대로 둔다.
"""

from __future__ import annotations

import re

_UNCLEAR = re.compile(r"연중|(?:일|1)\s*년\s*내내|사계절|사철|금어기|산란|저장|피하|제외|빼고|아니|않|외에는|말고")
_M = r"(1[0-2]|[1-9])"
_RANGE = re.compile(
    rf"(?<!\d){_M}\s*월?\s*(?:초|중순|말)?\s*(?:~|∼|〜|-|–|부터|에서)\s*(?:이듬해|다음\s*해|내년)?\s*{_M}\s*월"
)
_LIST = re.compile(rf"(?<!\d)((?:{_M}\s*월?\s*(?:·|,|/|와|과)\s*)*{_M}\s*월)")


def months(line: str) -> list[int]:
    """제철 한 줄 → 달 번호(1~12, 오름차순). 분명하지 않으면 빈 목록."""
    t = line or ""
    if _UNCLEAR.search(t):
        return []
    got: set[int] = set()

    def span(m: re.Match) -> str:
        a, b = int(m.group(1)), int(m.group(2))
        got.update((a - 1 + k) % 12 + 1 for k in range((b - a) % 12 + 1))
        return " "

    rest = _RANGE.sub(span, t)
    for m in _LIST.finditer(rest):
        got.update(int(x) for x in re.findall(r"\d+", m.group(1)))
    return sorted(got) if 0 < len(got) < 12 else []


def label(ms: list[int]) -> str:
    """[5,6,7,8] → '5~8월' · [1,2,11,12] → '11~2월' · [4,9] → '4월·9월'."""
    have, runs = set(ms), []
    for a in (m for m in ms if (m - 2) % 12 + 1 not in have):
        b = a
        while b % 12 + 1 in have:
            b = b % 12 + 1
        runs.append((a, b))
    return "·".join(f"{a}월" if a == b else f"{a}~{b}월" for a, b in runs)


def conclusion(line: str, now: int) -> dict | None:
    """{"md", "months", "now", "in_season"} — 답의 첫 줄과 달력 칸. 달을 못 읽으면 None."""
    ms = months(line)
    if not ms:
        return None
    if now in ms:
        md = f"**지금({now}월)은 보통 제철로 꼽는 때예요.**"
    else:
        md = f"**지금({now}월)은 보통 말하는 제철({label(ms)})이 아니에요.**"
    return {"md": md, "months": ms, "now": now, "in_season": now in ms}


def arrange(blocks: list) -> list:
    """상품이 있는 답의 순서 — 조건을 바꾸는 칸(예산 안내·칩)을 첫 상품 목록 바로 위로, 제철 결론에 상품 유무를 잇는다.
    (카드를 다 내린 뒤에야 '로켓배송만'이 나와, 바꾸려는 손님은 이미 끝까지 내려간 뒤였다.) 상품 순서는 건드리지 않는다."""
    first = next((i for i, b in enumerate(blocks) if b.get("type") == "product_list"), None)
    if first is None:
        return blocks
    out = list(blocks)
    for i, b in enumerate(out[:first]):
        d = b.get("data") or {}
        if b.get("type") == "season" and not d.get("in_season") and not d.get("sold"):
            out[i] = dict(b, data=dict(d, sold=True, md=f"{d['md']} 지금 찾은 상품은 아래에 있어요."))
    late = [b for b in out[first:] if (b.get("data") or {}).get("refine")]
    if not late:
        return out
    return out[:first] + late + [b for b in out[first:] if not (b.get("data") or {}).get("refine")]
