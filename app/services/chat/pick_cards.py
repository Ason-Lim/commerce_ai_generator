"""종류를 고르는 답을 누르는 카드로 — 답 글(md)과 버튼은 그대로 두고 화면이 쓸 값만 더한다 (2026-12-23 사용자 의견).

'- **약과** — 달고 촉촉한 과자' 목록 바로 뒤에 '약과 찾아줘' 버튼이 오는 답만 받는다. 버튼이 없는 줄도 같은 말로 찾을 수 있으니 모두 카드가 된다.
이름과 버튼이 어긋나거나 목록 사이에 다른 글이 있으면 손대지 않는다 — 그때는 예전처럼 글과 버튼으로 보인다.
"""

from __future__ import annotations

import re

_ROW = re.compile(r"^- \*\*(?P<name>[^*]+)\*\* — (?P<what>.+)$")
_GROUP = re.compile(r"^\*\*(?P<name>[^*]+)\*\*$")
_FIND = " 찾아줘"
# 작게 보여도 되는 안내. 알레르기·씹기·보관처럼 안전에 닿는 말과 질문은 본문 크기로 둔다
_SMALL = re.compile(r"원재료·영양정보|판매량|상품마다 달라")
_KEEP = re.compile(r"\?|알레르기|알러지|치아|작게|딱딱|냉장|냉동|주의|예산")


def _says(names: list[str], chips: list, stage: str) -> list[str] | None:
    """줄마다 누르면 보낼 말. 버튼과 줄이 서로 맞는다고 확인될 때만."""
    finds = []
    for c in chips:
        if not (isinstance(c, str) and c.endswith(_FIND)):
            break
        finds.append(c)
    if not finds or len(finds) > len(names):
        return None
    if all(c == n + _FIND for c, n in zip(finds, names)):
        return [n + _FIND for n in names]
    # 선물은 줄 이름('전통 간식 세트')과 찾는 말('한과 선물세트')이 다르다 — 같은 표에서 같은 순서로 나온다 (wide_say.gift)
    if stage.startswith("wide_") and len(finds) == len(names) and all(c.endswith("선물세트" + _FIND) for c in finds):
        return finds
    return None


def read(md: str, chips: list, stage: str = "") -> dict | None:
    lines = md.split("\n")
    at = [i for i, x in enumerate(lines) if _ROW.match(x)]
    if len(at) < 2:
        return None
    start = at[0]
    before = [i for i in range(start) if lines[i].strip()]
    if before and _GROUP.match(lines[before[-1]]):
        start = before[-1]
    rows, group = [], None
    for x in lines[start : at[-1] + 1]:
        if m := _ROW.match(x):
            rows.append({"name": m["name"], "what": m["what"], "group": group})
        elif m := _GROUP.match(x):
            group = m["name"]
        elif x.strip():
            return None
    says = _says([r["name"] for r in rows], chips, stage)
    if says is None:
        return None
    tail = [p.strip() for p in "\n".join(lines[at[-1] + 1 :]).split("\n\n") if p.strip()]
    small = [p for p in tail if _SMALL.search(p) and not _KEEP.search(p)]
    return {
        "head": "\n".join(lines[:start]).strip(),
        "items": [dict(r, say=s) for r, s in zip(rows, says)],
        "note": "\n\n".join(small),
        "tail": "\n\n".join(p for p in tail if p not in small),
    }


def attach(blocks: list[dict], stage: str) -> list[dict]:
    out = list(blocks)
    for i, (a, b) in enumerate(zip(blocks, blocks[1:])):
        data = a.get("data") or {}
        if a.get("type") != "text" or b.get("type") != "chips" or data.get("more") or data.get("box"):
            continue
        if picks := read(data.get("md") or "", (b.get("data") or {}).get("items") or [], stage or ""):
            out[i] = dict(a, data=dict(data, picks=picks))
    return out
