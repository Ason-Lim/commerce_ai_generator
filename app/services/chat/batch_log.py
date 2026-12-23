"""여러 장 부치는 전의 장마다 상태 — '첫 번째는 꺼냈고 두 번째는 팬에 있어' (2026-12-23).

전에는 장을 가르지 않아 둘째 장이 팬에 있는데 '다음 장도 부치시나요?'라고 물었고, 장별 정리를 알아듣지 못했다.
state['batch'] = {'1': {'소리','곳','속'}, …}. '잘못 말했어' 뒤의 말은 앞의 것을 바꾼다 (섞지 않는다). AI 호출 없음.
"""

from __future__ import annotations

import re

_N = {"첫": "1", "두": "2", "둘": "2", "세": "3", "셋": "3", "네": "4"}
_PIECE = re.compile(r"(?P<n>첫|두|둘|세|셋|네)\s*(?:번째|째)?\s*(?:장|판|파전|전|거|것|번째)?(?=[은는도이가를을\s])")
_FACTS = (
    ("소리", "넣을 때 바로 소리가 났음", re.compile(r"(?:바로|금방)\s*소리|지글|치익")),
    ("소리", "넣고 한동안 조용했음", re.compile(r"조용|소리\S{0,2}\s*(?:안\s*났|없)")),
    ("곳", "꺼냈음", re.compile(r"꺼냈|꺼내\s*(?:놨|놓|뒀|두)|접시에")),
    ("곳", "팬에 있음", re.compile(r"팬에\s*(?:있|올)|굽는\s*중|부치는\s*중")),
    ("속", "가운데가 축축함", re.compile(r"(?:가운데|속|안쪽)\S*\s*(?:이\s*|가\s*)?(?:축축|질척|덜\s*익)")),
)
_FRY = re.compile(r"파전|부침개|(?<![가-힣])전(?:을|이|은)?\s*(?:굽|부치)|빈대떡|지짐")
_ASK = re.compile(r"상태|따로|정리|나눠")


def note(text: str | None, now: dict | None) -> dict | None:
    """이번 말로 고친 장별 기록. 적을 것이 없으면 None."""
    t = " ".join((text or "").split())
    if not now and not (_FRY.search(t) and _PIECE.search(t)):
        return None
    out, last = {k: dict(v) for k, v in (now or {}).items()}, None
    for cl in re.split(r"[,.!?]|(?<=[가-힣])(?:는데|고|지만)\s+", t):
        m = _PIECE.search(cl + " ")
        who = _N[m["n"]] if m else last
        if not who:
            continue
        last = who
        if re.search(r"잘못\s*말", cl):
            continue
        for key, say, rx in _FACTS:
            if rx.search(cl):
                out.setdefault(who, {})[key] = say
    return out if out != (now or {}) else None


def asked(text: str | None, now: dict | None) -> bool:
    t = " ".join((text or "").split())
    return len(now or {}) >= 2 and bool(re.search(r"(?:두|세|각|모든)\s*장", t) and _ASK.search(t))


def md(now: dict, head: str = "말씀하신 것 가운데 **가장 나중에 고쳐 말씀하신 것**만 적었어요.") -> str:
    name = {"1": "첫 번째 장", "2": "두 번째 장", "3": "세 번째 장", "4": "네 번째 장"}
    rows = "\n".join(f"- **{name[k]}**: {' · '.join(v.values()) or '말씀하신 것 없음'}" for k, v in sorted(now.items()))
    in_pan = [k for k, v in sorted(now.items()) if v.get("곳") == "팬에 있음"]
    out = f"{head}\n{rows}"
    if in_pan:
        out += (
            f"\n\n지금 볼 것은 팬에 있는 **{name[in_pan[-1]]}**이에요. 가장자리가 굳어 팬에서 움직이면 뒤집고, 가운데를 살짝 눌러 펴 주세요."
            + (
                " 꺼낸 장이 아직 축축하면 다시 올려 속까지 익혀 드세요."
                if any(v.get("속") and v.get("곳") == "꺼냈음" for v in now.values())
                else ""
            )
        )
    if sum("조용" in (v.get("소리") or "") for v in now.values()) >= 2:
        out += " 두 장 모두 넣을 때 조용했으니, 다음 장은 팬을 조금 더 달군 뒤 넣어 보세요."
    return out


def both(text: str | None, now: dict | None) -> bool:
    """한 말에서 두 장을 함께 말했나 — 장마다 나눠 답한다."""
    got = {_N[m["n"]] for m in _PIECE.finditer(" ".join((text or "").split()) + " ")}
    return len(got) >= 2 and len(now or {}) >= 2
