"""'호두랑 같이 먹기 좋은 거' — 그 식품이 아니라 함께 상에 올릴 것을 셋 짜 주고 하나씩 고르게 한다 (2026-12-28 카드 '곁들임 구성').

무엇이 잘못됐나: 첫 화면 '꿀조합' 카드를 누르면 곁들일 것이 아니라 그 식품 상품이 그대로 나왔다.
- 조합과 까닭은 data/side_combos.csv 한 곳. 표에 없는 식품은 여기서 받지 않는다 (하던 길로, 카드도 만들지 않는다).
- 처음에는 상품을 찾지 않는다. 하나 고르면 그 이름으로 찾고, 남은 것과 처음 식품으로 이어 갈 버튼을 둔다.
표준 라이브러리만 쓴다 (맥의 시스템 파이썬으로 도는 scripts/update_trend_examples.py 가 읽는다).
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "side_combos.csv"
STAGE = "side_combo"
ASK = "무엇부터 볼까요?"
_LEAD = r"(?:(?:국내산|국산|수입|냉동|냉장|생물|손질|햇|활|생|수제|즉석|포항|통영|완도|제주)\s*)*"

_ITEM = r"(?:거|것|게|음식|반찬|사이드|메뉴|간식|조합|곁들임)"
_ASK = re.compile(
    r"^(?:요즘\s*)?(?P<f>[가-힣A-Za-z ]{1,14}?)\s*(?:이랑|랑|하고|과|와|에)\s*"
    rf"(?:(?:같이|함께|곁들여)\s*)?(?:잘\s*)?(?:먹기\s*좋은|먹으면\s*(?:좋은|맛있는)|먹을(?:\s*만한)?|어울리는|곁들일(?:\s*만한)?|곁들이기\s*좋은)\s*{_ITEM}\S{{0,2}}"
    r"\s*(?:좀\s*)?(?:(?:알려|추천|보여|골라|뭐|뭘|어떤|있)\S*)?(?:\s*(?:줘|주세요|줄래|좋아|있어|있을까|좋을까))?(?:요)?[\s?.!~]*$"
)
_WHAT = re.compile(r"^(?P<f>[가-힣A-Za-z ]{1,14}?)(?:은|는)?\s*,?\s*(?:뭐|무엇|어떤\s*거)\s*(?:이랑|랑|하고|와|과)\s*(?:(?:같이|함께)\s*)?먹(?:으면|어야|는\s*게|지)\s*(?:맛있|좋|돼|되)?\S*[\s?.!~]*$")
_ORD = {"첫": 0, "두": 1, "세": 2}
_NTH = re.compile(r"^(?:(?P<o>첫|두|세)\s*번째|(?P<n>[1-3])\s*번)\s*(?:거|것|걸)?\s*(?:으로|로)?\s*(?:할게|할래|보여\s*줘|볼래|좋아|좋겠\S*|찾아\s*줘)?(?:요)?[\s.!~]*$")
_SHOW = r"\s*(?:상품|제품)?\s*(?:이|가|을|를|으로|로|부터|도)?\s*(?:먼저\s*)?(?:좀\s*)?(?:(?:보여|찾아|골라|추천해)\s*(?:줘|주세요|줄래)|볼래|볼게|할래|할게|좋아|좋겠\S*|살래)?(?:요)?[\s.!~]*$"


@lru_cache(maxsize=1)
def table() -> tuple[tuple[str, tuple[dict, ...]], ...]:
    out = []
    try:
        with open(PATH, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(line for line in fh if not line.startswith("#")):
                rows = [dict(zip(("name", "find", "why"), (r[k] or "").split("/"))) for k in ("a", "b", "c")]
                out.append((r["food"], tuple(rows)))
    except OSError:
        return ()
    return tuple(out)


def combo(food: str | None, outs: list[str] | tuple = ()) -> list[dict]:
    """함께 먹을 것들 [{'name','find','why'}] — 빼 달라고 한 식품은 뺀다. 표에 없으면 []."""
    f = re.sub(r"\s+", "", food or "")
    for names, rows in table():
        if f and re.fullmatch(rf"{_LEAD}(?:{names})", f):
            return [r for r in rows if not any(o and o in r["name"].replace(" ", "") for o in outs)]
    return []


def asked(text: str | None) -> str | None:
    """'호두랑 같이 먹기 좋은 거 알려줘'·'만두는 뭐랑 먹으면 좋아?' → '호두'·'만두'. 표에 없거나 다른 말이면 None."""
    t = re.sub(r"\s+", " ", text or "").strip()
    for rx in (_ASK, _WHAT):
        if (m := rx.match(t)) and combo(m["f"]):
            return m["f"].strip()
    return None


def picked(text: str | None, state: dict) -> tuple[str, str] | None:
    """보여 준 것 가운데 고른 것 (이름, 찾을 말). '첫 번째 거'는 바로 앞 답이 이 목록일 때만."""
    c = state.get("combo") or {}
    t = re.sub(r"\s+", " ", text or "").strip()
    if not c or len(t) > 30:
        return None
    rows = c.get("rows") or []
    last = str(((state.get("turns") or [{}])[-1] or {}).get("stage") or "")
    if last == STAGE and (m := _NTH.match(t)):
        i = _ORD[m["o"]] if m["o"] else int(m["n"]) - 1
        return (rows[i]["name"], rows[i]["find"]) if i < len(rows) else None
    for name, find in [*((r["name"], r["find"]) for r in rows), (c["food"], c["food"])]:
        if t == chip(name) or last == STAGE and re.match(rf"^(?:그럼\s*|응\s*|네\s*)?{re.escape(name)}{_SHOW}", t):
            return name, find
    return None


def chip(name: str) -> str:
    return f"{name} 상품 보여줘"


def rang(word: str) -> str:
    last = ord(word[-1]) - 0xAC00
    return word + ("이랑" if 0 <= last <= 11171 and last % 28 else "랑")


def md(food: str, rows: list[dict]) -> str:
    listed = "\n".join(f"{i}. **{r['name']}** · {r['why']}" for i, r in enumerate(rows, 1))
    return f"**{rang(food)}** 함께 먹기 좋은 것을 {'셋' if len(rows) == 3 else '둘'} 골랐어요.\n\n{listed}\n\n하나 고르시면 상품을 찾아 드릴게요. **{ASK}**"


def next_chips(c: dict, seen: list[str]) -> list[str]:
    """고른 뒤에 이어 갈 것 — 아직 안 본 곁들임과 처음 식품."""
    return [chip(n) for n in [*[r["name"] for r in c["rows"]], c["food"]] if n not in seen]
